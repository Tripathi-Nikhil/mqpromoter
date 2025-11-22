import json
import os
from datetime import datetime
from flask import has_request_context
from flask_login import current_user

def write_detailed_log(level, module, function, message, **kwargs):
    """Write detailed execution log to promoter.json"""
    # Get user info from context if available
    user_name = 'system'
    user_id = 'system'
    if has_request_context():
        try:
            if current_user and current_user.is_authenticated:
                user_name = getattr(current_user, 'username', 'unknown')
                user_id = getattr(current_user, 'id', 'unknown')
        except:
            pass
    
    # Extract event_type from kwargs or use default
    event_type = kwargs.pop('event_type', 'execution_trace')
    
    log_entry = {
        '@timestamp': datetime.now().isoformat(),
        'ecs.version': '8.0.0',
        'log.level': level,
        'log.logger': f'mq_promoter.{module}',
        'service.name': 'ibm-mq-promoter',
        'source.module': module,
        'source.function': function,
        'message': message,
        'event.category': 'application',
        'event.type': event_type,
        'user.name': user_name,
        'user.id': user_id
    }
    
    # Add any additional fields
    for key, value in kwargs.items():
        log_entry[f'execution.{key}'] = value
    
    try:
        os.makedirs('logs', exist_ok=True)
        with open('logs/promoter.json', 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')
    except Exception as e:
        print(f"Failed to write log: {e}")
