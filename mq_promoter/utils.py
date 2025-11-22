import os
import logging
import re
from typing import Dict, List, Optional, Set, Tuple
from config import Config

logger = logging.getLogger(__name__)

class UserManager:
    """Manages user loading and authentication."""
    
    def __init__(self):
        self._users = {}
        self._groups = {}
        self._load_data()
    
    def _load_data(self):
        """Load users and groups from files."""
        self._load_users()
        self._load_groups()
    
    def _load_users(self):
        """Load users from file."""
        try:
            with open(Config.USERS_FILE, 'r') as f:
                for idx, line in enumerate(f):
                    line = line.strip()
                    if not line or ':' not in line:
                        continue
                    username, password = line.split(':', 1)
                    self._users[username.strip()] = {
                        'id': str(idx + 1),
                        'username': username.strip(),
                        'password': password.strip()
                    }
        except Exception as e:
            logger.error(f"Failed to load users: {e}")
    
    def _load_groups(self):
        """Load groups from file."""
        try:
            with open(Config.GROUPS_FILE, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line or ':' not in line:
                        continue
                    parts = line.split(':')
                    if len(parts) >= 3:
                        middleware_id = parts[0].strip().lower()
                        group_name = parts[1].strip()
                        users = [u.strip().lower() for u in parts[2].split(',')]
                        self._groups[group_name] = {
                            'middleware_id': middleware_id,
                            'users': users
                        }
        except Exception as e:
            logger.error(f"Failed to load groups: {e}")
    
    def get_user(self, username: str) -> Optional[Dict]:
        """Get user by username."""
        return self._users.get(username)
    
    def get_user_by_id(self, user_id: str) -> Optional[Dict]:
        """Get user by ID."""
        return next((user for user in self._users.values() if user['id'] == user_id), None)
    
    def get_groups(self) -> Dict:
        """Get all groups."""
        return self._groups.copy()
    
    def get_user_groups(self, username: str) -> List[str]:
        """Get groups for a specific user."""
        user_groups = []
        username_lower = username.lower()
        for group_name, group_info in self._groups.items():
            if username_lower in group_info.get('users', []):
                user_groups.append(group_name)
        return user_groups
    
    def get_user_middleware_ids(self, username: str) -> List[str]:
        """Get middleware IDs for a specific user."""
        middleware_ids = []
        username_lower = username.lower()
        for group_name, group_info in self._groups.items():
            if username_lower in group_info.get('users', []):
                middleware_id = group_info.get('middleware_id')
                if middleware_id:
                    middleware_ids.append(middleware_id)
        return middleware_ids

def parse_mq_attributes(text_lines: List[str]) -> Dict[str, str]:
    """Parse MQ attributes from text lines."""
    combined = " ".join(text_lines)
    pattern = r'(\w+)\(([^)]*)\)'
    matches = re.findall(pattern, combined)
    attr_dict = {}
    for k, v in matches:
        attr_dict[k.upper()] = v.strip()
    return attr_dict

def extract_authrec_fields(line: str) -> Dict[str, str]:
    """Extract AUTHREC fields from a line."""
    def extract(field: str) -> str:
        idx = line.find(f"{field}(")
        if idx >= 0:
            val = line[idx + len(field) + 1:].split(")")[0].strip()
            return val
        return ""
    
    return {
        "PROFILE": extract("PROFILE"),
        "ENTITY": extract("ENTITY"),
        "ENTTYPE": extract("ENTTYPE"),
        "OBJTYPE": extract("OBJTYPE"),
        "AUTHLIST": extract("AUTHLIST")
    }

def collect_defined_objects(data: Dict) -> Dict[str, Set[str]]:
    """Collect defined enabled object names per QM."""
    all_objects = {}
    for qm, categories in data.items():
        qm_up = qm.upper()
        if not isinstance(categories, dict):
            continue
        for cat, objs in categories.items():
            if not isinstance(objs, list):
                continue
            for obj in objs:
                name = obj.get('NAME') or obj.get('name')
                state = obj.get('STATE', obj.get('state', True))
                if name and str(state).lower() == 'true':
                    all_objects.setdefault(qm_up, set()).add(name.upper())
    return all_objects

def validate_queue_manager(qm: str) -> bool:
    """Validate if queue manager is in the allowed list."""
    return qm.upper() in Config.VALID_QMS

def validate_object_name_prefix(obj_name: str, middleware_ids: List[str]) -> bool:
    """Validate if object name starts with allowed prefix."""
    if not obj_name or not middleware_ids:
        return False
    return any(obj_name.lower().startswith(mid.lower()) for mid in middleware_ids)

# Global user manager instance
user_manager = UserManager()
