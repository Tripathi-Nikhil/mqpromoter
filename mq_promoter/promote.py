import logging
import json
import re
from typing import Dict, List, Optional, Tuple
from mq_client import mq_client
from log_helper import write_detailed_log

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)

def extract_object_name_and_type(command: str) -> Optional[Tuple[str, str, str]]:
    """
    Extract action, object type, and object name from MQSC command.
    
    Args:
        command: MQSC command string
        
    Returns:
        Tuple of (action, object_type, object_name) or None if parsing fails
    """
    # Handle DEFINE, ALTER, DELETE commands
    pattern = r'(DEFINE|ALTER|DELETE)\s+(\w+)\s*\(([^)]+)\)'
    match = re.match(pattern, command)
    if match:
        action, obj_type, obj_name = match.groups()
        return action.upper(), obj_type.lower(), obj_name.strip("'\"")
    
    # Handle SET AUTHREC commands
    if command.startswith("SET AUTHREC"):
        profile_match = re.search(r"PROFILE\('([^']+)'\)", command)
        if profile_match:
            return "SET", "authrec", profile_match.group(1)
    
    # Handle SET CHLAUTH commands
    if command.startswith("SET CHLAUTH"):
        channel_match = re.search(r"CHLAUTH\('([^']+)'\)", command)
        if channel_match:
            return "SET", "chlauth", channel_match.group(1)
    
    return None

def execute_plan(mqsc_commands: str) -> Dict[str, str]:
    """
    Execute MQSC commands and return execution results.
    
    Args:
        mqsc_commands: Multi-line string containing MQSC commands
        
    Returns:
        Dict with status and log information
    """
    write_detailed_log('info', 'promote', 'execute_plan', 'Starting MQSC command execution',
                      event_type='implement',
                      command_count=len([l for l in mqsc_commands.split('\n') if l.strip() and not l.startswith('---')]))
    
    logs = []
    current_qmgr = None
    
    try:
        lines = mqsc_commands.splitlines()
        current_command = []
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Parse queue manager section header
            if line.startswith("--- Commands for"):
                # Handle both formats: "--- Commands for Queue Manager X ---" and "--- Commands for X ---"
                if "Queue Manager" in line:
                    current_qmgr = line.split("Queue Manager")[1].strip(" -")
                else:
                    current_qmgr = line.split("Commands for")[1].strip(" -")
                logs.append(f"--- Executing on Queue Manager: {current_qmgr} ---")
                continue
            
            # Check if this line starts a new command
            if any(line.startswith(cmd) for cmd in ["DEFINE", "ALTER", "DELETE", "SET"]):
                # Execute any pending command
                if current_command and current_qmgr:
                    full_command = " ".join(current_command)
                    _execute_single_command(current_qmgr, full_command, logs)
                # Start new command
                current_command = [line]
            elif current_command and line:
                # Continue the current command
                current_command.append(line)
        
        # Execute the last command if any
        if current_command and current_qmgr:
            full_command = " ".join(current_command)
            _execute_single_command(current_qmgr, full_command, logs)
    
    except Exception as e:
        error_msg = f"Unexpected error: {str(e)}"
        logs.append(error_msg)
        logger.error(error_msg, exc_info=True)
        return {"status": "error", "message": str(e), "log": "\n".join(logs)}
    
    return {"status": "success", "log": "\n".join(logs)}

def _execute_single_command(qmgr: str, command: str, logs: List[str]) -> None:
    logs.append(f"[{qmgr}] {command}")
    
    write_detailed_log('info', 'promote', '_execute_single_command', f'Executing command on {qmgr}',
                      event_type='implement',
                      queue_manager=qmgr, command=command[:100])
    
    # Execute the command
    audit = mq_client.execute_command(qmgr, command)
    
    # Check if command failed
    failed = False
    for block in audit.get("command_response", []):
        completion_code = block.get("completionCode", 0)
        if completion_code != 0:
            failed = True
        for txt in block.get("text", []):
            if failed:
                logs.append(f"[{qmgr} Command FAILED  " + txt)
                write_detailed_log('error', 'promote', '_execute_single_command',
                                  f'Command execution failed on {qmgr}',
                                  event_type='implement',
                                  queue_manager=qmgr, command=command[:100], 
                                  completion_code=completion_code, error_text=txt)
                return
            else:
                if "error" in txt.lower():
                    logs.append(f"[{qmgr}] Command FAILED: {txt}")
                    write_detailed_log('error', 'promote', '_execute_single_command',
                                      f'Command error on {qmgr}',
                                      event_type='implement',
                                      queue_manager=qmgr, 
                                      command=command[:100], error_text=txt)
                else:
                    logs.append(f"[{qmgr}] {txt} on Queue Manager {qmgr}")
                    write_detailed_log('info', 'promote', '_execute_single_command',
                                      f'Command executed successfully on {qmgr}',
                                      event_type='implement',
                                      queue_manager=qmgr, command=command[:100], result=txt)
    
    # Display verification
    extracted = extract_object_name_and_type(command)
    if extracted:
        action, obj_type, obj_name = extracted
        if action == "SET" and obj_type == "authrec":
            logs.append(f"[{qmgr}] SET AUTHREC for profile '{obj_name}' executed successfully.")
        elif action == "SET" and obj_type == "chlauth":
            logs.append(f"[{qmgr}] SET CHLAUTH executed successfully.")
        else:
            _log_object_verification(qmgr, action, obj_type, obj_name, audit, logs)

def _log_object_verification(qmgr: str, action: str, obj_type: str, obj_name: str, 
                           audit: Dict, logs: List[str]) -> None:
    
    display_cmd = None
    
    # Determine if we should verify the object
    should_verify = (
        (action in ("DEFINE", "ALTER") and audit.get("created_or_updated")) or
        action == "DELETE"
    )
    
    if should_verify:
        display_cmd = mq_client.get_display_command(obj_type, obj_name)
    
    #if display_cmd:
        #display_result = mq_client.display_object(qmgr, display_cmd)
        #if display_result:
            #logs.append(f"[{qmgr}] {obj_type.upper()} '{obj_name}' exists. DEF:")
            #logs.append(json.dumps(display_result, indent=2, default=str))
        #else:
            #logs.append(f"[{qmgr}] {obj_type.upper()} '{obj_name}' not found on display.")
