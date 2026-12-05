"""Structured logging setup.

Uses the standard ``logging`` module with a JSON-ish formatter so that
logs are machine-parseable. Writes to both stderr and the configured
log file (when writable).

The :func:`get_logger` helper returns a :class:`Logger` that accepts
arbitrary keyword arguments in log calls, which are rendered as
extra fields in the JSON output.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

_LOGGER_NAME = "llmstats"


class _JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON."""

    def format(self, record: logging.LogRecord) -> str:  # noqa: D401
        payload = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(record.created)),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        # Merge in any extra fields passed as kwargs.
        for key, value in record.__dict__.items():
            if key not in {
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "exc_info", "exc_text", "stack_info",
                "lineno", "funcName", "created", "msecs", "relativeCreated",
                "thread", "threadName", "processName", "process", "message",
                "taskName",
            }:
                payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


class Logger:
    """Thin wrapper around ``logging.Logger`` that accepts kwargs.

    All log methods accept arbitrary keyword arguments that are
    serialized as extra fields in the JSON log output.
    """

    def __init__(self, name: str) -> None:
        self._logger = logging.getLogger(name)

    @property
    def name(self) -> str:
        return self._logger.name

    def debug(self, message: str, **kwargs: Any) -> None:
        self._logger.debug(message, extra=kwargs)

    def info(self, message: str, **kwargs: Any) -> None:
        self._logger.info(message, extra=kwargs)

    def warning(self, message: str, **kwargs: Any) -> None:
        self._logger.warning(message, extra=kwargs)

    def error(self, message: str, **kwargs: Any) -> None:
        self._logger.error(message, extra=kwargs)

    def exception(self, message: str, **kwargs: Any) -> None:
        self._logger.exception(message, extra=kwargs)

    def isEnabledFor(self, level: int) -> bool:  # noqa: N802
        return self._logger.isEnabledFor(level)


def setup_logging(
    level: str = "INFO",
    log_file: Path | None = None,
    name: str = _LOGGER_NAME,
) -> Logger:
    """Configure and return the application logger.

    Args:
        level: Log level name (e.g. ``"INFO"``).
        log_file: Optional path to a log file. If the directory is not
            writable, logging falls back to stderr only.
        name: Logger name.
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()

    formatter = _JsonFormatter()

    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setFormatter(formatter)
    stderr_handler.setLevel(logging.WARNING)
    logger.addHandler(stderr_handler)

    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setFormatter(formatter)
    stdout_handler.setLevel(logging.DEBUG)
    logger.addHandler(stdout_handler)

    if log_file is not None:
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(log_file)
            file_handler.setFormatter(formatter)
            file_handler.setLevel(logging.DEBUG)
            logger.addHandler(file_handler)
        except OSError:
            # File logging is best-effort; never crash the app.
            pass

    logger.propagate = False
    return Logger(name)


def get_logger(name: str = _LOGGER_NAME) -> Logger:
    """Return a child logger under the application root."""
    return Logger(name)


__all__ = ["setup_logging", "get_logger", "Logger"]