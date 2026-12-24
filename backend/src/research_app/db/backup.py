"""Logical PostgreSQL backup and isolated restore verification utility.

Uses SQLAlchemy schema metadata to export all tables in foreign-key-safe order
to a gzip-compressed JSON bundle with SHA-256 integrity verification, and
restores into an isolated database. Works with minimal PostgreSQL binaries
without requiring `pg_dump`/`pg_restore`.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text

from research_app.db.schema import metadata


def _encode_value(val: Any) -> Any:
    if isinstance(val, datetime):
        return {"__type__": "datetime", "value": val.isoformat()}
    if isinstance(val, Decimal):
        return {"__type__": "decimal", "value": str(val)}
    return val


def _decode_value(val: Any) -> Any:
    if isinstance(val, dict) and "__type__" in val:
        if val["__type__"] == "datetime":
            return datetime.fromisoformat(val["value"])
        if val["__type__"] == "decimal":
            return Decimal(val["value"])
    return val


def export_database(database_url: str, output_path: Path) -> dict[str, Any]:
    """Export all schema tables in topological order to a gzip JSON archive."""
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        tables_payload: dict[str, list[dict[str, Any]]] = {}
        row_counts: dict[str, int] = {}
        with engine.connect() as conn:
            for table in metadata.sorted_tables:
                rows = conn.execute(table.select()).mappings().all()
                encoded_rows = [{k: _encode_value(v) for k, v in dict(r).items()} for r in rows]
                tables_payload[table.name] = encoded_rows
                row_counts[table.name] = len(encoded_rows)
    finally:
        engine.dispose()

    raw_bytes = json.dumps({"schema_tables": tables_payload}, sort_keys=True).encode("utf-8")
    digest = hashlib.sha256(raw_bytes).hexdigest()
    envelope = json.dumps({"sha256": digest, "row_counts": row_counts, "tables": tables_payload}).encode("utf-8")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output_path, "wb") as gz:
        gz.write(envelope)
    return {"path": str(output_path), "sha256": digest, "row_counts": row_counts}


def restore_database(database_url: str, input_path: Path, *, truncate_existing: bool = True) -> dict[str, int]:
    """Verify integrity and restore a gzip JSON backup into `database_url`."""
    with gzip.open(input_path, "rb") as gz:
        bundle = json.loads(gz.read().decode("utf-8"))

    tables_payload: dict[str, list[dict[str, Any]]] = bundle["tables"]
    expected_digest = bundle["sha256"]
    actual_digest = hashlib.sha256(
        json.dumps({"schema_tables": tables_payload}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    if actual_digest != expected_digest:
        raise ValueError(f"Backup checksum mismatch: expected {expected_digest}, got {actual_digest}")

    engine = create_engine(database_url, pool_pre_ping=True)
    restored_counts: dict[str, int] = {}
    try:
        with engine.begin() as conn:
            if truncate_existing:
                for table in reversed(metadata.sorted_tables):
                    conn.execute(table.delete())
            for table in metadata.sorted_tables:
                rows = tables_payload.get(table.name, [])
                if rows:
                    decoded = [{k: _decode_value(v) for k, v in r.items()} for r in rows]
                    conn.execute(table.insert(), decoded)
                restored_counts[table.name] = len(rows)
    finally:
        engine.dispose()
    return restored_counts


def verify_roundtrip(source_url: str, target_url: str, backup_path: Path) -> dict[str, Any]:
    """Export `source_url`, restore into isolated `target_url`, and verify row counts match."""
    exported = export_database(source_url, backup_path)
    restored = restore_database(target_url, backup_path, truncate_existing=True)
    if exported["row_counts"] != restored:
        raise AssertionError(f"Row count mismatch after restore: {exported['row_counts']} != {restored}")
    engine = create_engine(target_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            for table in metadata.sorted_tables:
                actual = int(conn.execute(text(f'SELECT COUNT(*) FROM "{table.name}"')).scalar_one())
                if actual != restored[table.name]:
                    raise AssertionError(f"Target count mismatch on {table.name}: {actual} != {restored[table.name]}")
    finally:
        engine.dispose()
    return {"sha256": exported["sha256"], "row_counts": restored, "verified": True}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RupeeLens logical PostgreSQL backup/restore")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_exp = sub.add_parser("export")
    p_exp.add_argument("--database-url", required=True)
    p_exp.add_argument("--output", required=True)
    p_res = sub.add_parser("restore")
    p_res.add_argument("--database-url", required=True)
    p_res.add_argument("--input", required=True)
    args = parser.parse_args(argv)
    if args.cmd == "export":
        info = export_database(args.database_url, Path(args.output))
        print(json.dumps(info))
    else:
        counts = restore_database(args.database_url, Path(args.input))
        print(json.dumps({"restored": counts}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
