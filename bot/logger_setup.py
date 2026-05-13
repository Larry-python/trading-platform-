from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone

_configured = False


def configure_bot_logging(
    log_dir: str,
    level: int = logging.INFO,
    jsonl_name: str | None = None,
) -> logging.Logger:
    """Attach a 'scalping' logger with console + optional JSON-lines file."""
    global _configured
    os.makedirs(log_dir, exist_ok=True)
    log = logging.getLogger("scalping")
    log.setLevel(level)
    if _configured:
        return log
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    log.addHandler(sh)
    if jsonl_name:
        path = os.path.join(log_dir, jsonl_name)

        class _JsonlFormatter(logging.Formatter):
            def format(self, record: logging.LogRecord) -> str:
                return json.dumps(
                    {
                        "ts": datetime.now(timezone.utc).isoformat(),
                        "level": record.levelname,
                        "logger": record.name,
                        "message": record.getMessage(),
                    },
                    ensure_ascii=False,
                )

        fh = logging.FileHandler(path, encoding="utf-8")
        fh.setFormatter(_JsonlFormatter())
        log.addHandler(fh)
    _configured = True
    return log


def get_bot_logger(name: str = "scalping") -> logging.Logger:
    return logging.getLogger(name)
