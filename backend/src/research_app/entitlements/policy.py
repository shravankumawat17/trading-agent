"""Data-rights and egress authorization policy.

Every source acquisition, artifact read, model egress, and display passes through this gate.
"""

from __future__ import annotations

from typing import Literal

from research_app.contracts import EvidenceRef, Rights

Destination = Literal["local_storage", "local_model", "hosted_model", "owner_display", "export"]


class EntitlementDeniedError(PermissionError):
    """Raised when an operation violates data-rights or egress policy."""


def check_destination(rights: Rights, destination: Destination) -> None:
    allowed = {
        "local_storage": rights.local_storage,
        "local_model": rights.local_model,
        "hosted_model": rights.hosted_model,
        "owner_display": rights.owner_display,
        "export": rights.export,
    }
    if not allowed.get(destination, False):
        raise EntitlementDeniedError(f"Source '{rights.source_id}' is not entitled for destination '{destination}'")


def filter_evidence_for_destination(evidence: list[EvidenceRef], destination: Destination) -> list[EvidenceRef]:
    permitted: list[EvidenceRef] = []
    for ref in evidence:
        try:
            check_destination(ref.rights, destination)
            permitted.append(ref)
        except EntitlementDeniedError:
            continue
    return permitted
