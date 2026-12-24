"""Bounded provider HTTP transport with rolling-window rate limits, retries and typed errors.

The transport is injectable: production uses HTTPS via ``httpx`` while tests inject
``httpx.MockTransport`` and never touch the network. Source policy and host allow-lists
are enforced *before* any request is attempted. Tokens are provided per request and are
redacted from error text; they are never logged or embedded in exceptions.
"""

from __future__ import annotations

import asyncio
import inspect
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar
from urllib.parse import urlparse

import httpx

from .errors import (
    CancelledIngestionError,
    ErrorCategory,
    ProviderError,
    RightsDeniedError,
    classify_http_status,
    parse_retry_after,
    redact_secrets,
)
from .rights import AcquisitionMethod, RateLimitRule, SourcePolicy, enforce_acquisition

T = TypeVar("T")


def chunked(items: Sequence[T], size: int) -> list[list[T]]:
    if size <= 0:
        raise ValueError("chunk size must be positive")
    return [list(items[index : index + size]) for index in range(0, len(items), size)]


@dataclass(frozen=True)
class HttpResponse:
    status_code: int
    content: bytes
    headers: dict[str, str]
    attempts: int


class AsyncRateLimiter:
    """Rolling-window limiter enforcing every configured source window simultaneously."""

    def __init__(
        self,
        rules: Iterable[RateLimitRule],
        *,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self._rules = tuple(rules)
        self._clock = clock or time.monotonic
        self._sleep = sleep or asyncio.sleep
        self._history: dict[int, deque[float]] = {index: deque() for index in range(len(self._rules))}
        self._lock = asyncio.Lock()
        self.waits = 0

    @property
    def rules(self) -> tuple[RateLimitRule, ...]:
        return self._rules

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = self._clock()
                wait_seconds = 0.0
                for index, rule in enumerate(self._rules):
                    history = self._history[index]
                    cutoff = now - rule.window_seconds
                    while history and history[0] <= cutoff:
                        history.popleft()
                    if len(history) >= rule.max_requests:
                        wait_seconds = max(wait_seconds, history[0] + rule.window_seconds - now)
                if wait_seconds <= 0:
                    for index in range(len(self._rules)):
                        self._history[index].append(now)
                    return
                self.waits += 1
                await self._sleep(wait_seconds)


class ProviderHTTPClient:
    """HTTP client bound to one documented source policy and credential scope."""

    def __init__(
        self,
        *,
        policy: SourcePolicy,
        transport: httpx.AsyncBaseTransport | None = None,
        token_provider: Callable[[], str | None] | None = None,
        base_url: str | None = None,
        limiter: AsyncRateLimiter | None = None,
        max_concurrency: int = 4,
        timeout_seconds: float = 10.0,
        max_attempts: int = 3,
        base_backoff_seconds: float = 0.5,
        max_backoff_seconds: float = 8.0,
        max_retry_after_seconds: float = 120.0,
        max_response_bytes: int = 25 * 1024 * 1024,
        sleep: Callable[[float], Awaitable[None]] | None = None,
        jitter: Callable[[], float] | None = None,
        should_cancel: Callable[[], bool] | None = None,
        before_request: Callable[[], Awaitable[Any] | Any] | None = None,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be at least 1")
        self.policy = policy
        self._token_provider = token_provider
        if base_url is not None:
            self._base_url: str | None = base_url.rstrip("/")
        elif policy.allowed_hosts:
            self._base_url = f"https://{policy.allowed_hosts[0]}"
        else:
            self._base_url = None
        self._limiter = limiter or AsyncRateLimiter(policy.rate_limits)
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._timeout = timeout_seconds
        self._max_attempts = max_attempts
        self._base_backoff = base_backoff_seconds
        self._max_backoff = max_backoff_seconds
        self._max_retry_after = max_retry_after_seconds
        self._max_response_bytes = max_response_bytes
        self._sleep = sleep or asyncio.sleep
        self._jitter = jitter or (lambda: 0.5 + random.random() * 0.5)
        self._should_cancel = should_cancel
        self._before_request = before_request
        self._client = httpx.AsyncClient(transport=transport, timeout=timeout_seconds)
        self.request_count = 0
        self.succeeded_count = 0
        self.throttled_count = 0
        self.timed_out_count = 0
        self.failed_count = 0
        self.retry_count = 0

    def usage_summary(self) -> dict[str, int]:
        return {
            "attempts": self.request_count,
            "succeeded": self.succeeded_count,
            "throttled": self.throttled_count,
            "timed_out": self.timed_out_count,
            "failed": self.failed_count,
            "retries": self.retry_count,
        }

    async def aclose(self) -> None:
        await self._client.aclose()

    def _resolve_url(self, path: str) -> str | None:
        allowed = set(self.policy.allowed_hosts)
        if path.startswith(("http://", "https://")):
            parsed = urlparse(path)
            if parsed.scheme != "https" or parsed.hostname not in allowed:
                return None
            return path
        if self._base_url is None:
            return None
        parsed_base = urlparse(self._base_url)
        if parsed_base.scheme != "https" or parsed_base.hostname not in allowed:
            return None
        return f"{self._base_url}/{path.lstrip('/')}"

    def _backoff_delay(self, attempt: int) -> float:
        raw = self._base_backoff * (2 ** (attempt - 1))
        capped = min(raw, self._max_backoff)
        return capped * max(0.0, self._jitter())

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        auth: bool = True,
    ) -> HttpResponse:
        # Policy and host allow-list checks happen before token access or any network I/O.
        if self.policy.acquisition_method != AcquisitionMethod.DOCUMENTED_API or not self.policy.automation_allowed:
            raise RightsDeniedError(
                f"Source {self.policy.source_id!r} does not authorize automated network acquisition",
                code="AUTOMATION_NOT_PERMITTED",
            )
        enforce_acquisition(self.policy.source_id, network=True)
        url = self._resolve_url(path)
        if url is None:
            raise RightsDeniedError(
                f"Destination host for {path!r} is not in the approved host allow-list",
                code="HOST_NOT_ALLOWED",
            )
        token: str | None = None
        headers = {"Accept": "application/json", "User-Agent": "stock-research-data/1.0"}
        if auth:
            token = self._token_provider() if self._token_provider is not None else None
            if not token:
                raise ProviderError(
                    ErrorCategory.AUTH,
                    "MISSING_TOKEN",
                    "authorization token is not available; configure the owner-local token",
                    retryable=False,
                    http_status=None,
                )
            headers["Authorization"] = f"Bearer {token}"
        secrets = (token,) if token else ()

        attempts = 0
        last_error: ProviderError | None = None
        async with self._semaphore:
            while attempts < self._max_attempts:
                if self._should_cancel is not None and self._should_cancel():
                    raise CancelledIngestionError("provider request cancelled before attempt")
                if self._before_request is not None:
                    hook_res = self._before_request()
                    if inspect.isawaitable(hook_res):
                        await hook_res
                attempts += 1
                if attempts > 1:
                    self.retry_count += 1
                await self._limiter.acquire()
                self.request_count += 1
                try:
                    response = await self._client.request(method, url, params=params, headers=headers)
                except asyncio.CancelledError:
                    raise
                except httpx.TimeoutException:
                    self.timed_out_count += 1
                    last_error = ProviderError(
                        ErrorCategory.TIMEOUT,
                        "HTTP_TIMEOUT",
                        "provider request timed out",
                        retryable=True,
                        http_status=None,
                        secrets=secrets,
                    )
                    if attempts < self._max_attempts:
                        await self._sleep(self._backoff_delay(attempts))
                        continue
                    raise last_error
                except (httpx.TransportError, httpx.RequestError) as exc:
                    self.failed_count += 1
                    message = redact_secrets(f"provider transport error: {type(exc).__name__}", secrets)
                    last_error = ProviderError(
                        ErrorCategory.TRANSPORT,
                        "HTTP_TRANSPORT_ERROR",
                        message,
                        retryable=True,
                        http_status=None,
                        secrets=secrets,
                    )
                    if attempts < self._max_attempts:
                        await self._sleep(self._backoff_delay(attempts))
                        continue
                    raise last_error

                status = response.status_code
                if 200 <= status < 300:
                    self.succeeded_count += 1
                    content = response.content
                    if len(content) > self._max_response_bytes:
                        raise ProviderError(
                            ErrorCategory.MALFORMED,
                            "RESPONSE_TOO_LARGE",
                            "provider response exceeded the configured size cap",
                            retryable=False,
                            http_status=status,
                            secrets=secrets,
                        )
                    return HttpResponse(
                        status_code=status,
                        content=content,
                        headers={key.lower(): value for key, value in response.headers.items()},
                        attempts=attempts,
                    )

                retry_after = parse_retry_after(response.headers.get("Retry-After"))
                classification = classify_http_status(status, response.content, retry_after=retry_after)
                if classification.category == ErrorCategory.RATE_LIMIT:
                    self.throttled_count += 1
                else:
                    self.failed_count += 1
                error = classification.to_error(
                    http_status=status,
                    retry_after=retry_after,
                    secrets=secrets,
                )
                last_error = error
                if not error.retryable:
                    raise error
                if attempts >= self._max_attempts:
                    raise error
                if classification.category == ErrorCategory.RATE_LIMIT:
                    delay = retry_after if retry_after is not None else self._backoff_delay(attempts)
                    if delay > self._max_retry_after:
                        raise error
                    await self._sleep(max(0.0, delay))
                else:
                    await self._sleep(self._backoff_delay(attempts))
        if last_error is not None:
            raise last_error
        raise ProviderError(
            ErrorCategory.TRANSPORT,
            "HTTP_UNKNOWN",
            "provider request failed",
            retryable=True,
            secrets=secrets,
        )


__all__ = [
    "AsyncRateLimiter",
    "HttpResponse",
    "ProviderHTTPClient",
    "chunked",
]
