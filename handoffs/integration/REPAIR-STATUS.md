# Backend Integration Repair Status (`lane/integration-repair`)

- **Branch / Worktree:** `lane/integration-repair` (`C:/Users/shrav/.codex/worktrees/stock-repair/stock-predictor`)
- **Base Commit:** `main` (`e4bc18f`, includes prior integration `3ad2f06` & deploy configs)
- **Push status:** Local repair commit only — **NOT pushed**, per prompt rules. `main` and all prior worktrees remain untouched.

## Baseline Issues Reproduced & Repaired

| # | Prior Review Finding | Status | Repair Implemented |
|---|---|---|---|
| 1 | Frontend reached in-memory fixture API only | **Repaired** | Frontend detects `/health` (`persistence === "postgresql"`) and displays **`Integrated · PostgreSQL + Worker (Synthetic)`** |
| 2 | `api.py` stored sessions/runs/reports/events/portfolios in Python dicts (lost on restart) | **Repaired** | Reproduced (`{'items': []}` on fresh `create_app()`). Added `IntegratedService` + migration `0003_integration_repair.py` (`http_idempotency`, `stage_artifacts`). All routes read/write PostgreSQL when `DATABASE_URL` is configured. Proven across full API+Worker+Frontend stop/restart AND isolated empty DB check. |
| 3 | `POST /runs` executed synchronously via `FixtureData`/`FixtureQuant`/`FixtureModel` | **Repaired** | `POST /api/v1/sessions/{id}/runs` now persists `QUEUED`, enqueues 3-stage DAG (`snapshot` → `screen` → `allocate`), returns HTTP **`202`**. Separate `python -m research_app.runtime.worker` daemon claims with `FOR UPDATE SKIP LOCKED` + fencing tokens, runs QUANT `hard_filter` / `rank_candidates` / `allocate_capital`, CORE `deterministic_fan_in` / `verify_report_draft` / `publish_report`, and `gateway_from_environment()`. |
| 4 | Pause/resume/cancel returned `409`; messages echoed input | **Repaired** | `/pause`, `/resume`, `/cancel` call `DurableQueue` with optimistic `expected_version` (409 on stale version). `/messages` persists user message to `messages` table and queues `followup:*` artifact processed by worker via `ModelGateway` (persisting grounded reply or explicit `blocked` notice on gateway error). |
| 5 | `check:api` CRLF mismatch & unsupported matrix PASS claims | **Repaired** | Regenerated `contracts/openapi.json` + `apps/web/src/api/generated/schema.ts` with LF line endings (`npm run check:api` exits **`0`** on Windows). Corrected prior overclaims honestly in `REPAIR-TEST-MATRIX.md`. |
| 6 | NVIDIA key in ignored `.env` (not live-verified; shared in chat) | **Blocked (external)** | Key never read/printed/copied. `NvidiaModelGateway` verified with mocked HTTP (`200`, `401`, `403`, `429`, malformed JSON, timeout, secret non-leakage). Owner must rotate key and confirm free/privacy terms before enabling `MODEL_PROVIDER=nvidia`. |

## Additional Real Bugs Caught & Fixed During Live E2E

1. `RunReportView.tsx` fetched `/reports/${run.version}` (using optimistic-lock revision `2`/`3` instead of report version `1`), causing HTTP `404` while polling. Fixed to fetch `/reports/1` only once `COMPLETE`/`PARTIAL` (**0 404s, 0 console errors**).
2. `FIXTURE_INSTRUMENTS` tuple unpacking in `service.py` / `api.py` read `asset_type` into `status`. Fixed to `(ident, price, active, asset_type)` with `EQ-E` explicitly `DataStatus.STALE`.
3. `RunReportView.tsx` counted only `c.status === "eligible"`, showing `Eligible (0)` after QUANT's `rank_candidates()` set `status: "shortlisted"`. Fixed to filter/count `c.eligible`.

## Clean Local Startup (PostgreSQL + Worker + API + Frontend)

```powershell
# 1. Start isolated PostgreSQL (or use your own PostgreSQL 16 instance)
.\infra\postgres-local.ps1 -Action Start -Port 55437 -BinaryDirectory "C:\projects\stock predictor\.local\postgres-test-binary\runtime\bin"
$env:PGPASSWORD = (Get-Content -LiteralPath ".local\postgres-test-binary\password.txt" -Raw).Trim()
$env:DATABASE_URL = "postgresql+psycopg://research_test@127.0.0.1:55437/rupeelens_repair_live"
$env:SEED_GOLDEN_FIXTURE = "1"
$env:MODEL_PROVIDER = "fake"

# 2. Apply migrations
uv run --directory backend alembic upgrade head

# 3. Terminal 1 — FastAPI API
uv run --project backend uvicorn research_app.api:app --host 127.0.0.1 --port 8000

# 4. Terminal 2 — Separate Durable Worker
uv run --project backend python -m research_app.runtime.worker --poll-interval 0.25

# 5. Terminal 3 — Production Next.js Frontend
Set-Location apps/web
npm run build
npx next start --hostname 127.0.0.1 --port 3001
```

Open `http://127.0.0.1:3001`, go to **Settings → Data & Demo Mode → Auto-detect API**. Topbar badge turns green: **`Integrated · PostgreSQL + Worker (Synthetic)`**.
