import json
import logging
import requests
import urllib3
from typing import Dict, List, Optional, Any
from config import Config, MQ_AUTH, MQ_HEADERS
from log_helper import write_detailed_log

# Disable SSL warnings for development
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)

class MQClient:
    """Centralized IBM MQ REST API client."""
    
    def __init__(self):
        self.base_url = Config.MQ_BASE_URL
        self.auth = MQ_AUTH
        self.headers = MQ_HEADERS
        self.timeout = Config.MQ_TIMEOUT
        self.verify_ssl = Config.MQ_VERIFY_SSL
    
    def _make_request(self, qm_name: str, command: str) -> Optional[Dict[str, Any]]:
        """Make a request to the MQ REST API."""
        url = f"{self.base_url}/{qm_name}/mqsc"
        payload = {"type": "runCommand", "parameters": {"command": command}}
        
        # Determine event type from command
        event_type = 'validate' if any(cmd in command for cmd in ['DISPLAY', 'DIS']) else 'implement'
        write_detailed_log('info', 'mq_client', '_make_request', f'Making MQ REST API request to {qm_name}',
                          event_type=event_type,
                          queue_manager=qm_name, command=command[:100], url=url)
        
        try:
            logger.debug(f"POST {url} | Payload: {payload}")
            response = requests.post(
                url, 
                json=payload, 
                auth=self.auth, 
                verify=self.verify_ssl, 
                headers=self.headers, 
                timeout=self.timeout
            )
            logger.debug(f"Response status: {response.status_code}")
            logger.debug(f"Response body: {response.text}")
            
            if response.status_code != 200:
                logger.error(f"Non-200 response code: {response.status_code}")
                write_detailed_log('error', 'mq_client', '_make_request',
                                  f'MQ REST API returned non-200 status',
                                  event_type=event_type,
                                  queue_manager=qm_name, status_code=response.status_code,
                                  response_text=response.text[:200])
                return None
            
            result = response.json()
            write_detailed_log('info', 'mq_client', '_make_request',
                              f'MQ REST API request successful',
                              event_type=event_type,
                              queue_manager=qm_name, status_code=response.status_code,
                              completion_code=result.get('commandResponse', [{}])[0].get('completionCode'))
            return result
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Exception in MQSC REST call: {str(e)}", exc_info=True)
            return None
    
    def display_object(self, qm_name: str, command: str) -> Optional[Dict[str, Any]]:
        """Display MQ object information."""
        data = self._make_request(qm_name, command)
        if not data:
            return None
        
        cmd_responses = data.get("commandResponse", [])
        if not cmd_responses:
            logger.error("Response missing 'commandResponse' field or empty.")
            return None
        
        first_resp = cmd_responses[0]
        comp_code = first_resp.get("completionCode")
        reason_code = first_resp.get("reasonCode")
        
        logger.debug(f"Completion code: {comp_code} | Reason code: {reason_code}")
        
        if comp_code == 0:
            logger.info(f"MQ object exists on QM '{qm_name}'.")
            return data
        elif reason_code == 2085:
            logger.info(f"No such object on QM '{qm_name}' (reasonCode 2085).")
            return None
        else:
            logger.warning(f"MQSC command returned completionCode {comp_code} and reasonCode {reason_code}.")
            return None
    
    def execute_command(self, qm_name: str, command: str) -> Dict[str, Any]:
        """Execute MQSC command and return parsed response."""
        data = self._make_request(qm_name, command)
        if not data:
            return {"error": "Failed to execute command"}
        
        return self._parse_command_response(data)
    
    def _parse_command_response(self, response_data: Dict[str, Any]) -> Dict[str, Any]:
        """Parse MQ command response."""
        created_or_updated = False
        error_texts = []
        command_response = response_data.get("commandResponse", [])
        
        for block in command_response:
            texts = block.get("text", [])
            for line in texts:
                if any(keyword in line for keyword in [
                    "IBM MQ queue defined.", "IBM MQ queue changed.", "IBM MQ process defined.",
                    "IBM MQ process changed.", "IBM MQ subscription defined.", "IBM MQ subscription changed.",
                    "IBM MQ alias queue defined.", "IBM MQ alias queue changed.", "IBM MQ channel defined.",
                    "IBM MQ channel changed."
                ]):
                    created_or_updated = True
                elif any(err_str in line.lower() for err_str in ["error", "syntax error", "not valid", "not found"]):
                    error_texts.append(line)
        
        return {
            "created_or_updated": created_or_updated,
            "command_response": command_response,
            "errors": error_texts,
            "full_json": response_data
        }
    
    def get_display_command(self, obj_type: str, obj_name: str) -> Optional[str]:
        """Get the appropriate DISPLAY command for an object type."""
        obj_type_lower = obj_type.lower()
        
        if obj_type_lower in ["qlocal", "local_queue"]:
            return f"DISPLAY QLOCAL('{obj_name}') ALL"
        elif obj_type_lower in ["qalias", "alias_queue"]:
            return f"DISPLAY QALIAS('{obj_name}') ALL"
        elif obj_type_lower == "subscription":
            return f"DISPLAY SUB('{obj_name}') ALL"
        elif obj_type_lower == "process":
            return f"DISPLAY PROCESS('{obj_name}') ALL"
        elif obj_type_lower == "channel":
            return f"DISPLAY CHANNEL('{obj_name}') ALL"
        
        return None

# Global MQ client instance
mq_client = MQClient()
