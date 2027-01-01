"""Application logs: one JSON object per line on standard output, where Docker collects them.

Never log request bodies, query strings, passwords, tokens, keys or evidence content. The security audit log is something
else: it is in the database (app/audit.py).
  INFO      normal work, including one line per request
  WARNING   refused or postponed, and the system goes on by itself
  ERROR     something failed that a person asked for
  CRITICAL  records may be damaged or incomplete, and somebody has to look
"""

import json
import logging
import sys
from datetime import UTC, datetime

from .audit import request_id

requests = logging.getLogger("app.requests")


class JsonLines(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname, "logger": record.name, "message": record.getMessage(),
        }
        if current := request_id.get():
            line["request_id"] = current
        line |= getattr(record, "fields", {})
        if record.exc_info and record.exc_info[0]:
            line["error"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False, default=str)


def configure() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLines())
    logging.basicConfig(handlers=[handler])
    logging.getLogger().setLevel(logging.INFO)
    for name in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers, logger.propagate = [], True
    # Replaced by the line below, which has no query string: the address Google returns to contains a code.
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("httpx").setLevel(logging.WARNING)  # addresses can contain keys
    logging.getLogger("alembic").setLevel(logging.WARNING)


def request_finished(method: str, path: str, status: int, seconds: float, ip: str) -> None:
    if path == "/api/health" and status == 200:
        return  # asked every few seconds
    level = logging.ERROR if status >= 500 else logging.WARNING if status in (401, 403, 409, 413, 429) else logging.INFO
    requests.log(level, "%s %s %s", method, path, status, extra={"fields": {"status": status, "ms": round(seconds * 1000), "ip": ip}})
