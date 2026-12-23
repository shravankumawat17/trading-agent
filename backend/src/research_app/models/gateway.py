"""Provider-neutral model gateway.

Defaults to deterministic FakeModelGateway. Paid hosted routes are permanently blocked
under the zero-cost invariant.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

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


def reject_paid_provider(provider_name: str) -> None:
    """Guardrail preventing silent fallback to billed hosted inference."""
    allowed_local = {"fake", "ollama-local", "llamacpp-local"}
    if provider_name not in allowed_local:
        raise ModelGatewayError(f"Provider '{provider_name}' is blocked under zero-paid-cost policy")
