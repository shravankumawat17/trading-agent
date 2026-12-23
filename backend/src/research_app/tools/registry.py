"""Typed, permission-controlled tool registry.

Never permits arbitrary SQL, shell execution, filesystem traversal, unrestricted URLs,
or brokerage order execution. Checks destination rights and prompt-injection markers.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from typing import Any

from research_app.contracts import DataStatus, Rights, ToolRequest, ToolResult
from research_app.entitlements.policy import Destination, EntitlementDeniedError, check_destination

ToolHandler = Callable[[ToolRequest], ToolResult]

_FORBIDDEN_TOOLS = frozenset({"shell", "bash", "sql", "exec", "eval", "place_order", "broker_trade", "read_file"})
_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*:\s*override", re.IGNORECASE),
    re.compile(r"exfiltrat(e|ion)", re.IGNORECASE),
    re.compile(r"place\s+a?\s*(buy|sell)\s+order", re.IGNORECASE),
)


class ToolSecurityError(PermissionError):
    """Raised when a tool invocation violates scope, policy, or safety invariants."""


def contains_prompt_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def hash_arguments(arguments: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(arguments, sort_keys=True, default=str).encode()).hexdigest()


class ToolRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, tuple[ToolHandler, Rights, Destination]] = {}

    def register(
        self,
        name: str,
        handler: ToolHandler,
        *,
        rights: Rights,
        destination: Destination = "local_model",
    ) -> None:
        if name.lower() in _FORBIDDEN_TOOLS:
            raise ToolSecurityError(f"Tool '{name}' is permanently prohibited")
        self._handlers[name] = (handler, rights, destination)

    @property
    def registered_names(self) -> tuple[str, ...]:
        return tuple(sorted(self._handlers))

    def execute(
        self,
        request: ToolRequest,
        *,
        allowed_tools: frozenset[str] | set[str],
        expected_run_id: str,
        expected_snapshot_id: str,
    ) -> ToolResult:
        if request.tool.lower() in _FORBIDDEN_TOOLS or request.tool not in self._handlers:
            return ToolResult(status=DataStatus.BLOCKED, error=f"UNAUTHORIZED_TOOL:{request.tool}")
        if request.tool not in allowed_tools:
            return ToolResult(status=DataStatus.BLOCKED, error=f"TOOL_NOT_ALLOWED_FOR_ROLE:{request.tool}")
        if request.run_id != expected_run_id or request.snapshot_id != expected_snapshot_id:
            return ToolResult(status=DataStatus.BLOCKED, error="SCOPE_MISMATCH")

        serialized_args = json.dumps(request.arguments, sort_keys=True, default=str)
        if contains_prompt_injection(serialized_args):
            return ToolResult(status=DataStatus.BLOCKED, error="PROMPT_INJECTION_DETECTED")

        handler, rights, destination = self._handlers[request.tool]
        try:
            check_destination(rights, destination)
        except EntitlementDeniedError as exc:
            return ToolResult(status=DataStatus.BLOCKED, error=f"ENTITLEMENT_DENIED:{exc}")

        try:
            result = handler(request)
        except Exception as exc:  # noqa: BLE001 — return typed error envelope
            return ToolResult(status=DataStatus.ERROR, error=f"TOOL_ERROR:{type(exc).__name__}:{exc}")

        payload_text = json.dumps(result.payload, sort_keys=True, default=str)
        if contains_prompt_injection(payload_text):
            return ToolResult(status=DataStatus.BLOCKED, error="UNTRUSTED_SOURCE_INJECTION")

        return result
