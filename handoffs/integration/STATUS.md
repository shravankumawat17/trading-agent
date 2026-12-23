# Integration Handoff — `lane/integration`

- **Branch / Worktree:** `lane/integration` (`C:/Users/shrav/.codex/worktrees/stock-integration/stock-predictor`)
- **Base:** `main` (`206fe62`, frozen contract baseline `g0-contract-v1` / `9e43a20`)
- **Merged Lane Heads (zero conflicts):**
  - `lane/data` (`ffa9fd4`) → merge `3c4a6e4`
  - `lane/quant` (`893d3cf`) → merge `aac9587`
  - `lane/core` (`1d66ffb`) → merge `f8d9a10`
  - `lane/web` (`2b5721e`) → merge `575ab9b`
- **Push status:** Local integration commits ONLY — not pushed per assignment rules. All 4 lane branches and `main` remain untouched.

## Integration Wiring Completed

1. **`backend/src/research_app/api.py`:**
   - Wired optional `SEED_GOLDEN_FIXTURE=1` (`create_app(seed_golden=True)`) to seed the canonical golden session (`00000000-...-0001`), run (`00000000-...-0002`), and portfolio (`00000000-...-0003` with `EQ-A × 4 @ 905 + 10`) on startup. Existing G0 tests keep default `seed_golden=False`.
   - Wired **QUANT's real `value_portfolio_ledger()`** into `GET /api/v1/portfolios/{id}/summary` for non-golden portfolios (explicitly returning `synthetic=True`, zero browser P&L math).
2. **`backend/tests/integration/test_nvidia_gateway_and_e2e.py`:**
   - Deterministic mocked HTTP verification of `NvidiaModelGateway` (success, 401/403/429, empty/invalid JSON, negative tokens, timeout) proving `FAKE_SECRET` never leaks into errors and zero tool calls are authorized.
   - Verified `gateway_from_environment()` defaults to `FakeModelGateway` and blocks unknown/paid providers.
   - Verified live `SEED_GOLDEN_FIXTURE=1` API + QUANT general portfolio valuation (`EQ-A × 4 + EQ-D × 1` → cost `4840.00`, value `4800.00`, unrealized `-40.00`).
3. **`apps/web/src/app/(workspace)/portfolio/page.tsx` (defect caught in screenshot review):**
   - Fixed hardcoded green `▲` arrow on negative unrealized P&L so `< 0` renders `▼` in red (`text-neg`) and non-golden portfolios show `QUANT FIFO marks (synthetic)`.

## Live Local Run Commands

```powershell
# Terminal 1 — Integrated FastAPI backend (synthetic fixture + QUANT ledger)
$env:SEED_GOLDEN_FIXTURE="1"
$env:MODEL_PROVIDER="fake"
cd "C:\Users\shrav\.codex\worktrees\stock-integration\stock-predictor"
uv run --project backend uvicorn research_app.api:app --host 127.0.0.1 --port 8000

# Terminal 2 — Integrated Next.js frontend
cd "C:\Users\shrav\.codex\worktrees\stock-integration\stock-predictor\apps\web"
npx next start --hostname 127.0.0.1 --port 3001
```

Open `http://127.0.0.1:3001`. In **Settings → Data & Demo Mode**, click **Auto-detect API** to connect to `http://127.0.0.1:8000` (topbar badge switches to `Fixture API · Synthetic`).

## Remaining External Blockers (Not Claimed Live)

- **Live NVIDIA API call:** Ignored local `.env` in main checkout contains `NVIDIA_API_KEY` (never read, printed, or copied). Live call not performed pending owner key rotation and zero-cost/privacy confirmation.
- **Live Upstox / AMFI market data (`DATA-10`):** Requires owner `UPSTOX_ANALYTICS_TOKEN` and explicit `--owner-consent`.
- **PostgreSQL-backed HTTP route layer:** The integrated HTTP API runs in-memory with `SEED_GOLDEN_FIXTURE=1` and calls QUANT's live ledger kernel; `DurableQueue` + `schema_v2` migrations (`0002_core_c1_c4`) are verified separately on real PostgreSQL `16.16` via `postgres-local.ps1`. Wiring HTTP routes directly to `FoundationRepository`/`DurableQueue` is the next G3 backend hardening step.
