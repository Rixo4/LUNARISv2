"""Structured logging & per-request correlation IDs with secret redaction (Task 03 & 18)."""
from __future__ import annotations

import contextvars
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

correlation_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("lunaris_correlation_id", default="-")

_SECRET_PATTERN = re.compile(
    r"(bearer\s+[A-Za-z0-9._\-]+|(?:redis|postgres|postgresql|rediss)://[^:@\s]+:[^@\s]+@|token=[A-Za-z0-9._\-]+|api_key=[A-Za-z0-9._\-]+)",
    flags=re.IGNORECASE,
)


def redact_secrets(text: str) -> str:
    """Redact credentials/tokens from logs and exception messages."""
    return _SECRET_PATTERN.sub("[REDACTED]", str(text))


class CorrelationJsonFormatter(logging.Formatter):
    """Structured JSON line formatter capturing correlation ID and sanitized message."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": correlation_id_var.get("-"),
            "message": redact_secrets(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure root `lunaris.backend` logger cleanly without duplicating handlers."""
    logger = logging.getLogger("lunaris.backend")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(CorrelationJsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger
