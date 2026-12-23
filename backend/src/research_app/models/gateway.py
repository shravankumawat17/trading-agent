"""Provider-neutral model gateway.

Defaults to deterministic FakeModelGateway. Paid hosted routes are permanently blocked
under the zero-cost invariant.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol

import httpx

from research_app.contracts import ModelResult, ToolRequest


class ModelGatewayError(RuntimeError):
    """Raised when a model provider violates zero-cost, privacy, or schema policy."""


@dataclass(frozen=True)
class ModelUsage:
    calls: int
    tokens: int
    provider: str
    model: str


class ModelGateway(Protocol):
    def generate(
        self, prompt: str, *, allowed_tools: frozenset[str] = frozenset()
    ) -> tuple[ModelResult, ModelUsage]: ...


class FakeModelGateway:
    """Deterministic scripted gateway for offline engineering and CORE acceptance tests."""

    def __init__(
        self,
        *,
        summary: str = "Synthetic fixture summary; no investment prediction.",
        tool_requests: list[ToolRequest] | None = None,
        tokens_per_call: int = 128,
    ) -> None:
        self._summary = summary
        self._tool_requests = list(tool_requests or [])
        self._tokens_per_call = tokens_per_call

    def generate(self, prompt: str, *, allowed_tools: frozenset[str] = frozenset()) -> tuple[ModelResult, ModelUsage]:
        filtered_requests = [req for req in self._tool_requests if (not allowed_tools or req.tool in allowed_tools)]
        result = ModelResult(summary=self._summary, tool_requests=filtered_requests, synthetic=True)
        usage = ModelUsage(calls=1, tokens=self._tokens_per_call, provider="fake", model="fixture-v1")
        return result, usage


class NvidiaModelGateway:
    """Explicitly selected hosted gateway. Only send data permitted for remote processing."""

    def __init__(self, *, api_key: str, model: str, max_tokens: int = 128) -> None:
        if not api_key or not model or max_tokens < 1:
            raise ModelGatewayError("NVIDIA API key, model and positive token limit are required")
        self._api_key = api_key
        self._model = model
        self._max_tokens = max_tokens

    def generate(self, prompt: str, *, allowed_tools: frozenset[str] = frozenset()) -> tuple[ModelResult, ModelUsage]:
        # The gateway currently supports text only; it cannot authorize tool calls.
        try:
            response = httpx.post(
                "https://integrate.api.nvidia.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": self._max_tokens,
                    "stream": False,
                },
                timeout=60.0,
            )
            response.raise_for_status()
            payload = response.json()
            summary = payload["choices"][0]["message"]["content"]
            tokens = payload["usage"]["total_tokens"]
            if not isinstance(summary, str) or not summary.strip() or not isinstance(tokens, int) or tokens < 0:
                raise ValueError("Invalid NVIDIA response")
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ModelGatewayError("NVIDIA request failed or returned an invalid response") from exc
        return ModelResult(summary=summary, tool_requests=[], synthetic=False), ModelUsage(
            calls=1, tokens=tokens, provider="nvidia", model=self._model
        )


def gateway_from_environment() -> ModelGateway:
    """Use the offline gateway unless hosted inference is explicitly enabled."""
    provider = os.getenv("MODEL_PROVIDER", "fake")
    if provider == "fake":
        return FakeModelGateway()
    if provider == "nvidia":
        return NvidiaModelGateway(api_key=os.getenv("NVIDIA_API_KEY", ""), model=os.getenv("NVIDIA_MODEL", ""))
    raise ModelGatewayError("Unsupported model provider")


def reject_paid_provider(provider_name: str) -> None:
    """Guardrail preventing silent fallback to billed hosted inference."""
    allowed_local = {"fake", "ollama-local", "llamacpp-local"}
    if provider_name not in allowed_local:
        raise ModelGatewayError(f"Provider '{provider_name}' is blocked under zero-paid-cost policy")
