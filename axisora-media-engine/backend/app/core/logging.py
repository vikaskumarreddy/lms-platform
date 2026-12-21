import json
import logging
import re
from datetime import datetime, timezone

SECRET_PATTERNS = re.compile(
    r"(api[_-]?key|token|secret|password|authorization|client_secret|access_token|refresh_token)"
    r"([\"']?\s*[:=]\s*[\"']?)([^\s\"',}&]+)",
    re.IGNORECASE,
)


def redact_secrets(text: str) -> str:
    return SECRET_PATTERNS.sub(r"\1\2[REDACTED]", text)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = redact_secrets(record.getMessage())
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": msg,
        }
        if record.exc_info:
            payload["exc"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> None:
    root = logging.getLogger()
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
    root.setLevel(logging.INFO)
