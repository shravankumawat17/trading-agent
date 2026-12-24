# RupeeLens — Private Indian Investment Research Agent

A private, local-first, evidence-first web application for an individual Indian investor to evaluate **Indian cash equities, ETFs, open-ended mutual funds, and commodity ETFs/FoFs** within an exact INR budget and horizon.

> **Status:** All four engineering lanes (`DATA`, `QUANT`, `CORE`, `WEB`) are integrated on `main` and verified offline/synthetic end-to-end (`73 PASS, 0 FAIL, 2 externally pending live credentials`). No live market data, paid inference, or brokerage order execution is enabled by default.

---

## Screenshots

### Home & Structured Research Intake (with live 3D Spline robot + offline SVG fallback)
![RupeeLens Home with 3D Robot](handoffs/web/screenshots/audit-01-home-robot-6s.png)

### Integrated Research Run Report (`Fixture API · Synthetic`)
![Integrated Research Run Report](handoffs/integration/screenshots/01-integrated-run-report-1440.png)

### Asset Explorer — OHLC Candlesticks, Volume & Watchlist
![Asset Explorer EQ-A Light Mode](handoffs/integration/screenshots/02-integrated-asset-eq-a-1440.png)

### Asset Explorer — Dark Mode & Mutual Fund NAV Line Chart
| Dark Mode (`EQ-A`) | Mutual Fund NAV (`MF-A`, never fabricated candles) |
|---|---|
| ![Asset Explorer Dark Mode](handoffs/web/screenshots/audit-03-asset-dark.png) | ![Mutual Fund NAV Chart](handoffs/web/screenshots/05-asset-mf-a-1440.png) |

### Portfolio Ledger — Golden Fixture vs Live QUANT FIFO Valuation
| Golden Fixture (`INR 3,700 / 3,630 / +70`) | Live QUANT FIFO (`INR 4,800 / 4,840 / -40`) |
|---|---|
| ![Portfolio Golden Valuation](handoffs/integration/screenshots/03-integrated-portfolio-golden-1440.png) | ![Portfolio QUANT FIFO Valuation](handoffs/integration/screenshots/04-integrated-portfolio-quant-1440.png) |

### Session Chat, Settings & Mobile Responsiveness
| Research Session Chat | Mobile Layout (`390×844`) |
|---|---|
| ![Research Session Chat](handoffs/web/screenshots/07-session-chat-1440.png) | ![Mobile Portfolio](handoffs/integration/screenshots/05-integrated-portfolio-mobile-390.png) |

Browse the full screenshot index in [handoffs/web/screenshots/INDEX.md](handoffs/web/screenshots/INDEX.md).

---

## Architecture & Lanes

| Lane | Scope | Key Modules |
|---|---|---|
| **CORE** | Durable PostgreSQL FSM/queue, leasing/fencing, tool security, verifier, immutable reports, ledger persistence | `backend/src/research_app/{engine,evidence,reports,tools,models,entitlements,db}/`, `backend/migrations/versions/0002_core_c1_c4.py` |
| **DATA** | Instrument master, aliases, calendar, Upstox read-only adapter (offline-verified), manual AMFI/filings/macro imports, rights gating | `backend/src/research_app/{ingestion,instruments}/` |
| **QUANT** | Pure `Decimal` money math, corporate actions, indicators, asset metrics, hard filter/ranking, whole-unit allocation, FIFO portfolio ledger | `backend/src/research_app/{quant,assets,screening,evaluations}/`, `backend/src/research_app/portfolio/calculations/ledger.py` |
| **WEB** | Light-first React `19.3.1` / Next.js `16.3.8` workstation with standalone Demo mode & live `/api/v1/*` transport, interactive charts, 3D hero robot | `apps/web/src/` |

Frozen contract baseline: **`g0-contract-v1`** (`9e43a20`, OpenAPI `1.0.0`, Alembic `0001_g0` → `0002_core_c1_c4`).

---

## Quick Start

### 1. Install pinned dependencies

```powershell
uv sync --project backend --locked
Set-Location apps/web
npm ci
Set-Location ../..
```

### 2. Verified <3-Minute Fixture Demo (PostgreSQL + FastAPI + Worker + Next.js)

> **Data Mode:** `SYNTHETIC / FIXTURE MODE` (`DATA_PROVIDER=synthetic`, `MODEL_PROVIDER=fake`). No live market calls, paid inference, or brokerage orders occur.

1. Start local PostgreSQL and migrate an isolated database:
```powershell
.\infra\postgres-local.ps1 -Action Start -Port 55432
$env:PGPASSWORD = (Get-Content -LiteralPath ".local/postgres-test-binary/password.txt" -Raw).Trim()
$env:DATABASE_URL = "postgresql+psycopg://research_test@127.0.0.1:55432/postgres"
uv run --project backend alembic -c backend/alembic.ini upgrade head
```

2. Terminal A — Start the FastAPI server (`http://127.0.0.1:8000`):
```powershell
$env:SEED_GOLDEN_FIXTURE="1"; $env:DATA_PROVIDER="synthetic"; $env:MODEL_PROVIDER="fake"; $env:UPSTOX_ENV_FILE=".nonexistent.env"
$env:PYTHONPATH="backend/src"
uv run --project backend uvicorn research_app.api:app --host 127.0.0.1 --port 8000
```

3. Terminal B — Start the durable worker (`research_app.runtime.worker`):
```powershell
$env:DATA_PROVIDER="synthetic"; $env:MODEL_PROVIDER="fake"; $env:UPSTOX_ENV_FILE=".nonexistent.env"; $env:PYTHONPATH="backend/src"
uv run --project backend python -m research_app.runtime.worker --poll-interval 0.2
```

4. Terminal C — Start the frontend (`http://127.0.0.1:3001`):
```powershell
$env:BACKEND_URL="http://127.0.0.1:8000"
Set-Location apps/web
npm run build
npx next start --hostname 127.0.0.1 --port 3001
```

5. Walkthrough (<3 minutes):
   - Open `http://127.0.0.1:3001/research` → select **Structured Allocation Scan** → enter **₹5,000**, **1 month**, **Equities** → submit.
   - Follow progress to **Complete (`PUBLISH`)** → inspect the 4-question summary, rank #1 vs #2, click an `ev:...` chip in the **Evidence Inspector**, and open **EQ-A** in the Asset Explorer.
   - Open **Portfolio** (`http://127.0.0.1:3001/portfolio`) to inspect the tracked mark (`₹925.00`) and FIFO P&L (`₹3,700.00` market value / `₹3,630.00` cost basis / `+₹70.00` unrealized).

---

## Verification Results (23 December 2026)

| Suite | Result |
|---|---|
| Backend PostgreSQL `16.16` (fresh DB, migrations `0001_g0` + `0002_core_c1_c4`) | **`66 passed, 1 warning`** (0 skips) |
| Backend offline + integration (`tests/integration`, `tests/quant`, `tests/data`) | **`57 passed, 1 warning`** (incl. mocked `NvidiaModelGateway` error/secret hygiene) |
| Backend static checks (`ruff check` & `ruff format --check`) | **Clean** (78 files formatted) |
| Frontend (`typecheck`, `biome lint`, `node --test scripts/*.test.mjs`, `next build`) | **Exit 0**, 0 errors, 0 warnings, **3/3** unit tests |
| Frontend 3-round QA rotation (`handoffs/web/QA-3-ROUNDS.json`) | **15/15 PASS**, 24 viewport × route overflow checks |
| Live Browser ↔ Backend E2E (`handoffs/integration/integrated-qa.json`) | **31/31 `/api/v1/*` HTTP 200/201/202**, 0 console/page errors |
| Full 5 × 15 Integration Matrix ([TEST-MATRIX.md](handoffs/integration/TEST-MATRIX.md)) | **73 PASS, 0 FAIL, 2 externally pending** |

### Run checks yourself

```powershell
# Backend
uv run --project backend ruff check backend/src backend/tests backend/migrations
uv run --project backend ruff format --check backend/src backend/tests backend/migrations
uv run --project backend pytest -q backend/tests/integration backend/tests/quant backend/tests/data
.\infra\postgres-local.ps1 -Action TestAll -Port 55436

# Frontend
Set-Location apps/web
npm run typecheck
npm run lint
node --test scripts/*.test.mjs
npm run build
```

---

## Safety, Privacy & External Pending Items

- **No brokerage orders, derivatives, or paid fallbacks.** Model gateway defaults to deterministic `FakeModelGateway` and blocks unauthorized/paid providers.
- **Keep secrets out of Git:** Local `.env` and `.local/` are Git-ignored. Never commit API keys, tokens, or real portfolio holdings.
- **Externally pending live qualification:**
  - Live `NVIDIA_API_KEY` inference call (rotate key before enabling `MODEL_PROVIDER=nvidia` after verifying cost/privacy terms).
  - Live Upstox read-only smoke (`DATA-10`), requiring owner-local `UPSTOX_ANALYTICS_TOKEN` and `--owner-consent`.
  - Next G3 backend hardening step: wiring HTTP routes directly to PostgreSQL-backed `FoundationRepository` / `DurableQueue` (already verified at the DB layer in `CORE-01..09`).

## Documentation & Handoffs

- [Project Context](docs/specifications/agent-handoff/PROJECT_CONTEXT.md) · [Contract Baseline](docs/contract-baseline.md) · [Integration Guide](docs/specifications/agent-handoff/INTEGRATION.md)
- [Integration Status](handoffs/integration/STATUS.md) · [5 × 15 Test Matrix](handoffs/integration/TEST-MATRIX.md) · [Test Results](handoffs/integration/TEST-RESULTS.md)
- [Self-Hosted Deployment Guide](infra/DEPLOY.md) · Docker Compose (`docker-compose.yml`) · CI (`.github/workflows/ci.yml`)
- Lane Handoffs: [CORE](handoffs/core/STATUS.md) · [DATA](handoffs/data/STATUS.md) · [QUANT](handoffs/quant/STATUS.md) · [WEB](handoffs/web/STATUS.md)
