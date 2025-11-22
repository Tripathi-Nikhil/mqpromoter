import logging
import yaml
import json
import os
import uuid
from datetime import datetime
from flask import Flask, render_template, request, jsonify, redirect, url_for, send_from_directory, has_request_context
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_cors import CORS
from validation import validate_yaml
from promote import execute_plan
from utils import user_manager, parse_mq_attributes, extract_authrec_fields, validate_queue_manager
from mq_client import mq_client
from config import Config

logger = logging.getLogger(__name__)

def log_user_action(user_id, action, details=None, queue_manager=None, status="success", request_data=None, response_data=None, error_info=None, correlation_id=None):
    """Log user actions with ELK-optimized structured data."""
    
    # Get username from user_id
    username = "unknown"
    try:
        for user_data in user_manager._users.values():
            if user_data['id'] == str(user_id):
                username = user_data['username']
                break
    except:
        username = f"user_{user_id}"
    
    # Generate correlation ID if not provided
    if not correlation_id:
        correlation_id = f"{username}_{action}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    
    # Determine log level based on status
    log_level = "error" if status == "error" else "info"
    
    # Create ELK-optimized log entry with dot notation
    log_data = {
        # ECS Core Fields
        '@timestamp': datetime.now().isoformat(),
        'ecs.version': '8.0.0',
        
        # Event Fields (keyword)
        'event.type': action,
        'event.category': 'application',
        'event.action': f"mq.{action}",
        'event.outcome': status,
        'event.duration': None,  # Will be set below
        
        # Log Fields (keyword/text)
        'log.level': log_level,
        'log.logger': 'mq_promoter',
        
        # Service Fields (keyword)
        'service.name': 'ibm-mq-promoter',
        'service.version': '1.0.0',
        'service.environment': os.environ.get('ENVIRONMENT', 'production'),
        
        # Host Fields (keyword)
        'host.name': os.environ.get('HOSTNAME', 'mqpromoter'),
        
        # Trace Fields (keyword)
        'trace.id': correlation_id,
        
        # User Fields (keyword)
        'user.id': str(user_id),
        'user.name': username,
        
        # Source Fields (IP)
        'source.ip': getattr(request, 'remote_addr', None) if has_request_context() else None,
        'source.address': getattr(request, 'remote_addr', None) if has_request_context() else None,
        
        # User Agent Fields (text/keyword)
        'user_agent.original': request.headers.get('User-Agent') if has_request_context() and hasattr(request, 'headers') else None,
        
        # HTTP Fields (keyword/long)
        'http.request.method': request_data.get('method') if request_data else None,
        'http.request.path': request_data.get('endpoint') if request_data else None,
        'http.response.status_code': response_data.get('status_code') if response_data else None,
        
        # MQ Custom Fields (keyword/long)
        'mq.queue_managers': queue_manager.split(',') if queue_manager and ',' in str(queue_manager) else ([queue_manager] if queue_manager else []),
        'mq.cluster': 'default',
        'mq.operation.type': action,
        'mq.operation.status': status,
    }
    
    # Add performance metrics (long)
    try:
        start_time = getattr(request, '_start_time', None) if has_request_context() else None
        execution_time_ms = int((datetime.now().timestamp() - start_time) * 1000) if start_time else None
        if execution_time_ms:
            log_data['event.duration'] = execution_time_ms * 1000000  # Convert to nanoseconds for ECS
            log_data['mq.operation.duration_ms'] = execution_time_ms
    except:
        pass
    
    # Add detailed action-specific information (flattened)
    if details:
        sanitized_details = _sanitize_log_data(details)
        for key, value in sanitized_details.items():
            log_data[f'mq.details.{key}'] = value
    
    # Add error information (text/keyword)
    if error_info:
        log_data['error.message'] = error_info.get('message', 'Unknown error')
        log_data['error.type'] = error_info.get('type', 'UnknownError')
        log_data['error.stack_trace'] = error_info.get('stack_trace')
    
    # Add message field for human readability (text)
    log_data['message'] = f"User '{username}' performed '{action}' on {', '.join(log_data['mq.queue_managers']) if log_data['mq.queue_managers'] else 'N/A'} - Status: {status}"
    
    # Add labels for custom categorization (keyword)
    log_data['labels'] = {
        'application': 'mq-promoter',
        'action_type': action,
        'status': status
    }
    
    # Log to JSON file (ELK-friendly format)
    try:
        os.makedirs('logs', exist_ok=True)
        with open('logs/promoter.json', 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_data, ensure_ascii=False) + '\n')
    except Exception as e:
        logger.error(f"Failed to write to promoter.json: {e}")
    
    # Also log to regular logger
    if status == "error":
        logger.error(log_data['message'])
    else:
        logger.info(log_data['message'])
    
    # Create individual run log for significant actions
    if action in ['validate', 'implement']:
        _create_individual_run_log(username, user_id, action, log_data)

def _create_individual_run_log(username, user_id, action, log_data):
    """Create individual timestamped log files for each significant run."""
    try:
        # Create user-specific logs directory
        user_logs_dir = f"logs/{username}_{user_id}"
        os.makedirs(user_logs_dir, exist_ok=True)
        
        # Create timestamped filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_filename = f"{user_logs_dir}/{action}_{timestamp}.json"
        
        # Enhanced log data for individual run
        run_log = {
            **log_data,
            'run_metadata': {
                'log_file': log_filename,
                'run_id': f"{username}_{action}_{timestamp}",
                'log_created': datetime.now().isoformat(),
                'log_type': 'individual_run'
            }
        }
        
        # Write individual run log
        with open(log_filename, 'w', encoding='utf-8') as f:
            json.dump(run_log, f, indent=2, ensure_ascii=False)
            
        logger.info(f"Individual run log created: {log_filename}")
        
    except Exception as e:
        logger.error(f"Failed to create individual run log: {e}")

def _sanitize_log_data(data):
    """Sanitize log data to remove sensitive information."""
    if isinstance(data, dict):
        sanitized = {}
        for key, value in data.items():
            # Skip or mask sensitive fields
            if any(sensitive in key.lower() for sensitive in ['password', 'secret', 'token', 'key', 'credential', 'auth']):
                sanitized[key] = '***MASKED***'
            elif isinstance(value, (dict, list)):
                sanitized[key] = _sanitize_log_data(value)
            elif isinstance(value, str) and len(value) > 1000:
                # Truncate very long strings but keep some content for debugging
                sanitized[key] = value[:500] + f"...[TRUNCATED {len(value)-500} chars]"
            else:
                sanitized[key] = value
        return sanitized
    elif isinstance(data, list):
        return [_sanitize_log_data(item) for item in data]
    else:
        return data

app = Flask(__name__)
app.config['SECRET_KEY'] = Config.SECRET_KEY
app.config['DEBUG'] = Config.DEBUG
CORS(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

class User(UserMixin):
    """User class for Flask-Login integration."""
    
    def __init__(self, user_data: dict):
        self.id = user_data['id']
        self.username = user_data['username']
        self.password = user_data['password']
        self.groups = user_manager.get_user_groups(self.username)
        self.middleware_ids = user_manager.get_user_middleware_ids(self.username)

    def can_create_object(self, object_name: str) -> bool:
        """Check if user can create object with given name."""
        if not object_name:
            return False
        return any(object_name.lower().startswith(mid.lower()) for mid in self.middleware_ids)

@login_manager.user_loader
def load_user(user_id: str):
    """Load user by ID for Flask-Login."""
    user_data = user_manager.get_user_by_id(user_id)
    if user_data:
        return User(user_data)
    return None

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Handle user login."""
    if request.method == 'POST':
        start_time = datetime.now().timestamp()
        request._start_time = start_time
        
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Prepare request data for logging (without password)
        request_data = {
            'username': username,
            'method': request.method,
            'endpoint': '/login',
            'content_type': request.content_type,
            'form_fields': list(request.form.keys()),
            'has_username': bool(username),
            'has_password': bool(password),
            'referer': request.headers.get('Referer', 'direct')
        }
        
        if not username or not password:
            log_user_action(
                "unknown", 
                "login", 
                {
                    "login_method": "form",
                    "authentication_result": "failed",
                    "failure_reason": "missing_credentials",
                    "missing_fields": [field for field in ['username', 'password'] if not request.form.get(field)],
                    "security_event": True
                },
                request_data=request_data,
                response_data={"error_shown": True, "error_type": "validation", "status_code": 200},
                status="error"
            )
            return render_template("login.html", error="Username and password are required")
        
        user_data = user_manager.get_user(username)
        if user_data and user_data['password'] == password:
            user = User(user_data)
            login_user(user)
            
            # Log successful login with detailed information
            log_user_action(
                user.id, 
                "login", 
                {
                    "login_method": "form",
                    "authentication_result": "success",
                    "session_created": True,
                    "login_timestamp": datetime.now().isoformat(),
                    "user_exists": True
                },
                request_data=request_data,
                response_data={"redirect_to": "index", "status_code": 302},
                status="success"
            )
            return redirect(url_for('index'))
        
        # Log failed login attempt with security context
        log_user_action(
            "unknown", 
            "login", 
            {
                "login_method": "form",
                "authentication_result": "failed",
                "failure_reason": "invalid_credentials",
                "attempted_username": username,
                "user_exists": bool(user_data),
                "security_event": True
            },
            request_data=request_data,
            response_data={"error_shown": True, "error_type": "authentication", "status_code": 200},
            status="error"
        )
        
        logger.warning(f"Failed login attempt for username: {username}")
        return render_template("login.html", error="Invalid credentials")
    
    return render_template("login.html")

@app.route('/logout')
@login_required
def logout():
    """Handle user logout."""
    start_time = datetime.now().timestamp()
    request._start_time = start_time
    
    # Prepare request data for logging
    request_data = {
        'method': request.method,
        'endpoint': '/logout',
        'user_agent': request.headers.get('User-Agent', 'unknown')
    }
    
    # Log logout with detailed information
    log_user_action(
        current_user.id, 
        "logout", 
        {
            "logout_method": "manual",
            "session_duration_seconds": None,
            "logout_timestamp": datetime.now().isoformat(),
            "session_terminated": True
        },
        request_data=request_data,
        response_data={"redirect_to": "login", "status_code": 302},
        status="success"
    )
    
    logout_user()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    """Main application page."""
    return render_template("index.html", user=current_user)

@app.route('/api/validate', methods=['POST'])
@login_required
def api_validate():
    """Validate YAML configuration."""
    start_time = datetime.now().timestamp()
    request._start_time = start_time

app = Flask(__name__)
app.config['SECRET_KEY'] = Config.SECRET_KEY
app.config['DEBUG'] = Config.DEBUG
CORS(app)


login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

class User(UserMixin):
    """User class for Flask-Login integration."""
    
    def __init__(self, user_data: dict):
        self.id = user_data['id']
        self.username = user_data['username']
        self.password = user_data['password']
        self.groups = user_manager.get_user_groups(self.username)
        self.middleware_ids = user_manager.get_user_middleware_ids(self.username)

    def can_create_object(self, object_name: str) -> bool:
        """Check if user can create object with given name."""
        if not object_name:
            return False
        return any(object_name.lower().startswith(mid.lower()) for mid in self.middleware_ids)

@login_manager.user_loader
def load_user(user_id: str):
    """Load user by ID for Flask-Login."""
    user_data = user_manager.get_user_by_id(user_id)
    if user_data:
        return User(user_data)
    return None

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Handle user login."""
    if request.method == 'POST':
        start_time = datetime.now().timestamp()
        request._start_time = start_time
        
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Prepare request data for logging (without password)
        request_data = {
            'username': username,
            'method': request.method,
            'endpoint': '/login',
            'content_type': request.content_type,
            'form_fields': list(request.form.keys()),
            'has_username': bool(username),
            'has_password': bool(password),
            'referer': request.headers.get('Referer', 'direct')
        }
        
        if not username or not password:
            log_user_action(
                "unknown", 
                "login", 
                {
                    "login_method": "form",
                    "authentication_result": "failed",
                    "failure_reason": "missing_credentials",
                    "missing_fields": [field for field in ['username', 'password'] if not request.form.get(field)],
                    "security_event": True
                },
                request_data=request_data,
                response_data={"error_shown": True, "error_type": "validation", "status_code": 200},
                status="error"
            )
            return render_template("login.html", error="Username and password are required")
        
        user_data = user_manager.get_user(username)
        if user_data and user_data['password'] == password:
            user = User(user_data)
            login_user(user)
            
            # Log successful login with detailed information
            log_user_action(
                user.id, 
                "login", 
                {
                    "login_method": "form",
                    "authentication_result": "success",
                    "session_created": True,
                    "login_timestamp": datetime.now().isoformat(),
                    "user_exists": True
                },
                request_data=request_data,
                response_data={"redirect_to": "index", "status_code": 302},
                status="success"
            )
            return redirect(url_for('index'))
        
        # Log failed login attempt with security context
        log_user_action(
            "unknown", 
            "login", 
            {
                "login_method": "form",
                "authentication_result": "failed",
                "failure_reason": "invalid_credentials",
                "attempted_username": username,
                "user_exists": bool(user_data),
                "security_event": True
            },
            request_data=request_data,
            response_data={"error_shown": True, "error_type": "authentication", "status_code": 200},
            status="error"
        )
        
        logger.warning(f"Failed login attempt for username: {username}")
        return render_template("login.html", error="Invalid credentials")
    
    return render_template("login.html")

@app.route('/logout')
@login_required
def logout():
    """Handle user logout."""
    start_time = datetime.now().timestamp()
    request._start_time = start_time
    
    # Prepare request data for logging
    request_data = {
        'method': request.method,
        'endpoint': '/logout',
        'user_agent': request.headers.get('User-Agent', 'unknown')
    }
    
    # Log logout with detailed information
    log_user_action(
        current_user.id, 
        "logout", 
        {
            "logout_method": "manual",
            "session_duration_seconds": None,  # Could calculate if we stored login time
            "logout_timestamp": datetime.now().isoformat(),
            "session_terminated": True
        },
        request_data=request_data,
        response_data={"redirect_to": "login", "status_code": 302},
        status="success"
    )
    
    logout_user()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    """Main application page."""
    return render_template("index.html", user=current_user)

@app.route('/api/validate', methods=['POST'])
@login_required
def api_validate():
    """Validate YAML configuration."""
    start_time = datetime.now().timestamp()
    request._start_time = start_time
    
    try:
        yaml_text = request.data.decode('utf-8')
        
        # Prepare request data for logging
        request_data = {
            'method': request.method,
            'endpoint': '/api/validate',
            'content_type': request.content_type,
            'content_length': len(yaml_text),
            'has_yaml_content': bool(yaml_text.strip())
        }
        
        if not yaml_text.strip():
            log_user_action(
                current_user.id, 
                "validate", 
                {
                    "validation_type": "yaml_configuration",
                    "validation_result": "failed",
                    "failure_reason": "empty_content",
                    "yaml_size_bytes": 0
                },
                request_data=request_data,
                response_data={"error_message": "Empty YAML content", "status_code": 400},
                status="error"
            )
            return jsonify({"status": "error", "message": "Empty YAML content"}), 400
        
        data = yaml.safe_load(yaml_text)
        if not data:
            log_user_action(
                current_user.id, 
                "validate", 
                {
                    "validation_type": "yaml_configuration",
                    "validation_result": "failed",
                    "failure_reason": "invalid_yaml_format",
                    "yaml_size_bytes": len(yaml_text)
                },
                request_data=request_data,
                response_data={"error_message": "Invalid YAML format", "status_code": 400},
                status="error"
            )
            return jsonify({"status": "error", "message": "Invalid YAML format"}), 400
        
        # Extract queue managers and objects for detailed logging
        queue_managers = list(data.keys()) if data else []
        object_counts = {}
        total_objects = 0
        
        for qm, config in data.items():
            qm_objects = 0
            if isinstance(config, dict):
                for obj_type in ['QUEUES', 'SUBSCRIPTIONS', 'PROCESSES', 'AUTHREC']:
                    count = len(config.get(obj_type, []))
                    object_counts[f"{qm}_{obj_type.lower()}"] = count
                    qm_objects += count
            object_counts[f"{qm}_total"] = qm_objects
            total_objects += qm_objects
        
        result = validate_yaml(data, current_user)
        
        # Extract detailed error information
        error_info = None
        if result.get("status") == "error":
            error_info = {
                'message': result.get('message', 'Validation failed'),
                'type': 'ValidationError',
                'validation_errors': result.get('errors', []),
                'error_count': len(result.get('errors', [])),
                'yaml_snippet': yaml_text[:500] if yaml_text else None
            }
        
        # Log comprehensive validation result
        log_user_action(
            current_user.id, 
            "validate", 
            {
                "validation_type": "yaml_configuration",
                "validation_result": result.get("status", "unknown"),
                "yaml_size_bytes": len(yaml_text),
                "yaml_line_count": len(yaml_text.split('\n')),
                "queue_manager_count": len(queue_managers),
                "queue_managers_list": queue_managers,
                "total_objects": total_objects,
                "object_breakdown": object_counts,
                "validation_errors": result.get("errors", []) if result.get("status") == "error" else None,
                "error_summary": error_info.get('message') if error_info else None,
                "mqsc_generated": bool(result.get("mqsc_commands")),
                "mqsc_command_count": len([l for l in result.get("mqsc_commands", "").split('\n') if l.strip() and not l.startswith('---')]) if result.get("mqsc_commands") else 0
            },
            queue_manager=",".join(queue_managers) if queue_managers else None,
            request_data=request_data,
            response_data={
                "status": result.get("status"),
                "has_mqsc_commands": bool(result.get("mqsc_commands")),
                "mqsc_length": len(result.get("mqsc_commands", "")),
                "status_code": 200
            },
            error_info=error_info,
            status=result.get("status", "error")
        )
        
        return jsonify(result)
        
    except yaml.YAMLError as e:
        import traceback
        log_user_action(
            current_user.id, 
            "validate", 
            {
                "validation_type": "yaml_configuration",
                "validation_result": "failed",
                "failure_reason": "yaml_parsing_error",
                "yaml_size_bytes": len(yaml_text) if 'yaml_text' in locals() else 0,
                "error_details": str(e),
                "yaml_snippet": yaml_text[:500] if 'yaml_text' in locals() else None
            },
            request_data=request_data if 'request_data' in locals() else None,
            response_data={"error_message": f"Invalid YAML format: {str(e)}", "status_code": 400},
            error_info={
                'message': f"Invalid YAML format: {str(e)}",
                'type': 'YAMLError',
                'stack_trace': traceback.format_exc()
            },
            status="error"
        )
        logger.error(f"YAML parsing error: {e}")
        return jsonify({"status": "error", "message": f"Invalid YAML format: {str(e)}"}), 400
    except Exception as e:
        import traceback
        log_user_action(
            current_user.id, 
            "validate", 
            {
                "validation_type": "yaml_configuration",
                "validation_result": "failed",
                "failure_reason": "unexpected_error",
                "yaml_size_bytes": len(yaml_text) if 'yaml_text' in locals() else 0,
                "error_details": str(e),
                "error_class": type(e).__name__
            },
            request_data=request_data if 'request_data' in locals() else None,
            response_data={"error_message": str(e), "status_code": 500},
            error_info={
                'message': str(e),
                'type': type(e).__name__,
                'stack_trace': traceback.format_exc()
            },
            status="error"
        )
        logger.error(f"Validation error: {e}", exc_info=True)
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/implement', methods=['POST'])
@login_required
def api_implement():
    """Implement MQSC commands."""
    start_time = datetime.now().timestamp()
    request._start_time = start_time
    
    try:
        data = request.get_json()
        request_data = {'method': request.method, 'endpoint': '/api/implement', 'content_type': request.content_type, 'has_json_data': bool(data)}
        
        if not data:
            log_user_action(current_user.id, "implement", {"implementation_type": "mqsc_execution", "implementation_result": "failed", "failure_reason": "no_data_provided", "commands_count": 0}, request_data=request_data, response_data={"error_message": "No data provided", "status_code": 400}, status="error")
            return jsonify({"status": "error", "message": "No data provided"}), 400
        
        mqsc_commands = data.get("mqsc_commands", "")
        if not mqsc_commands.strip():
            log_user_action(current_user.id, "implement", {"implementation_type": "mqsc_execution", "implementation_result": "failed", "failure_reason": "no_mqsc_commands", "commands_count": 0, "commands_size_bytes": 0}, request_data=request_data, response_data={"error_message": "No MQSC commands provided", "status_code": 400}, status="error")
            return jsonify({"status": "error", "message": "No MQSC commands provided"}), 400
        
        # Extract metadata from commands
        queue_managers, command_types, object_names = [], [], []
        for line in mqsc_commands.split('\n'):
            line = line.strip()
            if '--- Commands for' in line:
                queue_managers.append(line.split('--- Commands for')[1].strip())
            elif line and not line.startswith('---') and line.startswith(('DEFINE', 'ALTER', 'DELETE', 'SET')):
                command_types.append(line.split()[0])
                if '(' in line and ')' in line:
                    try:
                        obj_part = line.split('(')[1].split(')')[0].strip("'")
                        if obj_part and not obj_part.startswith('*'):
                            object_names.append(obj_part)
                    except:
                        pass
        
        command_stats = {f"{cmd_type.lower()}_count": command_types.count(cmd_type) for cmd_type in set(command_types)}
        result = execute_plan(mqsc_commands)
        execution_log = result.get("log", "")
        
        # Check for errors in execution log
        success_count = execution_log.count("AMQ8008I") + execution_log.count("AMQ8006I") + execution_log.count("AMQ8862I")
        error_count = execution_log.count('"completionCode": 2')
        warning_count = execution_log.count('"completionCode": 1')
        
        # Extract error messages from log
        import re
        error_messages = re.findall(r'AMQ\d{4}[EW]:[^\n]+', execution_log)
        
        # Determine actual status based on errors
        actual_status = "error" if error_count > 0 else "success"
        if actual_status == "error":
            result["status"] = "error"
        
        # Build error info if there are errors
        error_info = None
        if error_count > 0:
            error_info = {
                'message': f'{error_count} MQ operations failed',
                'type': 'MQExecutionError',
                'error_messages': error_messages[:10],
                'error_count': error_count,
                'warning_count': warning_count
            }
        
        log_user_action(
            current_user.id, "implement",
            {"implementation_type": "mqsc_execution", "implementation_result": actual_status, "commands_size_bytes": len(mqsc_commands), "commands_line_count": len(mqsc_commands.split('\n')), "total_commands": len([l for l in mqsc_commands.split('\n') if l.strip() and not l.startswith('---')]), "queue_manager_count": len(queue_managers), "queue_managers_list": queue_managers, "unique_objects": len(set(object_names)), "command_statistics": command_stats, "execution_results": {"success_operations": success_count, "error_operations": error_count, "warning_operations": warning_count, "log_size_bytes": len(execution_log), "error_messages": error_messages[:5]}, "objects_affected": list(set(object_names))[:10], "all_objects_affected": list(set(object_names))},
            queue_manager=",".join(queue_managers) if queue_managers else None,
            request_data=request_data,
            response_data={"status": actual_status, "log_length": len(execution_log), "execution_successful": actual_status == "success", "status_code": 200},
            error_info=error_info,
            status=actual_status
        )
        
        # Print execution log text for debugging
        print("\n=== MQ Execution Log ===")
        print(execution_log)
        print("=== End of Log ===\n")
        
        return jsonify(result)
        
    except Exception as e:
        import traceback
        log_user_action(current_user.id, "implement", {"implementation_type": "mqsc_execution", "implementation_result": "failed", "failure_reason": "unexpected_error", "commands_size_bytes": len(mqsc_commands) if 'mqsc_commands' in locals() else 0, "error_details": str(e), "error_class": type(e).__name__}, request_data=request_data if 'request_data' in locals() else None, response_data={"error_message": str(e), "status_code": 500}, error_info={'message': str(e), 'type': type(e).__name__, 'stack_trace': traceback.format_exc()}, status="error")
        logger.error(f"Implementation error: {e}", exc_info=True)
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/generate-yaml', methods=['POST'])
@login_required
def api_generate_yaml():
    """Generate YAML configuration template."""
    start_time = datetime.now().timestamp()
    request._start_time = start_time
    
    try:
        data = request.get_json()
        
        # Prepare request data for logging
        request_data = {
            'method': request.method,
            'endpoint': '/api/generate-yaml',
            'content_type': request.content_type,
            'has_json_data': bool(data)
        }
        
        if not data:
            log_user_action(
                current_user.id, 
                "generate_yaml", 
                {
                    "generation_type": "yaml_template",
                    "generation_result": "failed",
                    "failure_reason": "no_data_provided"
                },
                request_data=request_data,
                response_data={"error_message": "No data provided", "status_code": 400},
                status="error"
            )
            return jsonify({"status": "error", "message": "No data provided"}), 400
        
        qm = data.get("qm")
        obj_type = data.get("type")
        name = data.get("name", "")
        prefix = data.get("prefix", "sbi")
        include_authrec = data.get("include_authrec", True)
        
        if not qm or not obj_type:
            log_user_action(
                current_user.id, 
                "generate_yaml", 
                {
                    "generation_type": "yaml_template",
                    "generation_result": "failed",
                    "failure_reason": "missing_required_parameters",
                    "provided_parameters": {
                        "qm": bool(qm),
                        "obj_type": bool(obj_type),
                        "name": bool(name),
                        "prefix": prefix,
                        "include_authrec": include_authrec
                    }
                },
                request_data=request_data,
                response_data={"error_message": "Queue manager and object type are required", "status_code": 400},
                status="error"
            )
            return jsonify({"status": "error", "message": "Queue manager and object type are required"}), 400
        
        if not validate_queue_manager(qm):
            log_user_action(
                current_user.id, 
                "generate_yaml", 
                {
                    "generation_type": "yaml_template",
                    "generation_result": "failed",
                    "failure_reason": "invalid_queue_manager",
                    "attempted_qm": qm,
                    "object_type": obj_type
                },
                request_data=request_data,
                response_data={"error_message": f"Invalid queue manager: {qm}", "status_code": 400},
                status="error"
            )
            return jsonify({"status": "error", "message": f"Invalid queue manager: {qm}"}), 400
        
        # Generate YAML template
        yaml_content = _generate_yaml_template(qm, obj_type, name, prefix, include_authrec)
        
        # Analyze generated YAML for detailed logging
        generated_data = yaml.safe_load(yaml_content) if yaml_content else {}
        generated_objects = 0
        object_types_generated = []
        
        if generated_data and qm.upper() in generated_data:
            qm_config = generated_data[qm.upper()]
            for obj_type_key in ['QUEUES', 'SUBSCRIPTIONS', 'PROCESSES', 'AUTHREC']:
                if obj_type_key in qm_config:
                    count = len(qm_config[obj_type_key])
                    if count > 0:
                        generated_objects += count
                        object_types_generated.append(obj_type_key.lower())
        
        # Log comprehensive generation result
        log_user_action(
            current_user.id, 
            "generate_yaml", 
            {
                "generation_type": "yaml_template",
                "generation_result": "success",
                "source_type": "mq_query" if name else "template",
                "generated_objects_count": generated_objects,
                "object_types_generated": object_types_generated,
                "yaml_size_bytes": len(yaml_content),
                "parameters_used": {
                    "object_type": obj_type,
                    "object_name": name or "auto_generated",
                    "prefix": prefix,
                    "include_authrec": include_authrec
                }
            },
            queue_manager=qm,
            request_data=request_data,
            response_data={
                "status": "success",
                "yaml_length": len(yaml_content),
                "objects_generated": generated_objects,
                "status_code": 200
            },
            status="success"
        )
        
        return jsonify({
            "status": "success",
            "yaml": yaml_content
        })
        
    except Exception as e:
        log_user_action(
            current_user.id, 
            "generate_yaml", 
            {
                "generation_type": "yaml_template",
                "generation_result": "failed",
                "failure_reason": "unexpected_error",
                "error_details": str(e)
            },
            request_data=request_data if 'request_data' in locals() else None,
            response_data={"error_message": str(e), "status_code": 500},
            status="error"
        )
        logger.error(f"YAML generation error: {e}", exc_info=True)
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/load-yaml', methods=['POST'])
@login_required
def api_load_yaml():
    """Load existing YAML configuration from MQ."""
    start_time = datetime.now().timestamp()
    request._start_time = start_time
    
    try:
        data = request.get_json()
        
        # Prepare request data for logging
        request_data = {
            'method': request.method,
            'endpoint': '/api/load-yaml',
            'content_type': request.content_type,
            'has_json_data': bool(data)
        }
        
        if not data:
            log_user_action(
                current_user.id, 
                "load_yaml", 
                {
                    "load_type": "yaml_from_mq",
                    "load_result": "failed",
                    "failure_reason": "no_data_provided"
                },
                request_data=request_data,
                response_data={"error_message": "No data provided", "status_code": 400},
                status="error"
            )
            return jsonify({"status": "error", "message": "No data provided"}), 400
        
        qm = data.get("qm")
        obj_type = data.get("type", "all")
        prefix = data.get("prefix", "")
        
        if not qm:
            log_user_action(
                current_user.id, 
                "load_yaml", 
                {
                    "load_type": "yaml_from_mq",
                    "load_result": "failed",
                    "failure_reason": "missing_queue_manager",
                    "provided_parameters": {
                        "obj_type": obj_type,
                        "prefix": prefix
                    }
                },
                request_data=request_data,
                response_data={"error_message": "Queue manager is required", "status_code": 400},
                status="error"
            )
            return jsonify({"status": "error", "message": "Queue manager is required"}), 400
        
        if not validate_queue_manager(qm):
            log_user_action(
                current_user.id, 
                "load_yaml", 
                {
                    "load_type": "yaml_from_mq",
                    "load_result": "failed",
                    "failure_reason": "invalid_queue_manager",
                    "attempted_qm": qm,
                    "object_type": obj_type
                },
                request_data=request_data,
                response_data={"error_message": f"Invalid queue manager: {qm}", "status_code": 400},
                status="error"
            )
            return jsonify({"status": "error", "message": f"Invalid queue manager: {qm}"}), 400
        
        # Load YAML from MQ
        yaml_content = _load_yaml_from_mq(qm, obj_type, prefix)
        
        # Analyze loaded YAML for detailed logging
        loaded_data = yaml.safe_load(yaml_content) if yaml_content else {}
        loaded_objects = 0
        object_types_loaded = []
        
        if loaded_data and qm.upper() in loaded_data:
            qm_config = loaded_data[qm.upper()]
            for obj_type_key in ['QUEUES', 'SUBSCRIPTIONS', 'PROCESSES', 'AUTHREC']:
                if obj_type_key in qm_config:
                    count = len(qm_config[obj_type_key])
                    if count > 0:
                        loaded_objects += count
                        object_types_loaded.append(obj_type_key.lower())
        
        # Log comprehensive loading result
        log_user_action(
            current_user.id, 
            "load_yaml", 
            {
                "load_type": "yaml_from_mq",
                "load_result": "success",
                "loaded_objects_count": loaded_objects,
                "object_types_loaded": object_types_loaded,
                "yaml_size_bytes": len(yaml_content),
                "parameters_used": {
                    "object_type": obj_type,
                    "prefix": prefix or "none",
                    "filter_applied": bool(prefix)
                },
                "mq_queries_executed": True
            },
            queue_manager=qm,
            request_data=request_data,
            response_data={
                "status": "success",
                "yaml_length": len(yaml_content),
                "objects_loaded": loaded_objects,
                "status_code": 200
            },
            status="success"
        )
        
        return jsonify({
            "status": "success",
            "yaml": yaml_content
        })
        
    except Exception as e:
        log_user_action(
            current_user.id, 
            "load_yaml", 
            {
                "load_type": "yaml_from_mq",
                "load_result": "failed",
                "failure_reason": "unexpected_error",
                "error_details": str(e)
            },
            request_data=request_data if 'request_data' in locals() else None,
            response_data={"error_message": str(e), "status_code": 500},
            status="error"
        )
        logger.error(f"YAML loading error: {e}", exc_info=True)
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/objlist', methods=['POST'])
@login_required
def api_objlist():
    """Get object list from MQ."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"message": "No data provided."}), 400
        
        qm = data.get("qm")
        obj_type = (data.get("type") or "").lower()
        name = data.get("name")

        if not (qm and obj_type and name):
            return jsonify({"message": "QM, type and name must be provided."}), 400

        if not validate_queue_manager(qm):
            return jsonify({"message": f"Invalid queue manager: {qm}"}), 400

        result = _get_object_info(qm, obj_type, name)
        yaml_string = yaml.dump(result, sort_keys=False, allow_unicode=True)
        return app.response_class(yaml_string, mimetype='application/x-yaml')
        
    except Exception as e:
        logger.error(f"Object list error: {e}", exc_info=True)
        return jsonify({"message": f"Error fetching object info: {str(e)}"}), 500

def _generate_yaml_template(qm: str, obj_type: str, name: str, prefix: str, include_authrec: bool) -> str:
    """Generate YAML template based on parameters."""
    qm_key = qm.upper()
    template = {qm_key: {}}
    
    # If name is provided, get specific object; if not, get all objects with prefix
    if name or prefix:
        try:
            if obj_type == "local_queue":
                # Query MQ for existing local queue(s)
                search_pattern = name if name else f"{prefix.upper()}*"
                display_cmd = f"DISPLAY QLOCAL('{search_pattern}') ALL"
                mqresp = mq_client.display_object(qm, display_cmd)
                if mqresp and "commandResponse" in mqresp:
                    queues = []
                    for resp in mqresp["commandResponse"]:
                        if resp.get("completionCode") == 0:
                            # Parse the response to extract queue attributes
                            queue_data = _parse_queue_display(resp.get("text", []), "QLOCAL")
                            if queue_data:
                                queues.append(queue_data)
                    if queues:
                        template[qm_key]["QUEUES"] = queues
                        
                        # Fetch AUTHREC for each queue
                        if include_authrec:
                            authrec_list = []
                            for queue in queues:
                                queue_name = queue.get("NAME")
                                if queue_name:
                                    queue_authrecs = _get_authrec_info(qm, queue_name)
                                    print(f"AUTHREC for {queue_name}: {queue_authrecs}")
                                    authrec_list.extend(queue_authrecs)
                            if authrec_list:
                                template[qm_key]["AUTHREC"] = authrec_list
            elif obj_type == "alias_queue":
                # Query MQ for existing alias queue(s)
                search_pattern = name if name else f"{prefix.upper()}*"
                display_cmd = f"DISPLAY QALIAS('{search_pattern}') ALL"
                mqresp = mq_client.display_object(qm, display_cmd)
                if mqresp and "commandResponse" in mqresp:
                    queues = []
                    for resp in mqresp["commandResponse"]:
                        if resp.get("completionCode") == 0:
                            # Parse the response to extract alias attributes
                            alias_data = _parse_queue_display(resp.get("text", []), "QALIAS")
                            if alias_data:
                                queues.append(alias_data)
                    if queues:
                        template[qm_key]["QUEUES"] = queues
                        
                        # Fetch AUTHREC for each queue
                        if include_authrec:
                            authrec_list = []
                            for queue in queues:
                                queue_name = queue.get("NAME")
                                if queue_name:
                                    queue_authrecs = _get_authrec_info(qm, queue_name)
                                    print(f"AUTHREC for {queue_name}: {queue_authrecs}")
                                    authrec_list.extend(queue_authrecs)
                            if authrec_list:
                                template[qm_key]["AUTHREC"] = authrec_list
            elif obj_type == "subscription":
                # Query MQ for existing subscription(s)
                search_pattern = name if name else f"{prefix.upper()}*"
                display_cmd = f"DISPLAY SUB('{search_pattern}') ALL"
                mqresp = mq_client.display_object(qm, display_cmd)
                if mqresp and "commandResponse" in mqresp:
                    subs = []
                    for resp in mqresp["commandResponse"]:
                        if resp.get("completionCode") == 0:
                            # Parse the response to extract subscription attributes
                            sub_data = _parse_subscription_display(resp.get("text", []))
                            if sub_data:
                                subs.append(sub_data)
                    if subs:
                        template[qm_key]["SUBSCRIPTIONS"] = subs
            elif obj_type == "process":
                # Query MQ for existing process(es)
                search_pattern = name if name else f"{prefix.upper()}*"
                display_cmd = f"DISPLAY PROCESS('{search_pattern}') ALL"
                mqresp = mq_client.display_object(qm, display_cmd)
                if mqresp and "commandResponse" in mqresp:
                    processes = []
                    for resp in mqresp["commandResponse"]:
                        if resp.get("completionCode") == 0:
                            # Parse the response to extract process attributes
                            process_data = _parse_process_display(resp.get("text", []))
                            if process_data:
                                processes.append(process_data)
                    if processes:
                        template[qm_key]["PROCESSES"] = processes
        except Exception as e:
            logger.warning(f"Failed to query MQ for {obj_type} '{name}' on {qm}: {e}")
            # Fall back to template generation
    
    # If no real data was found, generate template
    if not any(template[qm_key].values()):
        # Generate object name if not provided
        if not name:
            if obj_type == "local_queue":
                name = f"{prefix.upper()}.TEST.QUEUE"
            elif obj_type == "alias_queue":
                name = f"{prefix.upper()}.TEST.ALIAS"
            elif obj_type == "subscription":
                name = f"{prefix.upper()}.TEST.SUB"
            elif obj_type == "process":
                name = f"{prefix.upper()}.TEST.PROCESS"
        
        # Generate object template
        if obj_type == "local_queue":
            template[qm_key]["QUEUES"] = [{
                "TYPE": "QLOCAL",
                "NAME": name,
                "BOQNAME": "",
                "BOTHRESH": 0,
                "CAPEXPRY": "NOLIMIT",
                "CLUSNL": "",
                "CLUSTER": "",
                "CUSTOM": "",
                "DESCR": f"Test queue for {qm}",
                "GET": "ENABLED",
                "MAXDEPTH": 100000,
                "MAXMSGL": 4194304,
                "PROCESS": f"{prefix.upper()}.TEST.PROCESS",
                "PUT": "ENABLED",
                "PROPCTL": "COMPAT"
            }]
        elif obj_type == "alias_queue":
            template[qm_key]["QUEUES"] = [{
                "TYPE": "QALIAS",
                "NAME": name,
                "TARGET": f"{prefix.upper()}.TEST.QUEUE",
                "DESCR": f"Test alias queue for {qm}",
                "GET": "ENABLED",
                "PUT": "ENABLED"
            }]
        elif obj_type == "subscription":
            template[qm_key]["SUBSCRIPTIONS"] = [{
                "TYPE": "SUBSCRIPTION",
                "NAME": name,
                "TOPICSTR": f"TEST/{prefix.upper()}/{qm}",
                "DEST": f"{prefix.upper()}.TEST.QUEUE",
                "DESCR": f"Test subscription for {qm}"
            }]
        elif obj_type == "process":
            template[qm_key]["PROCESSES"] = [{
                "TYPE": "PROCESS",
                "NAME": name,
                "DESCR": f"Test process for {qm}",
                "APPLTYPE": "UNIX",
                "APPLICID": f"/opt/app/{prefix.lower()}-test.sh"
            }]
    
    # Add AUTHREC if requested and not already set
    if include_authrec and "AUTHREC" not in template[qm_key]:
        # Get the object name from the generated template
        obj_name = name
        if template[qm_key].get("QUEUES"):
            obj_name = template[qm_key]["QUEUES"][0]["NAME"]
        elif template[qm_key].get("SUBSCRIPTIONS"):
            obj_name = template[qm_key]["SUBSCRIPTIONS"][0]["NAME"]
        elif template[qm_key].get("PROCESSES"):
            obj_name = template[qm_key]["PROCESSES"][0]["NAME"]
        
        template[qm_key]["AUTHREC"] = [{
            "PROFILE": obj_name,
            "TYPE": "QUEUE" if obj_type in ["local_queue", "alias_queue"] else "TOPIC" if obj_type == "subscription" else "PROCESS",
            "AUTHS": ["BROWSE", "GET", "PUT", "INQ"] if obj_type in ["local_queue", "alias_queue"] else ["GET", "PUT"] if obj_type == "subscription" else ["INQ"],
            "GROUP": "mqm"
        }]
    
    return yaml.dump(template, sort_keys=False, allow_unicode=True, default_flow_style=False)

def _load_yaml_from_mq(qm: str, obj_type: str, prefix: str) -> str:
    """Load existing YAML configuration from MQ."""
    qm_key = qm.upper()
    result = {qm_key: {}}
    pattern = "*" if not prefix or prefix.lower() == "all" else f"{prefix}*"
    
    try:
        # Load queues
        if obj_type in ["all", "local_queue", "alias_queue"]:
            queues = []
            
            # Load local queues
            if obj_type in ["all", "local_queue"]:
                display_cmd = f"DISPLAY QLOCAL({pattern}) all"
                mqresp = mq_client.display_object(qm, display_cmd)
                if mqresp and "commandResponse" in mqresp:
                    for resp in mqresp["commandResponse"]:
                        if resp.get("completionCode") == 0:
                            queue_data = _parse_queue_display(resp.get("text", []), "QLOCAL")
                            if queue_data:
                                queues.append(queue_data)
            
            # Load alias queues
            if obj_type in ["all", "alias_queue"]:
                display_cmd = f"DISPLAY QALIAS({pattern}) all"
                mqresp = mq_client.display_object(qm, display_cmd)
                if mqresp and "commandResponse" in mqresp:
                    for resp in mqresp["commandResponse"]:
                        if resp.get("completionCode") == 0:
                            alias_data = _parse_queue_display(resp.get("text", []), "QALIAS")
                            if alias_data:
                                queues.append(alias_data)
            
            if queues:
                result[qm_key]["QUEUES"] = queues
                
                # Fetch AUTHREC for each queue
                authrec_list = []
                for queue in queues:
                    queue_name = queue.get("NAME")
                    if queue_name:
                        queue_authrecs = _get_authrec_info(qm, queue_name)
                        authrec_list.extend(queue_authrecs)
                
                if authrec_list:
                    result[qm_key]["AUTHREC"] = authrec_list
        
        # Load subscriptions
        if obj_type in ["all", "subscription"]:
            subscriptions = []
            display_cmd = f"DISPLAY SUB({pattern}) all"
            mqresp = mq_client.display_object(qm, display_cmd)
            if mqresp and "commandResponse" in mqresp:
                for resp in mqresp["commandResponse"]:
                    if resp.get("completionCode") == 0:
                        sub_data = _parse_subscription_display(resp.get("text", []))
                        if sub_data:
                            subscriptions.append(sub_data)
            
            if subscriptions:
                result[qm_key]["SUBSCRIPTIONS"] = subscriptions
        
        # Load processes
        if obj_type in ["all", "process"]:
            processes = []
            display_cmd = f"DISPLAY PROCESS({pattern}) all"
            mqresp = mq_client.display_object(qm, display_cmd)
            if mqresp and "commandResponse" in mqresp:
                for resp in mqresp["commandResponse"]:
                    if resp.get("completionCode") == 0:
                        process_data = _parse_process_display(resp.get("text", []))
                        if process_data:
                            processes.append(process_data)
            
            if processes:
                result[qm_key]["PROCESSES"] = processes
    
    except Exception as e:
        logger.error(f"Error loading YAML from MQ: {e}", exc_info=True)
        # Return a basic template if loading fails
        result[qm_key] = {
            "QUEUES": [{
                "TYPE": "QLOCAL",
                "NAME": f"{prefix.upper()}.TEST.QUEUE",
                "DESCR": f"Sample queue for {qm}",
                "GET": "ENABLED",
                "PUT": "ENABLED",
                "MAXDEPTH": 100000
            }],
            "AUTHREC": [{
                "PROFILE": f"{prefix.upper()}.TEST.QUEUE",
                "TYPE": "QUEUE",
                "AUTHS": ["BROWSE", "GET", "PUT", "INQ"],
                "GROUP": "mqm"
            }]
        }
    
    return yaml.dump(result, sort_keys=False, allow_unicode=True, default_flow_style=False)

def _get_object_info(qm: str, obj_type: str, name: str) -> dict:
    """Get object information from MQ."""
    result = {}
    qm_key = qm.upper()
    result[qm_key] = {}

    queues, processes, subscriptions, authrec_list = [], [], [], []

    try:
        # Get object information based on type
        if obj_type in ["local_queue", "qlocal"]:
            display_cmd = f"DISPLAY QLOCAL('{name}') ALL"
            mqresp = mq_client.display_object(qm, display_cmd)
            if mqresp and "commandResponse" in mqresp:
                for resp in mqresp["commandResponse"]:
                    text_lines = resp.get("text", [])
                    p = parse_mq_attributes(text_lines)
                    queues.append({
                        "TYPE": p.get("TYPE", "QLOCAL"),
                        "NAME": p.get("QUEUE", p.get("NAME", name)),
                        "BOQNAME": p.get("BOQNAME", ""),
                        "BOTHRESH": int(p.get("BOTHRESH", "0")),
                        "CAPEXPRY": p.get("CAPEXPRY", "NOLIMIT"),
                        "CLUSNL": p.get("CLUSNL", ""),
                        "CLUSTER": p.get("CLUSTER", ""),
                        "CUSTOM": p.get("CUSTOM", ""),
                        "DESCR": p.get("DESCR", ""),
                        "GET": p.get("GET", "ENABLED"),
                        "MAXDEPTH": int(p.get("MAXDEPTH", "0")),
                        "MAXMSGL": int(p.get("MAXMSGL", "0")),
                        "PROCESS": p.get("PROCESS", ""),
                        "PUT": p.get("PUT", "ENABLED"),
                        "PROPCTL": p.get("PROPCTL", "")
                    })
        elif obj_type in ["alias_queue", "qalias"]:
            display_cmd = f"DISPLAY QALIAS('{name}') ALL"
            mqresp = mq_client.display_object(qm, display_cmd)
            if mqresp and "commandResponse" in mqresp:
                for resp in mqresp["commandResponse"]:
                    text_lines = resp.get("text", [])
                    p = parse_mq_attributes(text_lines)
                    queues.append({
                        "TYPE": p.get("TYPE", "QALIAS"),
                        "NAME": p.get("ALIAS", p.get("NAME", name)),
                        "CLUSTER": p.get("CLUSTER", ""),
                        "DESCR": p.get("DESCR", ""),
                        "GET": p.get("GET", ""),
                        "PROCESS": p.get("PROCESS", ""),
                        "PUT": p.get("PUT", ""),
                        "TARGET": p.get("TARGET", "")
                    })
        elif obj_type == "process":
            display_cmd = f"DISPLAY PROCESS('{name}') ALL"
            mqresp = mq_client.display_object(qm, display_cmd)
            if mqresp and "commandResponse" in mqresp:
                for resp in mqresp["commandResponse"]:
                    text_lines = resp.get("text", [])
                    p = parse_mq_attributes(text_lines)
                    processes.append({
                        "TYPE": p.get("TYPE", "PROCESS"),
                        "NAME": p.get("PROCESS", p.get("NAME", name)),
                        "DESCR": p.get("DESCR", ""),
                        "APPLTYPE": p.get("APPLTYPE", ""),
                        "APPLICID": p.get("APPLICID", ""),
                        "USERDATA": p.get("USERDATA", ""),
                        "ENVRDATA": p.get("ENVRDATA", "")
                    })
        elif obj_type == "subscription":
            display_cmd = f"DISPLAY SUB('{name}') ALL"
            mqresp = mq_client.display_object(qm, display_cmd)
            if mqresp and "commandResponse" in mqresp:
                for resp in mqresp["commandResponse"]:
                    text_lines = resp.get("text", [])
                    p = parse_mq_attributes(text_lines)
                    subscriptions.append({
                        "TYPE": p.get("TYPE", "SUBSCRIPTION"),
                        "NAME": p.get("SUBNAME", name),
                        "TOPICSTR": p.get("TOPICSTR", ""),
                        "DEST": p.get("DEST", ""),
                        "DESCR": p.get("DESCR", ""),
                        "USERDATA": p.get("USERDATA", "")
                    })

        # Get AUTHREC information
        authrec_list = _get_authrec_info(qm, name)

    except Exception as e:
        logger.error(f"Error fetching info for {name}@{qm}: {e}", exc_info=True)

    # Build result
    if queues:
        result[qm_key]["QUEUES"] = queues
    if processes:
        result[qm_key]["PROCESSES"] = processes
    if subscriptions:
        result[qm_key]["SUBSCRIPTIONS"] = subscriptions
    result[qm_key]["AUTHREC"] = authrec_list

    return result

def _get_authrec_info(qm: str, name: str) -> list:
    """Get AUTHREC information for an object."""
    authrec_list = []
    found_authrec = False
    
    try:
        display_cmd = f"DIS AUTHREC PROFILE('{name}') ALL"
        mqresp = mq_client.display_object(qm, display_cmd)
        if mqresp and "commandResponse" in mqresp:
            for resp in mqresp["commandResponse"]:
                for line in resp.get("text", []):
                    if "PROFILE(**)" in line:
                        continue
                    
                    fields = extract_authrec_fields(line)
                    profile = fields["PROFILE"]
                    entity = fields["ENTITY"]
                    enttype = fields["ENTTYPE"]
                    objtyp = fields["OBJTYPE"]
                    authlist = fields["AUTHLIST"]

                    if not profile or profile == "**":
                        continue

                    auths = [a.strip().upper() for a in authlist.split(",")] if authlist else []

                    entry = {
                        "PROFILE": profile,
                        "TYPE": objtyp.upper() if objtyp else "QUEUE",
                        "AUTHS": auths,
                    }
                    if enttype.upper() == "GROUP":
                        entry["GROUP"] = entity.lower()
                    elif enttype.upper() == "PRINCIPAL":
                        entry["PRINCIPAL"] = entity

                    if ("GROUP" in entry or "PRINCIPAL" in entry) and entry["AUTHS"]:
                        authrec_list.append(entry)
                        found_authrec = True

        if not found_authrec:
            logger.info(f"No AUTHREC exists for {name} on {qm}")

    except Exception as e:
        logger.error(f"Error fetching AUTHREC for {name}@{qm}: {e}", exc_info=True)

    return authrec_list

@app.route('/static/<path:filename>')
def serve_static(filename):
    """Serve static files."""
    return send_from_directory('static', filename)

def _parse_queue_display(text_lines, queue_type):
    """Parse MQ queue display response into YAML format with only the requested attributes."""
    queue_data = {"TYPE": queue_type}

    # Define the specific attributes the user wants
    wanted_attributes = {
        'NAME', 'BOQNAME', 'BOTHRESH', 'CAPEXPRY', 'CLUSNL', 'CLUSTER', 'CUSTOM',
        'DESCR', 'GET', 'MAXDEPTH', 'MAXMSGL', 'PROCESS', 'PUT', 'PROPCTL'
    }

    # First, extract the queue name
    for line in text_lines:
        line = line.strip()
        if f"QUEUE(" in line and queue_type in line:
            if "QUEUE(" in line:
                queue_name = line.split("QUEUE(")[1].split(")")[0].strip("'")
                queue_data["NAME"] = queue_name
                break

    # Parse only the wanted attributes from all lines
    for line in text_lines:
        line = line.strip()

        # Use regex to find all attribute(value) patterns in the line
        import re
        patterns = re.findall(r'(\w+)\(([^)]*)\)', line)

        for attr_name, attr_value in patterns:
            attr_value = attr_value.strip("'")

            # Only process attributes that are in the wanted list
            if attr_name in wanted_attributes:
                # Convert numeric values
                if attr_name in ['BOTHRESH', 'MAXDEPTH', 'MAXMSGL']:
                    try:
                        queue_data[attr_name] = int(attr_value)
                    except ValueError:
                        queue_data[attr_name] = attr_value
                else:
                    # For string attributes, include empty values as well since user wants them
                    queue_data[attr_name] = attr_value

    # Set defaults for missing required values
    if "GET" not in queue_data:
        queue_data["GET"] = "ENABLED"
    if "PUT" not in queue_data:
        queue_data["PUT"] = "ENABLED"
    if "DESCR" not in queue_data:
        queue_data["DESCR"] = f"Queue loaded from MQ"

    return queue_data if "NAME" in queue_data else None

def _parse_subscription_display(text_lines):
    """Parse MQ subscription display response into YAML format."""
    sub_data = {"TYPE": "SUBSCRIPTION"}
    
    for line in text_lines:
        line = line.strip()
        if "SUB(" in line:
            # Extract subscription name
            sub_name = line.split("SUB(")[1].split(")")[0].strip("'")
            sub_data["NAME"] = sub_name
        elif "TOPICSTR(" in line:
            topicstr = line.split("TOPICSTR(")[1].split(")")[0].strip("'")
            sub_data["TOPICSTR"] = topicstr
        elif "DEST(" in line:
            dest = line.split("DEST(")[1].split(")")[0].strip("'")
            sub_data["DEST"] = dest
        elif "DESCR(" in line:
            descr = line.split("DESCR(")[1].split(")")[0].strip("'")
            sub_data["DESCR"] = descr
    
    # Set defaults for missing values
    if "DESCR" not in sub_data:
        sub_data["DESCR"] = "Subscription loaded from MQ"
    
    return sub_data if "NAME" in sub_data else None

def _parse_process_display(text_lines):
    """Parse MQ process display response into YAML format."""
    process_data = {"TYPE": "PROCESS"}
    
    for line in text_lines:
        line = line.strip()
        if "PROCESS(" in line:
            # Extract process name
            process_name = line.split("PROCESS(")[1].split(")")[0].strip("'")
            process_data["NAME"] = process_name
        elif "DESCR(" in line:
            descr = line.split("DESCR(")[1].split(")")[0].strip("'")
            process_data["DESCR"] = descr
        elif "APPLTYPE(" in line:
            appltype = line.split("APPLTYPE(")[1].split(")")[0].strip("'")
            process_data["APPLTYPE"] = appltype
        elif "APPLICID(" in line:
            applicid = line.split("APPLICID(")[1].split(")")[0].strip("'")
            process_data["APPLICID"] = applicid
    
    # Set defaults for missing values
    if "DESCR" not in process_data:
        process_data["DESCR"] = "Process loaded from MQ"
    if "APPLTYPE" not in process_data:
        process_data["APPLTYPE"] = "UNIX"
    
    return process_data if "NAME" in process_data else None

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='MQ Promoter Application')
    parser.add_argument('--host', default='127.0.0.1', help='Host to bind to')
    parser.add_argument('--port', type=int, default=5000, help='Port to bind to')
    
    args = parser.parse_args()
    
    app.run(host=args.host, port=args.port, debug=Config.DEBUG)
