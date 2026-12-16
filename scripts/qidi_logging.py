"""Unified logging for QidiWork Research Analysis Skill.

Every log record carries a timezone-aware ISO-8601 timestamp, level, logger,
function, source file/line and trace_id.  Logs are written to stderr and to a
daily file ``<log_dir>/app-YYYYMMDD.log`` with retention controlled by
``QIDI_LOG_RETENTION_DAYS`` (default 14 days).

Usage::

    from qidi_logging import configure_logging, get_logger, new_trace_id
    trace_id = new_trace_id()
    logger = configure_logging(log_dir="logs", trace_id=trace_id)
    logger.info("stage started", extra={"stage": "profile"})
"""

from __future__ import annotations

import datetime as _dt
import logging
import os
import re
import sys
import uuid
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Iterable

_TRACE_ID: ContextVar[str] = ContextVar("qidi_trace_id", default="-")
_LOGGER_NAME = "qidi"
_DEFAULT_RETENTION_DAYS = 14
_LOG_FILE_RE = re.compile(r"^app-(\d{8})\.log$")


def new_trace_id() -> str:
    """Return a short unique trace id for one CLI invocation / task."""

    return uuid.uuid4().hex[:12]


def set_trace_id(trace_id: str | None) -> str:
    """Set and return the current trace id (``-`` when None)."""

    value = (trace_id or "-").strip() or "-"
    _TRACE_ID.set(value)
    return value


def get_trace_id() -> str:
    """Return the trace id currently bound to this task."""

    return _TRACE_ID.get()


class _ISOFormatter(logging.Formatter):
    """Formatter with timezone-aware ISO-8601 timestamp (colon in offset)."""

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:  # noqa: N802
        return _dt.datetime.fromtimestamp(record.created).astimezone().isoformat(timespec="seconds")


class _TraceFilter(logging.Filter):
    """Attach the current trace id to every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = get_trace_id()
        return True


class _DailyFileHandler(logging.Handler):
    """Append log lines to ``app-YYYYMMDD.log``; roll over by local date."""

    def __init__(self, log_dir: Path, retention_days: int = _DEFAULT_RETENTION_DAYS) -> None:
        super().__init__()
        self.log_dir = Path(log_dir)
        self.retention_days = max(1, int(retention_days))
        self._current_date: str | None = None
        self._stream = None
        self._lock_for_io = __import__("threading").Lock()
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._cleanup_old()

    def _today(self) -> str:
        return _dt.datetime.now().astimezone().strftime("%Y%m%d")

    def _open_for_today(self) -> None:
        today = self._today()
        if self._current_date == today and self._stream is not None:
            return
        if self._stream is not None:
            try:
                self._stream.close()
            finally:
                self._stream = None
        # File is opened lazily; if opening fails, the logging framework calls
        # handleError() and we keep the console handler working.
        self._stream = open(self.log_dir / f"app-{today}.log", "a", encoding="utf-8")
        self._current_date = today
        self._cleanup_old()

    def _cleanup_old(self) -> None:
        cutoff = _dt.datetime.now().astimezone().date() - _dt.timedelta(days=self.retention_days - 1)
        try:
            for item in self.log_dir.iterdir():
                match = _LOG_FILE_RE.match(item.name)
                if not match:
                    continue
                try:
                    file_date = _dt.datetime.strptime(match.group(1), "%Y%m%d").date()
                except ValueError:
                    continue
                if file_date < cutoff and item.is_file():
                    item.unlink()
        except OSError as exc:  # cleanup must never prevent logging
            print(f"qidi_logging: log cleanup failed in {self.log_dir}: {exc}", file=sys.stderr)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            with self._lock_for_io:
                self._open_for_today()
                message = self.format(record)
                assert self._stream is not None
                self._stream.write(message + "\n")
                self._stream.flush()
        except Exception:  # noqa: BLE001 - logging must not crash the app
            self.handleError(record)

    def close(self) -> None:
        with self._lock_for_io:
            if self._stream is not None:
                try:
                    self._stream.close()
                finally:
                    self._stream = None
        super().close()


def _coerce_level(level: str | int | None) -> int:
    if isinstance(level, int):
        return level
    raw = (level or os.environ.get("QIDI_LOG_LEVEL") or "INFO").strip().upper()
    return getattr(logging, raw, logging.INFO) if raw in {"DEBUG", "INFO", "WARNING", "WARN", "ERROR", "CRITICAL"} else logging.INFO


def configure_logging(
    log_dir: str | os.PathLike[str] = "logs",
    *,
    level: str | int | None = None,
    console: bool = True,
    trace_id: str | None = None,
    retention_days: int | None = None,
) -> logging.Logger:
    """Configure the package logger once and return it.

    The function is idempotent: existing handlers on the ``qidi`` logger are
    closed and replaced so repeated calls (tests, embedded runs) do not
    duplicate output.
    """

    if trace_id is not None:
        set_trace_id(trace_id)
    real_level = _coerce_level(level)
    retention = retention_days
    if retention is None:
        try:
            retention = int(os.environ.get("QIDI_LOG_RETENTION_DAYS", str(_DEFAULT_RETENTION_DAYS)))
        except ValueError:
            retention = _DEFAULT_RETENTION_DAYS

    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(real_level)
    logger.propagate = False
    for handler in list(logger.handlers):
        try:
            handler.close()
        finally:
            logger.removeHandler(handler)

    fmt = _ISOFormatter(
        fmt="%(asctime)s %(levelname)s %(name)s %(funcName)s %(filename)s:%(lineno)d [%(trace_id)s] %(message)s",
    )
    trace_filter = _TraceFilter()

    file_handler = _DailyFileHandler(Path(log_dir), retention_days=retention)
    file_handler.setLevel(real_level)
    file_handler.setFormatter(fmt)
    file_handler.addFilter(trace_filter)
    logger.addHandler(file_handler)

    if console:
        stream_handler = logging.StreamHandler(stream=sys.stderr)
        stream_handler.setLevel(real_level)
        stream_handler.setFormatter(fmt)
        stream_handler.addFilter(trace_filter)
        logger.addHandler(stream_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger of the configured ``qidi`` logger."""

    full = name if name.startswith(_LOGGER_NAME) else f"{_LOGGER_NAME}.{name}"
    return logging.getLogger(full)


def log_environment(logger: logging.Logger, *, version: str, args: Iterable[str] | None = None) -> None:
    """Log a compact, secret-free startup summary."""

    import platform

    logger.info(
        "startup version=%s python=%s platform=%s cwd=%s argv=%s",
        version,
        platform.python_version(),
        platform.platform(),
        Path.cwd(),
        " ".join(args or []),
    )


def summarise_extra(extra: dict[str, Any] | None) -> dict[str, Any]:
    """Return a shallow copy safe for ``logger.info(..., extra=...)``."""

    reserved = {
        "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
        "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
        "created", "msecs", "relativeCreated", "thread", "threadName",
        "processName", "process", "message", "asctime", "trace_id",
    }
    return {k: v for k, v in (extra or {}).items() if k not in reserved}


__all__ = [
    "configure_logging",
    "get_logger",
    "get_trace_id",
    "log_environment",
    "new_trace_id",
    "set_trace_id",
    "summarise_extra",
]
