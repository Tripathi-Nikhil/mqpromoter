import logging
from typing import Dict, List, Set, Any
from schemas import (
    QLOCAL_SCHEMA, QALIAS_SCHEMA, SUB_SCHEMA, PROCESS_SCHEMA, CHANNEL_SCHEMA,
    CATEGORY_TO_TYPES, AUTHREC_SCHEMA, CHLAUTH_SCHEMA
)
from mq_client import mq_client
from utils import (
    user_manager, collect_defined_objects, validate_queue_manager,
    validate_object_name_prefix, parse_mq_attributes, extract_authrec_fields
)
from config import Config
from log_helper import write_detailed_log

logger = logging.getLogger(__name__)

def validate_yaml(data: Dict[str, Any], current_user: Any) -> Dict[str, Any]:
    """
    Validate YAML data and generate MQSC commands.
    
    Args:
        data: YAML data to validate
        current_user: Current user object
        
    Returns:
        Dict with validation results and MQSC commands
    """
    write_detailed_log('info', 'validation', 'validate_yaml', 'Starting YAML validation',
                      event_type='validate',
                      queue_managers=list(data.keys()) if isinstance(data, dict) else [])
    
    errors = []
    mqsc_commands_per_qm = {}
    output_log = []

    if not isinstance(data, dict):
        return {
            "status": "error",
            "message": "Top-level YAML must be a dictionary with QM keys.",
            "output_log": output_log
        }

    # Collect all objects that will be created/updated per QM
    all_defined = collect_defined_objects(data)
    
    # Collect all queue names that will be created (for subscription destination validation)
    queues_to_create = {qm: set() for qm in Config.VALID_QMS}
    for qm, categories in data.items():
        for queue in categories.get("QUEUES", []) + categories.get("queues", []):
            name = queue.get('NAME') or queue.get('name')
            state = queue.get('STATE', queue.get('state', True))
            if name and str(state).lower() == 'true':
                queues_to_create.setdefault(qm, set()).add(name.lower())

    # Validate each queue manager
    for qm, categories in data.items():
        qm_up = qm.upper()
        if not validate_queue_manager(qm):
            errors.append(f"Queue manager '{qm}' not recognized. Valid: {Config.VALID_QMS}")
            continue
            
        if not isinstance(categories, dict):
            errors.append(f"QM '{qm}' categories must be a dict.")
            continue

        mqsc_commands_per_qm[qm] = []

        # Handle AUTHREC at queue manager level
        if 'AUTHREC' in categories:
            authrec_errors = _validate_authrec_with_queue_definition(
                categories['AUTHREC'], f"QM_{qm}", qm_up, all_defined, 
                queues_to_create.get(qm, set())
            )
            errors.extend(authrec_errors)

        # Validate each category
        for category, objs in categories.items():
            cat_lower = category.lower()
            if cat_lower == 'authrec':
                continue  # Already handled above
                
            if cat_lower not in map(str.lower, CATEGORY_TO_TYPES.keys()):
                errors.append(f"QM '{qm}': category '{category}' invalid. Allowed: {list(CATEGORY_TO_TYPES.keys())}")
                continue
                
            if not isinstance(objs, list):
                errors.append(f"QM '{qm}': category '{category}' must be a list.")
                continue

            # Validate each object
            for obj in objs:
                obj_errors = _validate_and_process_object(
                    obj, cat_lower, current_user, qm_up, all_defined, 
                    categories, queues_to_create, mqsc_commands_per_qm[qm], output_log
                )
                errors.extend(obj_errors)

        # Generate AUTHREC commands for queue manager level AUTHREC
        if 'AUTHREC' in categories:
            _generate_authrec_commands(categories['AUTHREC'], qm_up, mqsc_commands_per_qm[qm], output_log)

    if errors:
        return {
            'status': 'error',
            'message': '\n'.join(errors),
            'output_log': output_log
        }

    # Generate final MQSC script
    all_cmds = []
    for qm_, cmds in mqsc_commands_per_qm.items():
        if cmds:
            all_cmds.append(f"--- Commands for {qm_} ---")
            all_cmds.extend(cmds)
            all_cmds.append('')

    full_script = '\n'.join(all_cmds)

    if not full_script.strip():
        output_log.append("No commands generated; nothing to implement.")

    logger.debug(f"Generated MQSC script: {full_script}")

    # Format output log with proper line breaks
    formatted_log = []
    for line in output_log:
        if ': changes detected.' in line:
            # Split the line at 'changes detected.' and add the details on new lines
            parts = line.split(': changes detected.')
            formatted_log.append(parts[0] + ': changes detected.')
            if len(parts) > 1 and parts[1].strip():
                # Split the details by ' - ' and add each on a new line
                details = parts[1].strip().split(' - ')
                for detail in details:
                    if detail.strip():
                        formatted_log.append('  - ' + detail.strip())
        else:
            formatted_log.append(line)
    
    return {
        'status': 'success',
        'message': 'Validation succeeded. MQSC commands generated and ready for implementation.\n\n' + '\n'.join(formatted_log),
        'mqsc_commands': full_script,
        'output_log': formatted_log,
    }

def _validate_and_process_object(obj: Dict[str, Any], category: str, current_user: Any, 
                               qm: str, all_defined: Dict[str, Set[str]], 
                               categories: Dict[str, Any], queues_to_create: Dict[str, Set[str]],
                               mqsc_commands: List[str], output_log: List[str]) -> List[str]:
    """
    Validate and process a single object.
    
    Returns:
        List of validation errors
    """
    errors = []
    
    obj_name = obj.get('NAME') or obj.get('name')
    obj_type = obj.get('TYPE') or obj.get('type')
    
    if not obj_name or not obj_type:
        errors.append(f"QM '{qm}': object missing NAME or TYPE.")
        return errors
        
    state_val = obj.get('STATE', obj.get('state', True))
    state_bool = str(state_val).lower() == 'true'
    obj_type_lower = obj_type.lower()

    # Log individual object validation start
    write_detailed_log('info', 'validation', '_validate_and_process_object', 
                      f'Validating object {obj_name} of type {obj_type_lower}',
                      event_type='validate',
                      queue_manager=qm, object_name=obj_name, object_type=obj_type_lower, 
                      state=state_bool, category=category)
    
    errors.extend(_validate_object_structure(obj, category, current_user, qm, all_defined, categories))
    
    if obj_type_lower == 'subscription' and 'DEST' in obj and obj.get('STATE') is not False:
        dest = obj['DEST']
        write_detailed_log('info', 'validation', '_validate_subscription_destination',
                          f'Validating subscription destination {dest}',
                          event_type='validate',
                          queue_manager=qm, object_name=obj_name, destination=dest)
        dest_errors = _validate_subscription_destination(dest, qm, queues_to_create.get(qm, set()))
        errors.extend(dest_errors)

    if 'AUTHREC' in obj and obj_type_lower != 'channel':
        write_detailed_log('info', 'validation', '_validate_authrec',
                          f'Validating AUTHREC for {obj_name}',
                          event_type='validate',
                          queue_manager=qm, object_name=obj_name, authrec_count=len(obj['AUTHREC']))
        authrec_errors = _validate_authrec_for_object(obj['AUTHREC'], obj_name, qm, obj_type_lower)
        errors.extend(authrec_errors)
    
    if 'CHLAUTH' in obj and obj_type_lower == 'channel':
        write_detailed_log('info', 'validation', '_validate_chlauth',
                          f'Validating CHLAUTH for {obj_name}',
                          event_type='validate',
                          queue_manager=qm, object_name=obj_name, chlauth_count=len(obj['CHLAUTH']))
        chlauth_errors = _validate_chlauth(obj['CHLAUTH'], obj_name)
        errors.extend(chlauth_errors)

    _generate_mqsc_commands(obj, obj_type_lower, obj_name, state_bool, qm, mqsc_commands, output_log)
    
    write_detailed_log('info', 'validation', '_validate_and_process_object',
                      f'Completed validation for {obj_name}',
                      event_type='validate',
                      queue_manager=qm, object_name=obj_name, object_type=obj_type_lower,
                      validation_errors=len(errors), has_errors=len(errors) > 0)

    return errors

def _validate_subscription_destination(dest: str, qm: str, queues_to_create: Set[str]) -> List[str]:
    errors = []
    
    if dest.lower() in queues_to_create:
        return errors  

    dest_disp = f"DISPLAY QLOCAL('{dest}')"
    resp = mq_client.display_object(qm, dest_disp)
    if not resp:
        errors.append(f"QM '{qm}': subscription destination '{dest}' does not exist and is not being created in this YAML.")
    
    return errors

def _validate_authrec_with_queue_definition(authrec: List[Dict[str, Any]], obj_name: str, 
                                          qm: str, all_defined: Dict[str, Set[str]], 
                                          queues_to_create: Set[str]) -> List[str]:
    return _validate_authrec_for_object(authrec, obj_name, qm, 'queue')

def _validate_authrec_for_object(authrec: List[Dict[str, Any]], obj_name: str, 
                                qm: str, obj_type: str = 'queue') -> List[str]:
    errors = []
    
    if not isinstance(authrec, list):
        return [f"AUTHREC for '{obj_name}' must be a list."]
    
    groups = user_manager.get_groups()
    
    for idx, entry in enumerate(authrec, start=1):
        keys = {k.lower(): v for k, v in entry.items()}
        
        for field in ['profile', 'type', 'auths']:
            if field not in keys:
                errors.append(f"AUTHREC item {idx} missing '{field}'")
        
        profile = keys.get('profile', '').upper()
        if not profile or profile == "**":
            continue
        
        group = keys.get('group', '')
        if group and group.lower() not in (g.lower() for g in groups):
            errors.append(f"AUTHREC item {idx} has invalid group '{group}'")
            
        typ = keys.get('type', '')
        if typ and typ.upper() not in (t.upper() for t in AUTHREC_SCHEMA['type']):
            errors.append(f"AUTHREC item {idx} has invalid type '{typ}'")
            
        auths = keys.get('auths')
        if auths is None:
            errors.append(f"AUTHREC item {idx} missing 'auths'")
        elif not isinstance(auths, list):
            errors.append(f"AUTHREC item {idx} 'auths' must be a list")
        else:
            for a in auths:
                if a.upper() not in (x.upper() for x in AUTHREC_SCHEMA['auths']):
                    errors.append(f"AUTHREC item {idx} has invalid auth '{a}'")
                    
    return errors

def _validate_chlauth(chlauth: List[Dict[str, Any]], channel_name: str) -> List[str]:
    errors = []
    
    if not isinstance(chlauth, list):
        return [f"CHLAUTH for '{channel_name}' must be a list."]
    
    for idx, entry in enumerate(chlauth, start=1):
        keys = {k.lower(): v for k, v in entry.items()}
        
        if 'type' not in keys:
            errors.append(f"CHLAUTH item {idx} missing 'type'")
            continue
        
        typ = keys.get('type', '').upper()
        if typ not in CHLAUTH_SCHEMA['type']:
            errors.append(f"CHLAUTH item {idx} has invalid type '{typ}'. Allowed: {CHLAUTH_SCHEMA['type']}")
    
    return errors



def _validate_object_structure(obj: Dict[str, Any], category: str, current_user: Any, 
                             qm: str, all_defined: Dict[str, Set[str]], 
                             categories: Dict[str, Any]) -> List[str]:
    """Validate object structure and permissions."""
    errors = []
    obj_type = obj.get('TYPE') or obj.get('type')
    obj_name = obj.get('NAME') or obj.get('name') or ''
    obj_type_lower = obj_type.lower() if obj_type else ''

    if obj_type and obj_name and obj_type_lower in ['qlocal', 'qalias', 'local_queue', 'alias_queue']:
        middleware_ids = getattr(current_user, 'middleware_ids', [])
        if not validate_object_name_prefix(obj_name, middleware_ids):
            errors.append(f"User '{getattr(current_user, 'username', '?')}' not allowed to create '{obj_name}'; must start with one of {middleware_ids}")

    schema = _get_schema_for_type(obj_type_lower)
    if not schema:
        errors.append(f"Invalid type '{obj_type}' for category '{category}'. Allowed: {CATEGORY_TO_TYPES.get(category)}")
        return errors

    errors.extend(_validate_required_attributes(obj, obj_type_lower, obj_name, schema))

    return errors

def _get_schema_for_type(obj_type: str) -> Dict[str, Any]:
    """Get schema for object type."""
    obj_type_lower = obj_type.lower()
    if obj_type_lower == 'qlocal':
        return QLOCAL_SCHEMA
    elif obj_type_lower == 'qalias':
        return QALIAS_SCHEMA
    elif obj_type_lower == 'subscription':
        return SUB_SCHEMA
    elif obj_type_lower == 'process':
        return PROCESS_SCHEMA
    elif obj_type_lower == 'channel':
        return CHANNEL_SCHEMA
    return None

def _validate_required_attributes(obj: Dict[str, Any], obj_type: str, obj_name: str, 
                                schema: Dict[str, Any]) -> List[str]:
    """Validate required attributes for object type."""
    errors = []
    
    # Alias must have TARGET
    if obj_type in ['qalias', 'alias_queue'] and 'TARGET' not in {k.upper() for k in obj}:
        errors.append(f"Alias '{obj_name}' missing TARGET attribute")

    # Subscription must have TOPICSTR or TOPICOBJ
    if obj_type == 'subscription' and not any(k.upper() in ['TOPICSTR', 'TOPICOBJ'] for k in obj):
        errors.append(f"Subscription '{obj_name}' requires TOPICSTR or TOPICOBJ")
    
    # Channel must have CHLTYPE
    if obj_type == 'channel' and 'CHLTYPE' not in {k.upper() for k in obj}:
        errors.append(f"Channel '{obj_name}' missing CHLTYPE attribute")

    # Validate attribute types
    for k, v in obj.items():
        k_upper = k.upper()
        if k_upper in ['TYPE', 'NAME', 'STATE', 'AUTHREC', 'CHLAUTH']:
            continue
        if k_upper not in schema:
            errors.append(f"Invalid attribute '{k}' for '{obj_type}' '{obj_name}'. Allowed: {list(schema.keys())}")
            continue
            
        expected = schema[k_upper]
        if expected == 'flag':
            if not (isinstance(v, bool) and v is True):
                errors.append(f"Flag attribute '{k}' in '{obj_name}' must be true")
        elif isinstance(expected, list):
            if 'integer' in expected and isinstance(v, int):
                continue
            if v not in expected:
                errors.append(f"Invalid value '{v}' for attribute '{k}' in '{obj_name}'. Allowed: {expected}")
        elif expected == 'integer' and not isinstance(v, int):
            errors.append(f"Attribute '{k}' in '{obj_name}' must be integer")
        elif expected == 'string' and not isinstance(v, str):
            errors.append(f"Attribute '{k}' in '{obj_name}' must be string")
            
    return errors

def _generate_mqsc_commands(obj: Dict[str, Any], obj_type: str, obj_name: str, 
                           state_bool: bool, qm: str, mqsc_commands: List[str], 
                           output_log: List[str]) -> None:
    """Generate MQSC commands for object."""
    write_detailed_log('info', 'validation', '_generate_mqsc_commands',
                      f'Generating MQSC commands for {obj_name}',
                      event_type='validate',
                      queue_manager=qm, object_name=obj_name, object_type=obj_type, state=state_bool)
    
    # Get display command
    display_cmd = mq_client.get_display_command(obj_type, obj_name)
    
    # Query existing MQ object status
    mq_response = mq_client.display_object(qm, display_cmd) if display_cmd else None

    if not state_bool:
        output_log.append(f"{qm}.{obj_type}.{obj_name}: marked for deletion.")
        cmd = _build_mq_command('DELETE', obj)
        if cmd:
            mqsc_commands.append(cmd)
            write_detailed_log('info', 'validation', '_generate_mqsc_commands',
                              f'Generated DELETE command for {obj_name}',
                              event_type='validate',
                              queue_manager=qm, object_name=obj_name, command_type='DELETE', command=cmd)
        if 'AUTHREC' in obj and obj_type != 'channel':
            mqsc_commands.extend(_build_setauthrec_commands(obj, False))
        if 'CHLAUTH' in obj and obj_type == 'channel':
            mqsc_commands.extend(_build_chlauth_commands(obj, obj_name, False))
        return

    if not mq_response:
        output_log.append(f"{qm}.{obj_type}.{obj_name}: does not exist, will create.")
        cmd = _build_mq_command('DEFINE', obj)
        if cmd:
            mqsc_commands.append(cmd)
            write_detailed_log('info', 'validation', '_generate_mqsc_commands',
                              f'Generated DEFINE command for {obj_name}',
                              event_type='validate',
                              queue_manager=qm, object_name=obj_name, command_type='DEFINE', 
                              command=cmd, object_exists=False)
        if 'AUTHREC' in obj and state_bool and obj_type != 'channel':
            mqsc_commands.extend(_build_setauthrec_commands(obj, True))
        if 'CHLAUTH' in obj and state_bool and obj_type == 'channel':
            mqsc_commands.extend(_build_chlauth_commands(obj, obj_name, True))
        return

    # For existing objects, check needed alterations
    current_attrs = mq_response.get('parameters', {})
    changes = {}
    for k, v in obj.items():
        k_upper = k.upper()
        if k_upper in ('TYPE', 'NAME', 'STATE', 'AUTHREC', 'CHLAUTH'):
            continue
        if k_upper not in current_attrs or str(current_attrs[k_upper]) != str(v):
            changes[k_upper] = v
            
    if changes:
        output_log.append(f"{qm}.{obj_type}.{obj_name}: changes detected.")
        for k, v in changes.items():
            output_log.append(f"  - {k}: {v}")
        alter_obj = {'type': obj_type, 'object': obj_name, 'changes': changes}
        cmd = _build_mq_command('ALTER', alter_obj)
        if cmd:
            mqsc_commands.append(cmd)
            write_detailed_log('info', 'validation', '_generate_mqsc_commands',
                              f'Generated ALTER command for {obj_name}',
                              event_type='validate',
                              queue_manager=qm, object_name=obj_name, command_type='ALTER',
                              command=cmd, changes=changes, change_count=len(changes))
    else:
        output_log.append(f"{qm}.{obj_type}.{obj_name}: no changes necessary.")
        write_detailed_log('info', 'validation', '_generate_mqsc_commands',
                          f'No changes needed for {obj_name}',
                          event_type='validate',
                          queue_manager=qm, object_name=obj_name, object_exists=True, changes_needed=False)

    if 'AUTHREC' in obj and obj_type != 'channel':
        mqsc_commands.extend(_build_setauthrec_commands(obj, state_bool))
    if 'CHLAUTH' in obj and obj_type == 'channel':
        mqsc_commands.extend(_build_chlauth_commands(obj, obj_name, state_bool))

def _generate_authrec_commands(authrec: List[Dict[str, Any]], qm: str, 
                             mqsc_commands: List[str], output_log: List[str]) -> None:
    """Generate AUTHREC commands for queue manager level AUTHREC."""
    if not authrec:
        return
        
    output_log.append(f"{qm}: Generating AUTHREC commands for queue manager level AUTHREC.")
    
    for entry in authrec:
        keys = {k.lower(): v for k, v in entry.items()}
        profile = keys.get('profile', '')
        group = keys.get('group', '')
        principal = keys.get('principal', '')
        typ = keys.get('type', '')
        auths = keys.get('auths', [])
        
        if not isinstance(auths, list):
            auths = [auths]
        auths_str = ','.join(str(a).upper() for a in auths if a)
        objtype_str = typ.upper() if typ else 'QUEUE'
        base = f"PROFILE('{profile}') OBJTYPE({objtype_str})"
        
        if group:
            base += f" GROUP('{group}')"
        elif principal:
            base += f" PRINCIPAL('{principal}')"
        else:
            continue  # Skip invalid entries
            
        cmd = f"SET AUTHREC {base} AUTHADD({auths_str})"
        mqsc_commands.append(cmd)
        output_log.append(f"  - {cmd}")

def _build_mq_command(action: str, obj: Dict[str, Any]) -> str:
    """Build MQSC command string."""
    obj_type = obj.get('TYPE') or obj.get('type') or ''
    obj_name = obj.get('NAME') or obj.get('name') or obj.get('object') or ''
    
    verbs = {
        'qlocal': {'DEFINE': 'DEFINE QLOCAL', 'ALTER': 'ALTER QLOCAL', 'DELETE': 'DELETE QLOCAL'},
        'local_queue': {'DEFINE': 'DEFINE QLOCAL', 'ALTER': 'ALTER QLOCAL', 'DELETE': 'DELETE QLOCAL'},
        'qalias': {'DEFINE': 'DEFINE QALIAS', 'ALTER': 'ALTER QALIAS', 'DELETE': 'DELETE QALIAS'},
        'alias_queue': {'DEFINE': 'DEFINE QALIAS', 'ALTER': 'ALTER QALIAS', 'DELETE': 'DELETE QALIAS'},
        'subscription': {'DEFINE': 'DEFINE SUB', 'ALTER': 'ALTER SUB', 'DELETE': 'DELETE SUB'},
        'process': {'DEFINE': 'DEFINE PROCESS', 'ALTER': 'ALTER PROCESS', 'DELETE': 'DELETE PROCESS'},
        'channel': {'DEFINE': 'DEFINE CHANNEL', 'ALTER': 'ALTER CHANNEL', 'DELETE': 'DELETE CHANNEL'},
    }
    
    verb = verbs.get(obj_type.lower(), {}).get(action)
    if not verb or not obj_name:
        return None
        
    if action == 'DELETE':
        return f"{verb}('{obj_name}')"
        
    cmd = f"{verb}('{obj_name}')"
    parts = []
    data = obj.get('changes') if action == 'ALTER' else obj
    
    for k, v in data.items():
        k_upper = k.upper()
        if k_upper in ['TYPE', 'NAME', 'STATE', 'AUTHREC', 'CHLAUTH']:
            continue
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
            
        if k_upper in ['DESCR', 'APPLICID', 'USERDATA', 'ENVRDATA', 'TARGET', 'PROCESS', 'TOPICSTR', 'DEST', 'CONNAME', 'XMITQ', 'MCAUSER', 'SSLCIPH']:
            parts.append(f"{k_upper}('{v}')")
        elif isinstance(v, str):
            parts.append(f"{k_upper}({v})")
        else:
            parts.append(f"{k_upper}({v})")
            
    if parts:
        cmd += ' ' + ' '.join(parts)
    return cmd

def _build_setauthrec_commands(obj: Dict[str, Any], state: bool) -> List[str]:
    """Build SET AUTHREC commands."""
    cmds = []
    for rec in obj.get('AUTHREC', []):
        keys = {k.lower(): v for k, v in rec.items()}
        profile = keys.get('profile', '')
        group = keys.get('group', '')
        principal = keys.get('principal', '')
        typ = keys.get('type', '')
        auths = keys.get('auths', [])
        
        if not isinstance(auths, list):
            auths = [auths]
        auths_str = ','.join(str(a).upper() for a in auths if a)
        objtype_str = typ.upper() if typ else 'QUEUE'
        base = f"PROFILE('{profile}') OBJTYPE({objtype_str})"
        
        if group:
            base += f" GROUP('{group}')"
        elif principal:
            base += f" PRINCIPAL('{principal}')"
        else:
            continue
            
        if str(state).lower() == 'false':
            cmd = f"SET AUTHREC {base} AUTHRMV({auths_str})"
        else:
            cmd = f"SET AUTHREC {base} AUTHADD({auths_str})"
        cmds.append(cmd)
    return cmds

def _build_chlauth_commands(obj: Dict[str, Any], channel_name: str, state: bool) -> List[str]:
    """Build SET CHLAUTH commands."""
    cmds = []
    for rec in obj.get('CHLAUTH', []):
        keys = {k.lower(): v for k, v in rec.items()}
        typ = keys.get('type', '').upper()
        action = 'REMOVE' if not state else keys.get('action', 'REPLACE').upper()
        
        cmd = f"SET CHLAUTH('{channel_name}') TYPE({typ})"
        
        if typ == 'ADDRESSMAP' and 'address' in keys:
            cmd += f" ADDRESS('{keys['address']}')"
        elif typ == 'USERMAP' and 'clntuser' in keys:
            cmd += f" CLNTUSER('{keys['clntuser']}')"
        elif typ == 'QMGRMAP' and 'qmname' in keys:
            cmd += f" QMNAME('{keys['qmname']}')"
        elif typ == 'SSLPEERMAP' and 'sslpeer' in keys:
            cmd += f" SSLPEER('{keys['sslpeer']}')"
        elif typ == 'BLOCKADDR' and 'address' in keys:
            cmd += f" ADDRESS('{keys['address']}')"
        elif typ == 'BLOCKUSER' and 'clntuser' in keys:
            cmd += f" CLNTUSER('{keys['clntuser']}')"
        
        if action == 'REMOVE':
            cmd += " ACTION(REMOVE)"
        else:
            cmd += f" ACTION({action})"
            if 'usersrc' in keys:
                cmd += f" USERSRC({keys['usersrc'].upper()})"
            if 'mcauser' in keys:
                cmd += f" MCAUSER('{keys['mcauser']}')"
        
        cmds.append(cmd)
    return cmds
