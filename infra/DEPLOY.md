# Private Self-Hosted Deployment Guide

RupeeLens is designed for **private, single-owner deployment** (loopback or private LAN/VPN only). It includes no multi-user auth, billing, or brokerage order execution.

## Option A — Docker Compose (recommended self-hosted)

Runs all five components cleanly: **PostgreSQL 16**, one-shot **Alembic `migrate`**, **FastAPI `backend`**, separate durable **`worker`**, and standalone **Next.js `frontend`**.

1. Copy `.env.example` to `.env` (never commit `.env`) and fill privately:
   - `POSTGRES_PASSWORD` (strong local password)
   - `DATA_PROVIDER=upstox`, `UPSTOX_OWNER_CONSENT=1`, `SEED_GOLDEN_FIXTURE=0`
   - `UPSTOX_ANALYTICS_TOKEN` (or `UPSTOX_API_KEY` + `UPSTOX_API_SECRET`)
   - `MODEL_PROVIDER=nvidia`, `NVIDIA_API_KEY`, `NVIDIA_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b`
     *(Note: Under current `UPSTOX_POLICY`, `hosted_model=false`, so source-restricted live Upstox report context is blocked from leaving the server to hosted models. Use `MODEL_PROVIDER=fake` for offline/data-only checks or confirm Upstox terms before enabling hosted-model analysis on live Upstox data.)*
   ```powershell
   Copy-Item .env.example .env
   ```
2. Build and start the full stack:
   ```powershell
   docker compose up --build -d
   ```
   `migrate` runs `alembic upgrade head` automatically before `backend` and `worker` start. Both `backend` and `worker` share the `upstox_state` volume for OAuth token persistence.
3. Open `http://127.0.0.1:3001`:
   - Go to **Settings → Data & Demo Mode → Auto-detect API**.
   - Confirm **Settings → Upstox (Read-Only)** reports `Connected (Read-Only)` (or complete OAuth login).
   - Browse all 22,925 NSE/BSE cash-market instruments from **Overview → Research Universe** (paginated + searchable) or **Asset Explorer**.
   - Health check: `http://127.0.0.1:8000/health`

To view worker logs or stop safely:
```powershell
docker compose logs -f worker backend
docker compose down
```

> All exposed ports bind to `127.0.0.1` by default so the app is not reachable from the public internet.

## Option C — Vercel (frontend only)

1. Import this GitHub repository into Vercel and set **Root Directory** to `apps/web`.
2. Vercel auto-detects Next.js via `apps/web/vercel.json` (`output: "standalone"` is automatically skipped when `VERCEL` is set).
3. Leave `BACKEND_URL` unset for **Standalone Demo mode** (deterministic synthetic fixtures, zero backend required), or set `BACKEND_URL` to your private/HTTPS FastAPI backend URL to proxy `/health` and `/api/v1/*`.
4. Note: Vercel hosts the Next.js UI only — FastAPI, the separate PostgreSQL worker, and Upstox/NVIDIA credentials must stay on your backend host (never add API secrets to Vercel client `NEXT_PUBLIC_*` env vars).

## Option B — Bare-Metal Local (no Docker)

```powershell
# Terminal 1 — Backend API
$env:DATABASE_URL = "<your-postgresql-url>"
$env:DATA_PROVIDER = "upstox"
$env:UPSTOX_OWNER_CONSENT = "1"
$env:SEED_GOLDEN_FIXTURE = "0"
$env:MODEL_PROVIDER = "nvidia" # or "fake"
uv run --project backend alembic upgrade head
uv run --project backend uvicorn research_app.api:app --host 127.0.0.1 --port 8000

# Terminal 2 — Separate Durable Worker (same env vars)
uv run --project backend python -m research_app.runtime.worker --poll-interval 0.5

# Terminal 3 — Standalone Frontend (zero next-start standalone warnings)
Set-Location apps\web
$env:BACKEND_URL = "http://127.0.0.1:8000"
npm run build
Copy-Item -Path "public" -Destination ".next\standalone\public" -Recurse -Force
New-Item -ItemType Directory -Path ".next\standalone\.next\static" -Force | Out-Null
Copy-Item -Path ".next\static\*" -Destination ".next\standalone\.next\static" -Recurse -Force
$env:HOSTNAME = "127.0.0.1"
$env:PORT = "3001"
Set-Location .next\standalone
node server.js
```

## Pre-Deploy Safety Checklist

- [ ] Rotate any `UPSTOX_*` or `NVIDIA_API_KEY` credentials that were ever shared in chat.
- [ ] Confirm `.env` and `.local/` remain excluded from Git and Docker build contexts (`.dockerignore`).
- [ ] Do not expose ports `8000` or `3001` publicly without adding owner authentication and an HTTPS reverse proxy.
- [ ] Confirm `DATA_PROVIDER`, `MODEL_PROVIDER`, `UPSTOX_OWNER_CONSENT`, and `DATABASE_URL` match across both `backend` and `worker`.
- [ ] Understand current Upstox data limits: cash equities, ETFs, and commodity ETFs are supported (`22,925` catalog identities); mutual-fund NAV, sector classification, and continuous tick streaming are not yet provided by this adapter.
