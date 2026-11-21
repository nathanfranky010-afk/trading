"""JSON logs on stdout. The SDK is not configured here."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from app.core.redaction import redact

_CONFIGURED = False
FIELDS = (
    "process_role",
    "mode",
    "database",
    "revision",
    "stream",
    "job_id",
    "height",
    "head",
    "spec_version",
    "lag_blocks",
    "rows",
    "status",
    "alert",
    "exit_code",
    "error_class",
)


class JsonFormatter(logging.Formatter):
    """One JSON object per line."""

    def __init__(self, process: str) -> None:
        super().__init__()
        self._process = process

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "process": self._process,
            "message": redact(record.getMessage()),
        }
        for name in FIELDS:
            value = getattr(record, name, None)
            if value is not None:
                payload[name] = redact(value) if isinstance(value, str) else value
        if record.exc_info and record.exc_info[0] is not None:
            payload["error_class"] = record.exc_info[0].__name__
        return json.dumps(payload, default=str)


def configure_logging(level: str, process: str) -> None:
    """Attach one stdout handler to the btis logger. Safe to call again."""
    global _CONFIGURED
    logger = logging.getLogger("btis")
    logger.setLevel(level.upper())
    logger.handlers.clear()
    logger.propagate = False
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter(process))
    logger.addHandler(handler)
    _CONFIGURED = True


def is_configured() -> bool:
    return _CONFIGURED
