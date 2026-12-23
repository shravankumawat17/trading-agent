# Upstox Read-Only Integration Handoff (`lane/integration-repair`)

**Date Checked:** `2026-12-23`  
**Status:** Server-side OAuth 2.0 & Analytics Token integration **implemented and verified offline (mocked)**. **Live Upstox connection is NOT yet verified** pending secret rotation and manual owner authorization.

## Official Upstox Documentation Verified (`2026-12-23`)

- **Authorize dialog (`GET`):** `https://api.upstox.com/v2/login/authorization/dialog` (`client_id`, `redirect_uri`, `response_type=code`, `state`) — https://upstox.com/developer/api-documentation/login/
- **Token exchange (`POST`, `application/x-www-form-urlencoded`):** `https://api.upstox.com/v2/login/authorization/token` (`code`, `client_id`, `client_secret`, `redirect_uri`, `grant_type=authorization_code`) — https://upstox.com/developer/api-documentation/get-token/
- **Standard OAuth expiry:** Access tokens expire strictly at **3:30 AM IST the following day**.
- **Read-only Analytics Token (optional alternative):** Valid for **1 year**, strictly read-only (cannot place/modify/cancel orders).
- **Rate limits (standard market data):** `50 req/s`, `500 req/min`, `2,000 req/30 min` (enforced by `UPSTOX_POLICY` in `backend/src/research_app/ingestion/rights.py`).

## Implemented Components

- **Backend OAuth & token manager:** `backend/src/research_app/ingestion/upstox_auth.py`
  - `load_ignored_env_file()` — loads ignored `.env` explicitly (`UPSTOX_ENV_FILE`, else repo root `.env`) without overriding existing env vars; returns variable **names only**, never values.
  - `UpstoxAuthManager` — CSRF `state` (`secrets.compare_digest`), daily `3:30 AM IST` expiry computation, typed safe errors (`missing_credentials`, `authorization_required`, `invalid_state`, `denied_authorization`, `invalid_credentials`, `expired_token`, `insufficient_access`, `rate_limited`, `timeout`, `malformed_response`, `provider_error`), secret scrubbing on all errors.
- **FastAPI read-only endpoints** (`backend/src/research_app/api.py`):
  - `GET /api/v1/providers/upstox/status` (safe non-secret JSON only)
  - `POST /api/v1/providers/upstox/authorize` (returns CSRF-protected Upstox login URL; never includes `client_secret`)
  - `GET /api/v1/providers/upstox/callback` (exchanges code server-side, returns clean HTML confirmation with zero tokens/secrets)
  - `POST /api/v1/providers/upstox/disconnect`
  - `POST /api/v1/providers/upstox/check` (minimal read-only quote probe; zero trading endpoints)
- **Frontend UI:** `apps/web/src/app/(workspace)/settings/page.tsx` → **Upstox (Read-Only)** tab. Shows live status, callback URL, expiry, last error code, and Authorize / Refresh / Disconnect buttons. **Zero** secrets/tokens stored in browser code or `localStorage`.
- **Mocked Test Suite:** `backend/tests/integration/test_upstox_auth.py` (all passed).

## Verification Results

| Check | Status | Result |
|---|---|---|
| Mocked Upstox tests + DATA + QUANT + integration (`pytest`) | **PASS** | `67 passed, 1 warning in 2.35s` |
| Backend lint (`ruff check`) | **PASS** | `All checks passed!` |
| Contract regen & `npm run check:api` (Windows) | **PASS** | Exit `0` |
| Frontend `typecheck`, `biome lint`, `node --test`, `next build` | **PASS** | Exit `0`, 0 errors/warnings, 3/3 unit tests |
| Frontend secret scan (`apps/web/src`) | **PASS** | `0` secret env references |
| **Live Upstox authenticated check** | **BLOCKED (external)** | Pending owner secret rotation and manual OAuth login (or Analytics Token) |

## Exact Owner Steps for Live Read-Only Connection

1. **Rotate `UPSTOX_API_SECRET`** in your Upstox Developer Console (since the previous secret was shared in chat), and update the ignored `C:\projects\stock predictor\.env` privately (never paste values into chat).
2. **Register exact Redirect / Callback URL** in your Upstox app:
   ```text
   http://127.0.0.1:8000/api/v1/providers/upstox/callback
   ```
3. **Start the backend pointing explicitly at the ignored `.env`** (required when running from a worktree):
   ```powershell
   $env:UPSTOX_ENV_FILE = "C:\projects\stock predictor\.env"
   uv run --project backend uvicorn research_app.api:app --host 127.0.0.1 --port 8000
   ```
4. Open `http://127.0.0.1:3001/settings` → **Data & Demo Mode → Auto-detect API** → **Upstox (Read-Only) → Authorize Upstox**, complete manual login on Upstox, then click **Refresh status**.
5. *(Alternative — no daily redirect)* Generate a **1-year read-only Analytics Token** in the Upstox Developer Dashboard, save it as `UPSTOX_ANALYTICS_TOKEN` in the ignored `.env`, and run:
   ```powershell
   uv run --project backend python -m research_app.ingestion.smoke --instrument eq:NSE:<ISIN> --owner-consent
   ```
