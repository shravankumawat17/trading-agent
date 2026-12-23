"""Typed provider errors and HTTP failure classification.

All adapter failures are converted into ``ProviderError`` subclasses carrying a
stable code, retryability, data status and redacted message. Raw provider
exception text and credentials are never surfaced directly to callers or logs.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from enum import StrEnum

from research_app.contracts import DataStatus, ProviderResult, Rights

_TOKEN_PATTERN = re.compile(r"(?i)(bearer\s+|basic\s+|token\s*[=:]\s*|access_token\s*[=:]\s*)([^\s,;\"']+)")
_SECRET_KEYS = ("access_token", "token", "authorization", "api_key", "client_secret")


class ErrorCategory(StrEnum):
    AUTH = "auth"
    ENTITLEMENT = "entitlement"
    RATE_LIMIT = "rate_limit"
    TIMEOUT = "timeout"
    TRANSPORT = "transport"
    SERVER = "server"
    NOT_FOUND = "not_found"
    INVALID_REQUEST = "invalid_request"
    MALFORMED = "malformed"
    UNSUPPORTED = "unsupported"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


def redact_secrets(text: str, secrets: Iterable[str] = ()) -> str:
    """Replace literal secrets and common token-bearing patterns in text."""

    redacted = text
    for secret in sorted({s for s in secrets if s}, key=len, reverse=True):
        redacted = redacted.replace(secret, "[REDACTED]")
    redacted = _TOKEN_PATTERN.sub(r"\1[REDACTED]", redacted)
    for key in _SECRET_KEYS:
        if key == "authorization":
            # Keep the auth scheme visible while redacting the credential itself.
            redacted = re.sub(
                r"(?i)(authorization\s*[=:]\s*)(?!bearer\s|basic\s)([^\s,;&\"']+)",
                r"\1[REDACTED]",
                redacted,
            )
            continue
        redacted = re.sub(
            rf"(?i)({re.escape(key)}\s*[=:]\s*)([^\s,;&\"']+)",
            r"\1[REDACTED]",
            redacted,
        )
    return redacted


class ProviderError(Exception):
    """Base typed provider failure.

    ``status`` is the default data status to expose when converted to a
    ``ProviderResult``; ``message`` is already safe to log/display.
    """

    def __init__(
        self,
        category: ErrorCategory,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        http_status: int | None = None,
        retry_after: float | None = None,
        secrets: Iterable[str] = (),
        status: DataStatus = DataStatus.ERROR,
        quality_flags: Iterable[str] = (),
    ) -> None:
        self.category = category
        self.code = code
        self.message = redact_secrets(message, secrets)
        self.retryable = retryable
        self.http_status = http_status
        self.retry_after = retry_after
        self.status = status
        self.quality_flags = tuple(quality_flags) or (code.lower(),)
        super().__init__(self.message)

    def __str__(self) -> str:
        return self.message


class AuthenticationError(ProviderError):
    def __init__(self, message: str = "provider authentication failed", *, code: str = "AUTH_FAILED") -> None:
        super().__init__(
            ErrorCategory.AUTH,
            code,
            message,
            retryable=False,
            http_status=401,
            status=DataStatus.BLOCKED,
            quality_flags=("auth_blocked",),
        )


class RightsDeniedError(ProviderError):
    def __init__(self, message: str, *, code: str = "RIGHTS_DENIED") -> None:
        super().__init__(
            ErrorCategory.ENTITLEMENT,
            code,
            message,
            retryable=False,
            http_status=403,
            status=DataStatus.BLOCKED,
            quality_flags=("rights_denied", "policy_blocked"),
        )


class UnsupportedCapabilityError(ProviderError):
    def __init__(self, message: str, *, code: str = "CAPABILITY_NOT_SUPPORTED") -> None:
        super().__init__(
            ErrorCategory.UNSUPPORTED,
            code,
            message,
            retryable=False,
            status=DataStatus.BLOCKED,
            quality_flags=("unsupported_capability",),
        )


class MalformedPayloadError(ProviderError):
    def __init__(self, message: str, *, code: str = "MALFORMED_PAYLOAD") -> None:
        super().__init__(
            ErrorCategory.MALFORMED,
            code,
            message,
            retryable=False,
            status=DataStatus.ERROR,
            quality_flags=("malformed_payload",),
        )


class CancelledIngestionError(ProviderError):
    def __init__(self, message: str = "Ingestion cancelled") -> None:
        super().__init__(
            ErrorCategory.CANCELLED,
            "CANCELLED",
            message,
            retryable=False,
            status=DataStatus.BLOCKED,
            quality_flags=("cancelled",),
        )


class PolicyBlockedError(ProviderError):
    def __init__(self, message: str, *, code: str = "POLICY_BLOCKED") -> None:
        super().__init__(
            ErrorCategory.ENTITLEMENT,
            code,
            message,
            retryable=False,
            status=DataStatus.BLOCKED,
            quality_flags=("policy_blocked",),
        )


class AmbiguousInstrumentError(ProviderError):
    def __init__(self, message: str, *, candidates: Iterable[str] = ()) -> None:
        self.candidates = tuple(candidates)
        super().__init__(
            ErrorCategory.INVALID_REQUEST,
            "AMBIGUOUS_INSTRUMENT",
            message,
            retryable=False,
            status=DataStatus.BLOCKED,
            quality_flags=("ambiguous_instrument",),
        )


class UnknownInstrumentError(ProviderError):
    def __init__(self, message: str, *, code: str = "UNKNOWN_INSTRUMENT") -> None:
        super().__init__(
            ErrorCategory.NOT_FOUND,
            code,
            message,
            retryable=False,
            status=DataStatus.MISSING,
            quality_flags=("unknown_instrument",),
        )


class InactiveInstrumentError(ProviderError):
    def __init__(self, message: str, *, code: str = "INSTRUMENT_INACTIVE") -> None:
        super().__init__(
            ErrorCategory.INVALID_REQUEST,
            code,
            message,
            retryable=False,
            status=DataStatus.BLOCKED,
            quality_flags=("inactive_instrument",),
        )


@dataclass(frozen=True)
class HTTPErrorClassification:
    category: ErrorCategory
    code: str
    message: str
    retryable: bool
    status: DataStatus = DataStatus.ERROR
    quality_flags: tuple[str, ...] = field(default_factory=tuple)

    def to_error(
        self,
        *,
        http_status: int | None,
        retry_after: float | None = None,
        secrets: Iterable[str] = (),
    ) -> ProviderError:
        return ProviderError(
            self.category,
            self.code,
            self.message,
            retryable=self.retryable,
            http_status=http_status,
            retry_after=retry_after,
            secrets=secrets,
            status=self.status,
            quality_flags=self.quality_flags or (self.code.lower(),),
        )


def parse_retry_after(value: str | None, *, now: datetime | None = None) -> float | None:
    """Parse an HTTP ``Retry-After`` value (delta seconds or HTTP date)."""

    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except ValueError:
        try:
            when = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        seconds = (when - (now or datetime.now(UTC))).total_seconds()
    return max(0.0, seconds)


def _snippet(content: bytes) -> str:
    text = content.decode("utf-8", errors="replace").strip().replace("\n", " ")
    return text[:160]


def classify_http_status(
    status_code: int,
    content: bytes = b"",
    *,
    retry_after: float | None = None,
) -> HTTPErrorClassification:
    snippet = _snippet(content)
    detail = f" ({snippet})" if snippet else ""
    if status_code == 401:
        return HTTPErrorClassification(
            ErrorCategory.AUTH,
            "HTTP_401",
            f"provider rejected the credential{detail}",
            retryable=False,
            status=DataStatus.BLOCKED,
            quality_flags=("auth_blocked",),
        )
    if status_code == 403:
        return HTTPErrorClassification(
            ErrorCategory.ENTITLEMENT,
            "HTTP_403",
            f"provider denied entitlement or policy access{detail}",
            retryable=False,
            status=DataStatus.BLOCKED,
            quality_flags=("entitlement_blocked",),
        )
    if status_code == 404:
        return HTTPErrorClassification(
            ErrorCategory.NOT_FOUND,
            "HTTP_404",
            f"provider resource or endpoint was not found{detail}",
            retryable=False,
            status=DataStatus.MISSING,
            quality_flags=("provider_not_found",),
        )
    if status_code == 408:
        return HTTPErrorClassification(
            ErrorCategory.TIMEOUT,
            "HTTP_408",
            f"provider request timed out{detail}",
            retryable=True,
            status=DataStatus.ERROR,
            quality_flags=("timeout",),
        )
    if status_code == 429:
        return HTTPErrorClassification(
            ErrorCategory.RATE_LIMIT,
            "HTTP_429",
            f"provider rate limit exceeded{detail}",
            retryable=True,
            status=DataStatus.ERROR,
            quality_flags=("rate_limited",),
        )
    if 500 <= status_code <= 599:
        return HTTPErrorClassification(
            ErrorCategory.SERVER,
            f"HTTP_{status_code}",
            f"provider server failure{detail}",
            retryable=True,
            status=DataStatus.ERROR,
            quality_flags=("provider_server_error",),
        )
    if status_code in {400, 405, 406, 409, 410, 411, 413, 414, 415, 422, 431}:
        return HTTPErrorClassification(
            ErrorCategory.INVALID_REQUEST,
            f"HTTP_{status_code}",
            f"provider rejected the request{detail}",
            retryable=False,
            status=DataStatus.ERROR,
            quality_flags=("invalid_request",),
        )
    return HTTPErrorClassification(
        ErrorCategory.UNKNOWN,
        f"HTTP_{status_code}",
        f"unexpected provider HTTP status {status_code}{detail}",
        retryable=False,
        status=DataStatus.ERROR,
        quality_flags=("unexpected_http_status",),
    )


def error_to_result(
    error: ProviderError,
    *,
    source_id: str,
    provider_version: str,
    capability: str | None = None,
    rights: Rights | None = None,
    artifact_ids: Iterable[str] = (),
    missing_fields: Iterable[str] = (),
) -> ProviderResult:
    """Convert a typed error into a contract-compliant ``ProviderResult``."""

    return ProviderResult(
        status=error.status,
        source_id=source_id,
        provider_version=provider_version,
        capability=capability,
        rights=rights,
        artifact_ids=list(artifact_ids),
        quality_flags=list(error.quality_flags),
        missing_fields=list(missing_fields),
        error=f"{error.code}: {error.message}",
        retryable=error.retryable,
    )


__all__ = [
    "AmbiguousInstrumentError",
    "AuthenticationError",
    "CancelledIngestionError",
    "ErrorCategory",
    "HTTPErrorClassification",
    "InactiveInstrumentError",
    "MalformedPayloadError",
    "PolicyBlockedError",
    "ProviderError",
    "RightsDeniedError",
    "UnknownInstrumentError",
    "UnsupportedCapabilityError",
    "classify_http_status",
    "error_to_result",
    "parse_retry_after",
    "redact_secrets",
]
