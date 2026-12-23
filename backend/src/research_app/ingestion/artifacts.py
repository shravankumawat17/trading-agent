"""Content-addressed artifact storage implementing the G0 ``ArtifactStore`` protocol.

Artifacts are immutable and addressed by ``sha256:<hex digest>``. Rights metadata is
stored with each artifact; destination reads are denied unless the recorded rights allow
that destination. When identical content is stored again the rights are narrowed to the
intersection so metadata never becomes more permissive.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from research_app.contracts import Rights

from .normalization import sha256_hex

_DESTINATION_FIELDS = ("local_storage", "local_model", "hosted_model", "owner_display", "export")


def _artifact_id_for(content: bytes) -> str:
    return f"sha256:{sha256_hex(content)}"


def _rights_intersection(existing: Rights, incoming: Rights) -> Rights:
    updates = {field: bool(getattr(existing, field) and getattr(incoming, field)) for field in _DESTINATION_FIELDS}
    return existing.model_copy(update=updates)


def _digest_from_id(artifact_id: str) -> str:
    prefix, separator, digest = artifact_id.partition(":")
    if separator != ":" or prefix != "sha256" or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise KeyError(f"Unknown artifact id format: {artifact_id!r}")
    return digest


class LocalArtifactStore:
    """Local content-addressed artifact store (directories are workspace-local/ignored)."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self._objects = self.root / "objects"
        self._metadata = self.root / "metadata"
        self._objects.mkdir(parents=True, exist_ok=True)
        self._metadata.mkdir(parents=True, exist_ok=True)

    def _paths(self, digest: str) -> tuple[Path, Path]:
        return self._objects / digest[:2] / digest, self._metadata / f"{digest}.json"

    def put(self, content: bytes, rights: Rights) -> str:
        if not rights.local_storage:
            raise PermissionError(f"Storage is not entitled for source {rights.source_id}")
        if not isinstance(content, (bytes, bytearray)):
            raise TypeError("Artifact content must be bytes")
        payload = bytes(content)
        digest = sha256_hex(payload)
        object_path, metadata_path = self._paths(digest)
        object_path.parent.mkdir(parents=True, exist_ok=True)
        if not object_path.exists():
            fd, temp_name = tempfile.mkstemp(dir=object_path.parent, prefix=".tmp-")
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(payload)
                os.replace(temp_name, object_path)
            finally:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)
        if metadata_path.exists():
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            existing_rights = Rights.model_validate(metadata["rights"])
            metadata["rights"] = _rights_intersection(existing_rights, rights).model_dump(mode="json")
        else:
            metadata = {
                "artifact_id": f"sha256:{digest}",
                "digest": digest,
                "size": len(payload),
                "rights": rights.model_dump(mode="json"),
            }
        metadata_path.write_text(json.dumps(metadata, sort_keys=True), encoding="utf-8")
        return f"sha256:{digest}"

    def exists(self, artifact_id: str) -> bool:
        try:
            digest = _digest_from_id(artifact_id)
        except KeyError:
            return False
        object_path, metadata_path = self._paths(digest)
        return object_path.exists() and metadata_path.exists()

    def digest_of(self, artifact_id: str) -> str:
        return _digest_from_id(artifact_id)

    def rights_of(self, artifact_id: str) -> Rights:
        digest = _digest_from_id(artifact_id)
        _, metadata_path = self._paths(digest)
        if not metadata_path.exists():
            raise KeyError(f"Unknown artifact id: {artifact_id!r}")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        return Rights.model_validate(metadata["rights"])

    def get(self, artifact_id: str, destination: str) -> bytes:
        digest = _digest_from_id(artifact_id)
        object_path, metadata_path = self._paths(digest)
        if not object_path.exists() or not metadata_path.exists():
            raise KeyError(f"Unknown artifact id: {artifact_id!r}")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        rights = Rights.model_validate(metadata["rights"])
        if destination not in _DESTINATION_FIELDS or destination == "local_storage":
            raise PermissionError(f"Unknown destination: {destination!r}")
        if not getattr(rights, destination):
            raise PermissionError(f"Destination {destination!r} is not entitled for this artifact")
        content = object_path.read_bytes()
        if sha256_hex(content) != digest:
            raise ValueError(f"Artifact digest mismatch for {artifact_id!r}")
        return content


class MemoryArtifactStore:
    """In-memory ``ArtifactStore`` for fast synthetic tests (no persistence)."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[bytes, Rights]] = {}

    def put(self, content: bytes, rights: Rights) -> str:
        if not rights.local_storage:
            raise PermissionError(f"Storage is not entitled for source {rights.source_id}")
        if not isinstance(content, (bytes, bytearray)):
            raise TypeError("Artifact content must be bytes")
        artifact_id = _artifact_id_for(bytes(content))
        existing = self._items.get(artifact_id)
        if existing is not None:
            stored_content, stored_rights = existing
            self._items[artifact_id] = (stored_content, _rights_intersection(stored_rights, rights))
        else:
            self._items[artifact_id] = (bytes(content), rights)
        return artifact_id

    def exists(self, artifact_id: str) -> bool:
        return artifact_id in self._items

    def digest_of(self, artifact_id: str) -> str:
        if artifact_id not in self._items:
            raise KeyError(f"Unknown artifact id: {artifact_id!r}")
        return _digest_from_id(artifact_id)

    def rights_of(self, artifact_id: str) -> Rights:
        if artifact_id not in self._items:
            raise KeyError(f"Unknown artifact id: {artifact_id!r}")
        return self._items[artifact_id][1]

    def get(self, artifact_id: str, destination: str) -> bytes:
        if artifact_id not in self._items:
            raise KeyError(f"Unknown artifact id: {artifact_id!r}")
        content, rights = self._items[artifact_id]
        if destination not in _DESTINATION_FIELDS or destination == "local_storage":
            raise PermissionError(f"Unknown destination: {destination!r}")
        if not getattr(rights, destination):
            raise PermissionError(f"Destination {destination!r} is not entitled for this artifact")
        return content
