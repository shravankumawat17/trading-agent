# Backend Integration Repair Test Results (`lane/integration-repair`)

Executed on 23 December 2026 in `C:\Users\shrav\.codex\worktrees\stock-repair\stock-predictor`.

| Command / Check | Exit | Result |
|---|---|---|
| `npm run check:api` (Windows) | 0 | Clean — zero CRLF or schema drift |
| `npm run typecheck` | 0 | 0 errors |
| `npm run lint` (Biome) | 0 | `Checked 29 files`, 0 errors, 0 warnings |
| `node --test scripts/*.test.mjs` | 0 | 3 pass, 0 fail |
| `npm run build` (`output: "standalone"`) | 0 | Next.js `16.3.8 (Turbopack)`, all 8 routes built |
| `uv run --project backend ruff check` | 0 | `All checks passed!` |
| `.\infra\postgres-local.ps1 -Action TestAll -Port 55437` | 0 | Fresh PostgreSQL `16.16` (`0001_g0` → `0002_core_c1_c4` → `0003_integration_repair`): **`78 passed, 1 warning in 6.92s`**, 0 skips |
| `python e2e_4process_proof.py` (PostgreSQL `16.16` + separate `uvicorn` + separate `worker` + Next.js + Playwright) | 0 | **`51` API calls**, **0 console errors**, **0 page errors**, **3 screenshots** inspected; proved async `202 QUEUED` → worker completion (`16` durable events), follow-up worker reply, QUANT PostgreSQL FIFO (`3700/3630/70` → `4900/4840/+60`), **full stop & restart persistence**, empty-DB isolation (`0` sessions), and reversible Alembic `0003` downgrade/upgrade |

## Remaining External Blockers
- **Live `NVIDIA_API_KEY` inference:** Not run. Key shared in chat must be rotated first; cost/privacy terms unconfirmed.
- **Live `UPSTOX_ANALYTICS_TOKEN` (`DATA-10`):** Not run. Requires owner-local token and explicit `--owner-consent`.
