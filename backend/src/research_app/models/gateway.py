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

    def __init__(self, *, api_key: str, model: str, max_tokens: int = 4096) -> None:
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
                    **(
                        {"reasoning_effort": "low", "chat_template_kwargs": {"force_nonempty_content": True}}
                        if self._model.startswith("nvidia/nemotron-")
                        else {}
                    ),
                },
                timeout=120.0,
            )
            response.raise_for_status()
            payload = response.json()
            msg = payload["choices"][0]["message"]
            summary = msg.get("content")
            if not isinstance(summary, str) or not summary.strip():
                # Only fall back to reasoning_content if a reasoning model emitted content=None with valid reasoning
                reasoning = msg.get("reasoning_content")
                if isinstance(reasoning, str) and reasoning.strip() and msg.get("content") is None:
                    summary = reasoning.strip()
            tokens = payload["usage"]["total_tokens"]
            if not isinstance(summary, str) or not summary.strip() or not isinstance(tokens, int) or tokens < 0:
                raise ValueError("Invalid NVIDIA response")
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ModelGatewayError("NVIDIA request failed or returned an invalid response") from exc
        return ModelResult(summary=summary, tool_requests=[], synthetic=False), ModelUsage(
            calls=1, tokens=tokens, provider="nvidia", model=self._model
        )


class LocalModelGateway:
    """Loopback Ollama inference for data restricted to local processing."""

    def generate(self, prompt: str, *, allowed_tools: frozenset[str] = frozenset()) -> tuple[ModelResult, ModelUsage]:
        model = os.getenv("LOCAL_RESEARCH_MODEL", "qwen3.5:2b")
        if model.endswith(":cloud"):
            raise ModelGatewayError("Local research requires local model weights")
        try:
            response = httpx.post(
                "http://127.0.0.1:11434/api/chat",
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "stream": False,
                    "think": False,
                    "options": {"num_predict": 512},
                },
                timeout=180.0,
            )
            response.raise_for_status()
            payload = response.json()
            summary = payload["message"]["content"]
            if not isinstance(summary, str) or not summary.strip():
                raise ValueError("Empty model response")
            tokens = int(payload.get("prompt_eval_count", 0)) + int(payload.get("eval_count", 0))
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            raise ModelGatewayError("Local research model unavailable or invalid response") from exc
        return ModelResult(summary=summary, tool_requests=[], synthetic=False), ModelUsage(
            1, tokens, "ollama-local", model
        )


def evidence_gateway(gateway: ModelGateway, evidence) -> ModelGateway:
    """Route restricted evidence to local inference; do not transmit it to NVIDIA."""
    if isinstance(gateway, NvidiaModelGateway) and any(not e.rights.hosted_model for e in evidence):
        if any(not e.rights.local_model for e in evidence):
            raise ModelGatewayError("Evidence does not permit local or hosted model processing")
        return LocalModelGateway()
    return gateway


def gateway_from_environment() -> ModelGateway:
    """Use the offline gateway unless hosted inference is explicitly enabled."""
    provider = os.getenv("MODEL_PROVIDER", "fake")
    if provider == "fake":
        return FakeModelGateway()
    if provider == "nvidia":
        return NvidiaModelGateway(
            api_key=os.getenv("NVIDIA_API_KEY", ""),
            model=os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"),
        )
    if provider == "ollama-local":
        return LocalModelGateway()
    raise ModelGatewayError("Unsupported model provider")


def reject_paid_provider(provider_name: str) -> None:
    """Guardrail preventing silent fallback to billed hosted inference."""
    allowed_local = {"fake", "ollama-local", "llamacpp-local"}
    if provider_name not in allowed_local:
        raise ModelGatewayError(f"Provider '{provider_name}' is blocked under zero-paid-cost policy")
