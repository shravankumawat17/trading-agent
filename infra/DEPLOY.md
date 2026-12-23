# Private Self-Hosted Deployment Guide

RupeeLens is designed for **private, single-owner deployment** (loopback or private LAN/VPN only). It includes no multi-user auth, billing, or brokerage order execution.

## Option A — Docker Compose (recommended self-hosted)

1. Copy `.env.example` to `.env` (never commit `.env`) and set a strong `POSTGRES_PASSWORD`:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Build and start PostgreSQL 16, FastAPI backend, and Next.js standalone frontend:
   ```powershell
   docker compose up --build -d
   ```
3. Apply database migrations once PostgreSQL is healthy:
   ```powershell
   docker compose exec backend alembic upgrade head
   ```
4. Open `http://127.0.0.1:3001`.
   - Go to **Settings → Data & Demo Mode → Auto-detect API** to connect the UI to the backend (`http://127.0.0.1:8000`).
   - Backend health check: `http://127.0.0.1:8000/health`

To stop safely:
```powershell
docker compose down
```

> Both services bind to `127.0.0.1` by default so they are not exposed publicly.

## Option B — Bare-Metal Local (no Docker)

```powershell
# Terminal 1 — Backend
$env:SEED_GOLDEN_FIXTURE="1"
$env:MODEL_PROVIDER="fake"
uv run --project backend uvicorn research_app.api:app --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend
Set-Location apps/web
npm ci
npm run build
npx next start --hostname 127.0.0.1 --port 3001
```

## Pre-Deploy Safety Checklist

- [ ] Keep `MODEL_PROVIDER=fake` unless you have rotated `NVIDIA_API_KEY` and verified cost/privacy terms.
- [ ] Do not expose port `8000` or `3001` directly to the public internet without adding owner authentication and HTTPS reverse proxy.
- [ ] Confirm `.env` and `.local/` remain excluded from Git and Docker images.
- [ ] Run GitHub Actions CI (`ci.yml`) green on `main`.
- [ ] For live market data (`DATA-10`), keep `UPSTOX_ANALYTICS_TOKEN` private and pass `--owner-consent` only for consented local smoke runs.
