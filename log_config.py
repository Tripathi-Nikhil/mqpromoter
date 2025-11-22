"""
ELK-Optimized JSON Logging for IBM MQ Promoter
Author: Gyan
Purpose: Generate ECS-compliant, structured JSON logs for ELK ingestion.
"""

import logging
import logging.config
import json
import os
from datetime import datetime


# =========================================
# 🧠 Custom ELK JSON Formatter
# =========================================
class ELKJSONFormatter(logging.Formatter):
    """Custom JSON formatter optimized for Elastic Common Schema (ECS)."""

    def format(self, record):
        """Format log record as ECS-compliant JSON."""

        log = {
            "@timestamp": datetime.utcnow().isoformat() + "Z",
            "ecs.version": "8.0.0",

            # Core event details
            "event.type": getattr(record, "event_type", "log"),
            "event.category": "application",
            "event.action": f"mq.{getattr(record, 'event_type', 'log')}",
            "event.outcome": getattr(record, "outcome", "unknown"),

            # Log metadata
            "log.level": record.levelname.lower(),
            "log.logger": record.name,

            # Service details
            "service.name": "ibm-mq-promoter",
            "service.version": "1.0.0",
            "service.environment": os.environ.get("ENVIRONMENT", "production"),

            # Host
            "host.name": os.environ.get("HOSTNAME", os.uname().nodename if hasattr(os, "uname") else "mqpromoter"),

            # Source details
            "source.module": record.module,
            "source.function": record.funcName,
            "source.line": record.lineno,
            "source.file": record.pathname,

            # Human-readable log
            "message": record.getMessage(),
        }

        # 🧩 Trace ID
        if hasattr(record, "trace_id"):
            log["trace.id"] = record.trace_id

        # 👤 User info
        if hasattr(record, "user_id"):
            log["user.id"] = record.user_id
        if hasattr(record, "user_name"):
            log["user.name"] = record.user_name

        # 💬 MQ Info
        if hasattr(record, "queue_managers"):
            log["mq.queue_managers"] = record.queue_managers
        if hasattr(record, "mq_operation"):
            log["mq.operation.type"] = record.mq_operation

        # ⏱ Duration
        if hasattr(record, "duration_ms"):
            duration_ms = record.duration_ms
            log["event.duration"] = int(duration_ms * 1e6)  # nanoseconds
            log["mq.operation.duration_ms"] = duration_ms

        # ⚠️ Exception details
        if record.exc_info:
            log["error.message"] = str(record.exc_info[1])
            log["error.type"] = record.exc_info[0].__name__ if record.exc_info[0] else "Exception"
            log["error.stack_trace"] = self.formatException(record.exc_info)

        # 🧠 Extra fields (details.*)
        extra_fields = getattr(record, "extra_fields", {})
        for key, value in extra_fields.items():
            log[f"mq.details.{key}"] = value

        # 🏷 Labels for filtering
        log["labels"] = {
            "application": "mq-promoter",
            "log_level": record.levelname.lower(),
            "action_type": getattr(record, "event_type", "unknown"),
        }

        return json.dumps(log, ensure_ascii=False, separators=(",", ":"), default=str)


# =========================================
# ⚙️ Logging Configuration
# =========================================
def setup_logging():
    """Initialize ELK-compatible structured logging."""

    os.makedirs("logs", exist_ok=True)

    LOGGING_CONFIG = {
        "version": 1,
        "disable_existing_loggers": False,

        "formatters": {
            "elk_json": {"()": ELKJSONFormatter},
            "standard": {
                "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
        },

        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "level": "INFO",
                "formatter": "standard",
                "stream": "ext://sys.stdout",
            },
            "json_file": {
                "class": "logging.handlers.RotatingFileHandler",
                "level": "INFO",
                "formatter": "elk_json",
                "filename": "logs/promoter.json",
                "maxBytes": 10 * 1024 * 1024,  # 10MB
                "backupCount": 5,
                "encoding": "utf-8",
            },
            "error_file": {
                "class": "logging.handlers.RotatingFileHandler",
                "level": "ERROR",
                "formatter": "elk_json",
                "filename": "logs/error.json",
                "maxBytes": 10 * 1024 * 1024,
                "backupCount": 5,
                "encoding": "utf-8",
            },
        },

        "loggers": {
            "mq_promoter": {
                "level": "INFO",
                "handlers": ["console", "json_file", "error_file"],
                "propagate": False,
            },
            "werkzeug": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "urllib3": {"level": "WARNING", "handlers": ["console"], "propagate": False},
        },

        "root": {"level": "INFO", "handlers": ["console", "json_file"]},
    }

    logging.config.dictConfig(LOGGING_CONFIG)


# =========================================
# 🧪 Example Usage
# =========================================
if __name__ == "__main__":
    setup_logging()
    logger = logging.getLogger("mq_promoter")

    # Example 1: Application start
    logger.info("Application started successfully")

    # Example 2: MQ Validation Log
    logger.info(
        "User performed MQ validation",
        extra={
            "event_type": "validate",
            "outcome": "success",
            "user_id": "12",
            "user_name": "swati",
            "queue_managers": ["QM1", "QM2"],
            "mq_operation": "validate",
            "duration_ms": 1234,
            "trace_id": "swati_validate_20251027123456",
            "extra_fields": {
                "yaml_size_bytes": 1024,
                "total_objects": 5,
                "queue_manager_count": 2,
            },
        },
    )

    # Example 3: Error Handling
    try:
        raise ValueError("Invalid configuration detected")
    except Exception:
        logger.error(
            "Validation failed due to configuration error",
            exc_info=True,
            extra={
                "event_type": "validate",
                "outcome": "error",
                "user_id": "12",
                "user_name": "swati",
                "trace_id": "swati_validate_20251027123457",
            },
        )

    # Example 4: MQ Implementation Log
    logger.info(
        "Implementation completed successfully",
        extra={
            "event_type": "implement",
            "outcome": "success",
            "user_id": "12",
            "user_name": "swati",
            "queue_managers": ["QM1"],
            "mq_operation": "implement",
            "duration_ms": 5678,
            "trace_id": "swati_implement_20251027123458",
            "extra_fields": {
                "commands_executed": 10,
                "success_count": 10,
                "error_count": 0,
            },
        },
    )
