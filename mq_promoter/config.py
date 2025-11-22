import os
from typing import Dict, List, Tuple

# Flask Configuration
class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'change-this-secret-key')
    DEBUG = os.environ.get('DEBUG', 'False').lower() == 'true'
    
    # IBM MQ REST API Configuration
    MQ_BASE_URL = os.environ.get('MQ_BASE_URL', 'https://mqweb:9443/ibmmq/rest/v2/admin/action/qmgr')
    MQ_USERNAME = os.environ.get('MQ_USERNAME', 'mqm')
    MQ_PASSWORD = os.environ.get('MQ_PASSWORD')
    MQ_TIMEOUT = int(os.environ.get('MQ_TIMEOUT', '30'))
    MQ_VERIFY_SSL = os.environ.get('MQ_VERIFY_SSL', 'False').lower() == 'true'
    
    # File paths
    USERS_FILE = os.environ.get('USERS_FILE', os.path.join('static', 'users'))
    GROUPS_FILE = os.environ.get('GROUPS_FILE', os.path.join('static', 'groups'))
    
    # Valid Queue Managers
    VALID_QMS = ["QM1", "QM2", "QM3", "QM4", "MQWEB"]
    
    # Middleware IDs
    MIDDLEWAREIDS = ["SBI", "CANARA", "HDFC", "IDFC", "ICICI", "AXIS", "KOTAK", "BOI", "IB", "UBI"]

# Authentication credentials
MQ_AUTH: Tuple[str, str] = (Config.MQ_USERNAME, Config.MQ_PASSWORD)

# Headers for MQ REST API
MQ_HEADERS = {"ibm-mq-rest-csrf-token": "nocheck"}
