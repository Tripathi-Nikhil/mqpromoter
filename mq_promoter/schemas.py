from config import Config

# MQ Object Schemas
QLOCAL_SCHEMA = {
    "ACCTQ": ["QMGR", "ON", "OFF"], "BOQNAME": "string", "BOTHRESH": "integer", "CAPEXPRY": ["NOLIMIT", "integer"],
    "CLCHNAME": "string", "CLUSNL": "string", "CLUSTER": "string", "CLWLPRTY": "integer", "CLWLRANK": "integer",
    "CLWLUSEQ": ["LOCAL", "ANY", "QMGR"], "CUSTOM": "string", "DEFBIND": ["NOTFIXED", "OPEN", "GROUP"],
    "DEFPRESP": ["SYNC", "ASYNC"], "DEFPRTY": "integer", "DEFPSIST": ["YES", "NO"], "DEFREADA": ["NO", "YES", "DISABLED"],
    "DEFSOPT": ["EXCL", "SHARED"], "DESCR": "string", "DISTL": ["YES", "NO"], "GET": ["ENABLED", "DISABLED"],
    "HARDENBO": "flag", "NOHARDENBO": "flag", "IMGRCOVQ": ["YES", "NO", "QMGR"], "INITQ": "string", "MAXDEPTH": "integer",
    "MAXFSIZE": ["DEFAULT", "integer"], "MAXMSGL": "integer", "MONQ": ["OFF", "QMGR", "LOW", "MEDIUM", "HIGH"],
    "MSGDLVSQ": ["PRIORITY", "FIFO"], "NPMCLASS": ["NORMAL", "HIGH"], "PROCESS": "string",
    "PROPCTL": ["COMPAT", "NONE", "ALL", "FORCE", "V6COMPAT"], "PUT": ["ENABLED", "DISABLED"], "QDEPTHHI": "integer",
    "QDEPTHLO": "integer", "QDPHIEV": ["ENABLED", "DISABLED"], "QDPLOEV": ["ENABLED", "DISABLED"],
    "QDPMAXEV": ["ENABLED", "DISABLED"], "QSVCIEV": ["NONE", "HIGH", "OK"], "QSVCINT": "integer",
    "RETINTVL": "integer", "SCOPE": ["QMGR", "CELL"], "SHARE": "flag", "NOSHARE": "flag", "STATQ": ["QMGR", "ON", "OFF"],
    "STREAMQ": "string", "STRMQOS": ["BESTEF", "MUSTDUP"], "TRIGDATA": "string", "TRIGDPTH": "integer", "TRIGGER": "flag",
    "NOTRIGGER": "flag", "TRIGMPRI": "integer", "TRIGTYPE": ["FIRST", "EVERY", "DEPTH", "NONE"], "USAGE": ["NORMAL", "XMITQ"],
}

QALIAS_SCHEMA = {
    "CAPEXPRY": ["NOLIMIT", "integer"], "CLUSNL": "string", "CLUSTER": "string", "CLWLPRTY": "integer", "CLWLRANK": "integer",
    "CUSTOM": "string", "DEFBIND": ["NOTFIXED", "OPEN", "GROUP"], "DEFPRESP": ["SYNC", "ASYNC"], "DEFPRTY": "integer",
    "DEFPSIST": ["YES", "NO"], "DEFREADA": ["NO", "YES", "DISABLED"], "DESCR": "string", "GET": ["ENABLED", "DISABLED"],
    "PUT": ["ENABLED", "DISABLED"], "PROPCTL": ["COMPAT", "NONE", "ALL", "FORCE", "V6COMPAT"],
    "SCOPE": ["QMGR", "CELL"], "TARGET": "string", "TARGTYPE": ["QUEUE", "TOPIC"],
}

SUB_SCHEMA = {
    "TOPICSTR": "string", "TOPICOBJ": "string", "DEST": "string", "DESTQMGR": "string", "DESTCORL": "string",
    "EXPIRY": ["UNLIMITED", "integer"], "PUBPRTY": ["ASPUB", "ASQDEF", "integer"], "PUBACCT": "string", "PUBAPPID": "string",
    "SELECTOR": "string", "USERDATA": "string", "DESTCLAS": ["MANAGED", "PROVIDED"], "PSPROP": ["NONE", "COMPAT", "RFH2", "MSGPROP"],
    "REQONLY": ["YES", "NO"], "SUBLEVEL": "integer", "SUBUSER": "string", "SUBSCOPE": ["ALL", "QMGR"],
    "VARUSER": ["ANY", "FIXED"], "WSCHEMA": ["CHAR", "TOPIC"],
}

PROCESS_SCHEMA = {
    "APPLICID": "string", "APPLTYPE": ["CICS", "DEF", "UNIX", "WINDOWS", "WINDOWSNT", "OS400", "integer"],
    "DESCR": "string", "ENVRDATA": "string", "USERDATA": "string",
}

AUTHREC_SCHEMA = {
    "profile": "string",
    "group": "string",
    "type": ["QUEUE", "TOPIC", "PROCESS", "NAMELIST", "CHANNEL"],
    "auths": ["ALLADM", "CONNECT", "INQUIRE", "PUT", "GET", "BROWSE", "INPUT", "OUTPUT", "SETID", "SETALL", "PASSID", "PASSALL",
              "SYSTEM", "PUBLISH", "SUBSCRIBE", "RESUME", "CHG", "CLR", "DLT", "DSP", "INQ", "SET"]
}

CHANNEL_SCHEMA = {
    "CHLTYPE": ["SDR", "SVR", "RCVR", "RQSTR", "CLNTCONN", "SVRCONN", "CLUSSDR", "CLUSRCVR"],
    "CONNAME": "string", "DESCR": "string", "MAXMSGL": "integer", "TRPTYPE": ["TCP", "LU62", "NETBIOS", "SPX"],
    "XMITQ": "string", "MCAUSER": "string", "SSLCIPH": "string", "SSLCAUTH": ["REQUIRED", "OPTIONAL"],
    "HBINT": "integer", "KAINT": ["AUTO", "integer"], "DISCINT": "integer", "SHARECNV": "integer",
    "MAXINST": "integer", "MAXINSTC": "integer", "MONCHL": ["OFF", "QMGR", "LOW", "MEDIUM", "HIGH"],
}

CHLAUTH_SCHEMA = {
    "type": ["ADDRESSMAP", "USERMAP", "QMGRMAP", "SSLPEERMAP", "BLOCKADDR", "BLOCKUSER"],
    "address": "string", "clntuser": "string", "qmname": "string", "sslpeer": "string",
    "usersrc": ["CHANNEL", "MAP", "NOACCESS"], "mcauser": "string", "action": ["ADD", "REPLACE", "REMOVE"],
}

# Category to object type mappings
CATEGORY_TO_TYPES = {
    "queues": ["QLOCAL", "QALIAS", "local_queue", "alias_queue"],
    "subscriptions": ["subscription"],
    "processes": ["process"],
    "channels": ["channel"],
    "authrec": ["authrec"]
}
