"""One JSON line per event, on standard error. Set BLOCKWISE_LOG=DEBUG|INFO|WARNING (default WARNING)."""
import json
import logging
import os
import sys
import time


class _Json(logging.Formatter):
    def format(self, r: logging.LogRecord) -> str:
        row = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(r.created)), "level": r.levelname, "event": r.getMessage(),
               **getattr(r, "data", {})}
        if r.exc_info:
            row["error"] = self.formatException(r.exc_info).splitlines()[-1]
        return json.dumps(row, default=str)


def get(name: str = "blockwise") -> logging.Logger:
    log = logging.getLogger(name)
    if not log.handlers:
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(_Json())
        log.addHandler(h)
        log.setLevel(os.environ.get("BLOCKWISE_LOG", "WARNING").upper())
        log.propagate = False
    return log


def event(name: str, level: int = logging.INFO, **data) -> None:
    get().log(level, name, extra={"data": data})
