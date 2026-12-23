# G0 Foundation Implementation Plan

> Execute the approved G0 foundation lane. Use test-driven-development and verification-before-completion.
> Completed on 23 December 2026 (owner-approved takeover by Gemini Helium from Codex).

Goal: freeze the shared Python/TypeScript contract, deterministic provider/quant/model fixture and local persistence scaffold, without implementing other lanes.

- [x] Verify repository/toolchain and add reproducible dependency locks (`backend/uv.lock`, `apps/web/package-lock.json`).
- [x] Write contract and API acceptance tests (`backend/tests/test_foundation.py`, `backend/tests/test_contract_snapshots.py`).
- [x] Implement contracts, data/quant/model protocols and synthetic fixture data (`contracts.py`, `protocols.py`, `fixtures.py`, `api.py`).
- [x] Validate PostgreSQL migration and persistence with a fresh isolated DB (`infra/postgres-local.ps1 -Action TestAll -Port 55432`, PostgreSQL 16.16, 11 passed, 0 skipped).
- [x] Generate OpenAPI and TS client, build frontend, verify fixture integration and deterministic SHA-256 hashes.
- [x] Document ownership, commands and results (`docs/contract-baseline.md`, `handoffs/core/STATUS.md`, `handoffs/core/TEST-RESULTS.md`); commit one foundation baseline (`g0-contract-v1`) and create four worktrees (`lane/core`, `lane/data`, `lane/quant`, `lane/web`).

Known G0 limits (deliberately deferred to G1 lanes):
- FastAPI fixture server is in-memory only; durable worker/scheduler/engine belongs to CORE C1–C4.
- Portfolio summary only computes the documented INR 5,000 / `EQ-A` golden case; general accounting belongs to QUANT.
- Run commands `pause`/`resume`/`cancel` return HTTP 409 in G0 fixture mode.
- Next.js root screen is a placeholder; full UI belongs to WEB (`lane/web`).
