"""Structured, redacted logging, correlation IDs, and lightweight local metrics."""

from __future__ import annotations

import contextlib
import contextvars
import json
import logging
import re
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)
run_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("run_id", default=None)
task_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("task_id", default=None)
attempt_no_var: contextvars.ContextVar[int | None] = contextvars.ContextVar("attempt_no", default=None)

_SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "token",
        "access_token",
        "refresh_token",
        "api_key",
        "apikey",
        "secret",
        "api_secret",
        "password",
        "cookie",
        "set-cookie",
        "rl_access_token",
        "upstox_analytics_token",
        "nvidia_api_key",
        "app_access_token",
    }
)

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-~+/=]+", re.IGNORECASE)
_KV_SECRET_RE = re.compile(
    r"((?:api_key|token|secret|password|rl_access_token)\s*[=:]\s*)([^\s,;\"']+)",
    re.IGNORECASE,
)
_NVAPI_RE = re.compile(r"nvapi-[A-Za-z0-9_\-]+", re.IGNORECASE)
_PG_CRED_RE = re.compile(r"(postgresql(?:\+\w+)?://[^:/\s]+:)([^@\s]+)(@)", re.IGNORECASE)


def redact_text(value: str) -> str:
    """Scrub credentials, bearer tokens, and DB passwords from log strings."""
    out = _BEARER_RE.sub(r"\1[REDACTED]", value)
    out = _KV_SECRET_RE.sub(r"\1[REDACTED]", out)
    out = _NVAPI_RE.sub("[REDACTED]", out)
    out = _PG_CRED_RE.sub(r"\1[REDACTED]\3", out)
    return out


def redact_value(val: Any) -> Any:
    if isinstance(val, str):
        return redact_text(val)
    if isinstance(val, dict):
        return {k: ("[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS else redact_value(v)) for k, v in val.items()}
    if isinstance(val, list):
        return [redact_value(item) for item in val]
    return val


@contextlib.contextmanager
def correlation_context(
    *,
    request_id: str | None = None,
    run_id: str | None = None,
    task_id: str | None = None,
    attempt_no: int | None = None,
) -> Iterator[None]:
    """Bind correlation identifiers for the current execution scope."""
    tokens: list[tuple[contextvars.ContextVar[Any], contextvars.Token[Any]]] = []
    if request_id is not None:
        tokens.append((request_id_var, request_id_var.set(request_id)))
    if run_id is not None:
        tokens.append((run_id_var, run_id_var.set(run_id)))
    if task_id is not None:
        tokens.append((task_id_var, task_id_var.set(task_id)))
    if attempt_no is not None:
        tokens.append((attempt_no_var, attempt_no_var.set(attempt_no)))
    try:
        yield
    finally:
        for var, tok in reversed(tokens):
            var.reset(tok)


class JsonLogFormatter(logging.Formatter):
    """Single-line JSON log formatter with correlation IDs and secret redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact_text(record.getMessage()),
        }
        req_id = request_id_var.get()
        if req_id:
            payload["request_id"] = req_id
        rid = run_id_var.get()
        if rid:
            payload["run_id"] = rid
        tid = task_id_var.get()
        if tid:
            payload["task_id"] = tid
        att = attempt_no_var.get()
        if att is not None:
            payload["attempt_no"] = att
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload["fields"] = redact_value(fields)
        if record.exc_info:
            payload["exc"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(*, level: int = logging.INFO) -> logging.Logger:
    """Configure the root `research_app` structured logger idempotently."""
    logger = logging.getLogger("research_app")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(level)
    return logger


def log_event(logger: logging.Logger, level: int, message: str, **fields: Any) -> None:
    logger.log(level, message, extra={"fields": fields})


class LocalMetrics:
    """Thread-safe in-process counters and duration summaries for local observability."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, int] = {}
        self._durations_ms: dict[str, list[float]] = {}
        self._started_at = time.monotonic()

    def inc(self, name: str, value: int = 1) -> None:
        with self._lock:
            self._counters[name] = self._counters.get(name, 0) + value

    def observe_ms(self, name: str, duration_ms: float) -> None:
        with self._lock:
            bucket = self._durations_ms.setdefault(name, [])
            bucket.append(round(duration_ms, 3))
            if len(bucket) > 500:
                del bucket[: len(bucket) - 500]

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            timings: dict[str, dict[str, float | int]] = {}
            for name, vals in self._durations_ms.items():
                ordered = sorted(vals)
                n = len(ordered)
                timings[name] = {
                    "count": n,
                    "p50_ms": ordered[n // 2],
                    "p95_ms": ordered[int(0.95 * (n - 1))],
                    "max_ms": ordered[-1],
                }
            return {
                "uptime_seconds": round(time.monotonic() - self._started_at, 1),
                "counters": dict(self._counters),
                "timings_ms": timings,
            }


METRICS = LocalMetrics()
