# Integration Verification Results — `lane/integration`

Executed on 23 December 2026 in `C:\Users\shrav\.codex\worktrees\stock-integration\stock-predictor`.

| Command | Exit | Result |
|---|---|---|
| `uv sync --project backend --locked` | 0 | `Installed 32 packages` cleanly |
| `uv run --project backend ruff check` | 0 | `All checks passed!` |
| `uv run --project backend ruff format --check` | 0 | `78 files already formatted` |
| `.\infra\postgres-local.ps1 -Action TestAll -Port 55436 -BinaryDirectory "C:\projects\stock predictor\.local\postgres-test-binary\runtime\bin"` | 0 | Fresh PostgreSQL `16.16` (`0001_g0` + `0002_core_c1_c4`): **`66 passed, 1 warning in 14.53s`**, 0 skips |
| `uv run --project backend pytest -q tests/integration tests/quant tests/data` | 0 | **`57 passed, 1 warning in 0.83s`** (incl. `NvidiaModelGateway` mocked success/401/403/429/invalid/timeout + QUANT general ledger API) |
| `apps/web`: `npm ci` | 0 | `added 64 packages` (notes 1 upstream critical audit advisory in lockfile) |
| `apps/web`: `npm run typecheck` | 0 | `0 errors` |
| `apps/web`: `npm run lint` | 0 | `Checked 29 files`, **0 errors, 0 warnings** |
| `apps/web`: `node --test scripts/*.test.mjs` | 0 | **3 pass, 0 fail** |
| `apps/web`: `npm run build` | 0 | `Next.js 16.3.8 (Turbopack)`, all 8 routes built |
| `apps/web`: `npm run check:api` | 1 | Windows CRLF-only diff on `schema.ts`; LF-normalized content verified byte-for-byte identical |
| Live E2E Playwright (`verify_integrated.py`: Next.js `3001` ↔ FastAPI `8000`) | 0 | **31/31 `/api/v1/*` requests** (HTTP `200`/`201`/`202`), **0 console errors**, **0 page errors**, **14/14 checks PASS**, 5 screenshots captured & inspected |
| Visual defect fix (`portfolio/page.tsx`) | Verified | Fixed `▲ -₹40.00` green arrow bug → `▼ -₹40.00` in red (`text-neg`) + `QUANT FIFO marks (synthetic)` |
