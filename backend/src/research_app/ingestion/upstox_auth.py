"""Server-side Upstox OAuth 2.0 & read-only Analytics Token manager.

Official documentation checked on 2026-12-23:
- Authorize dialog: https://api.upstox.com/v2/login/authorization/dialog
  (docs: https://upstox.com/developer/api-documentation/login/)
- Token exchange:   https://api.upstox.com/v2/login/authorization/token
  (docs: https://upstox.com/developer/api-documentation/get-token/)
- Expiry rule:      Standard OAuth access tokens expire strictly at 3:30 AM IST the following day.
- Analytics token:  Read-only long-lived (1 year) token generated in Developer Apps dashboard;
                    cannot place/modify/cancel orders.
- Rate limits:      50 req/s, 500 req/min, 2,000 req/30 min for standard market-data APIs.

Security invariants:
- Secrets (`UPSTOX_API_SECRET`, `UPSTOX_ACCESS_TOKEN`, `UPSTOX_ANALYTICS_TOKEN`) NEVER leave
  the server process, NEVER appear in JSON status responses, HTML callbacks, logs, or error text.
- Acquisition is strictly read-only. No order or trading endpoint exists anywhere in this module.
"""

from __future__ import annotations

import json
import os
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx

UPSTOX_AUTHORIZE_URL = "https://api.upstox.com/v2/login/authorization/dialog"
UPSTOX_TOKEN_URL = "https://api.upstox.com/v2/login/authorization/token"
UPSTOX_QUOTE_URL = "https://api.upstox.com/v2/market-quote/quotes"
DEFAULT_REDIRECT_URI = "http://127.0.0.1:8000/api/v1/providers/upstox/callback"
DOCS_CHECKED_AT = "2026-12-23"
IST = ZoneInfo("Asia/Kolkata")
_STATE_TTL_SECONDS = 600


def load_ignored_env_file(env_path: str | Path | None = None) -> list[str]:
    """Load key=value pairs from an ignored local .env without overriding existing env vars.

    Returns ONLY the list of variable NAMES loaded — NEVER values.
    Checks explicit `env_path`, then `UPSTOX_ENV_FILE`, then repo-root `.env`.
    """
    candidates: list[Path] = []
    if env_path is not None:
        candidates.append(Path(env_path))
    else:
        env_override = os.getenv("UPSTOX_ENV_FILE")
        if env_override:
            # Fail closed if an explicit UPSTOX_ENV_FILE override is specified (do not fall back to repo .env).
            candidates.append(Path(env_override))
        else:
            # Default: repository root relative to this module (backend/src/research_app/ingestion/upstox_auth.py)
            candidates.append(Path(__file__).resolve().parents[4] / ".env")

    loaded_names: list[str] = []
    for path in candidates:
        if not path.is_file():
            continue
        for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ and val:
                os.environ[key] = val
                loaded_names.append(key)
        break
    return loaded_names


def next_upstox_expiry_ist(now: datetime | None = None) -> datetime:
    """Compute the next 3:30 AM IST expiry timestamp for a standard Upstox OAuth token."""
    current = (now or datetime.now(UTC)).astimezone(IST)
    target = current.replace(hour=3, minute=30, second=0, microsecond=0)
    if target <= current:
        target = target + timedelta(days=1)
    return target.astimezone(UTC)


def _scrub(text: str, *secrets_to_hide: str | None) -> str:
    cleaned = text
    for sec in secrets_to_hide:
        if sec and len(sec) >= 4:
            cleaned = cleaned.replace(sec, "[REDACTED]")
    return cleaned


@dataclass(frozen=True)
class UpstoxAuthError(RuntimeError):
    code: str
    message: str
    http_status: int = 400

    def __str__(self) -> str:
        return self.message


class UpstoxAuthManager:
    """Server-side Upstox OAuth & Analytics Token lifecycle manager."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        api_secret: str | None = None,
        analytics_token: str | None = None,
        redirect_uri: str | None = None,
        token_store_path: Path | None = None,
        clock: Callable[[], datetime] | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._explicit_key = api_key
        self._explicit_secret = api_secret
        self._explicit_analytics = analytics_token
        self.redirect_uri = redirect_uri or os.getenv("UPSTOX_REDIRECT_URI", DEFAULT_REDIRECT_URI)
        self.token_store_path = token_store_path
        self.clock = clock or (lambda: datetime.now(UTC))
        self.transport = transport

        self._access_token: str | None = None
        self._expires_at: datetime | None = None
        self._auth_method: str | None = None
        self._last_error_code: str | None = None
        self._last_error_message: str | None = None
        self._last_checked_at: datetime | None = None
        self._pending_states: dict[str, datetime] = {}

        if self.token_store_path and self.token_store_path.is_file():
            self._load_persisted_token()

    @property
    def _api_key(self) -> str:
        return self._explicit_key if self._explicit_key is not None else os.getenv("UPSTOX_API_KEY", "")

    @property
    def _api_secret(self) -> str:
        return self._explicit_secret if self._explicit_secret is not None else os.getenv("UPSTOX_API_SECRET", "")

    @property
    def _analytics_token(self) -> str:
        return (
            self._explicit_analytics
            if self._explicit_analytics is not None
            else os.getenv("UPSTOX_ANALYTICS_TOKEN", "")
        )

    def _load_persisted_token(self) -> None:
        assert self.token_store_path is not None
        try:
            raw = json.loads(self.token_store_path.read_text(encoding="utf-8"))
            tok = raw.get("access_token")
            exp = raw.get("expires_at")
            if isinstance(tok, str) and tok and isinstance(exp, str):
                self._access_token = tok
                self._expires_at = datetime.fromisoformat(exp)
                self._auth_method = raw.get("auth_method", "oauth")
        except (OSError, ValueError, TypeError):
            self._access_token = None
            self._expires_at = None

    def _persist_token(self) -> None:
        if not self.token_store_path:
            return
        self.token_store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "access_token": self._access_token,
            "expires_at": self._expires_at.isoformat() if self._expires_at else None,
            "auth_method": self._auth_method,
        }
        self.token_store_path.write_text(json.dumps(payload), encoding="utf-8")
        try:
            os.chmod(self.token_store_path, 0o600)
        except OSError:
            pass

    def _clear_persisted_token(self) -> None:
        if self.token_store_path and self.token_store_path.is_file():
            try:
                self.token_store_path.unlink()
            except OSError:
                pass

    def get_active_token(self) -> str | None:
        """Return active server-side token for backend adapter use only (never expose to browser)."""
        if self._analytics_token:
            return self._analytics_token
        if not self._access_token:
            return None
        if self._expires_at and self.clock() >= self._expires_at:
            return None
        return self._access_token

    def status(self) -> dict[str, Any]:
        """Return strictly non-secret, UI-safe Upstox connection status."""
        now = self.clock()
        has_analytics = bool(self._analytics_token)
        has_oauth_creds = bool(self._api_key and self._api_secret)
        configured = has_analytics or has_oauth_creds

        if has_analytics:
            conn_status = "connected"
            method = "analytics_token"
            message = "Read-only Upstox Analytics Token configured on server."
            expires_at = None
        elif not configured:
            conn_status = "missing_credentials"
            method = None
            message = (
                "Set UPSTOX_API_KEY and UPSTOX_API_SECRET (or read-only UPSTOX_ANALYTICS_TOKEN) "
                "in the ignored server .env file."
            )
            expires_at = None
        elif self._access_token and self._expires_at and now < self._expires_at:
            conn_status = "connected"
            method = self._auth_method or "oauth"
            message = "Authorized via server-side Upstox OAuth (read-only market data)."
            expires_at = self._expires_at.isoformat()
        elif self._access_token and self._expires_at and now >= self._expires_at:
            conn_status = "expired_token"
            method = self._auth_method or "oauth"
            message = "Upstox access token expired (daily 3:30 AM IST reset). Re-authorize to continue."
            expires_at = self._expires_at.isoformat()
        else:
            conn_status = "authorization_required"
            method = "oauth"
            message = (
                self._last_error_message
                or "Credentials present. Complete manual Upstox login to issue a read-only session token."
            )
            expires_at = None

        return {
            "provider": "upstox",
            "mode": "read_only",
            "configured": configured,
            "auth_method": method,
            "status": conn_status,
            "expires_at": expires_at,
            "redirect_uri": self.redirect_uri,
            "message": message,
            "last_error_code": self._last_error_code,
            "last_checked_at": self._last_checked_at.isoformat() if self._last_checked_at else None,
            "docs_checked_at": DOCS_CHECKED_AT,
        }

    def create_authorization_url(self) -> dict[str, str]:
        """Generate a CSRF-protected Upstox login dialog URL. Never includes client_secret."""
        if not self._api_key or not self._api_secret:
            raise UpstoxAuthError(
                code="missing_credentials",
                message="UPSTOX_API_KEY and UPSTOX_API_SECRET must be set in server .env before authorizing.",
                http_status=400,
            )
        now = self.clock()
        # Drop expired states
        self._pending_states = {s: exp for s, exp in self._pending_states.items() if exp > now}
        state = secrets.token_urlsafe(24)
        self._pending_states[state] = now + timedelta(seconds=_STATE_TTL_SECONDS)
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self._api_key,
                "redirect_uri": self.redirect_uri,
                "state": state,
            }
        )
        return {
            "authorize_url": f"{UPSTOX_AUTHORIZE_URL}?{query}",
            "redirect_uri": self.redirect_uri,
            "expires_note": "Standard Upstox OAuth tokens expire daily at 3:30 AM IST.",
        }

    def handle_callback(
        self,
        *,
        code: str | None = None,
        state: str | None = None,
        error: str | None = None,
        error_description: str | None = None,
    ) -> dict[str, Any]:
        """Validate CSRF state and exchange single-use authorization code server-side."""
        if error:
            msg = _scrub(
                f"Upstox authorization denied: {error_description or error}",
                self._api_key,
                self._api_secret,
                self._access_token,
                self._analytics_token,
            )
            now = self.clock()
            has_valid_state = bool(
                state and any(secrets.compare_digest(p, state) and exp > now for p, exp in self._pending_states.items())
            )
            if has_valid_state:
                self._last_error_code = "denied_authorization"
                self._last_error_message = msg
            raise UpstoxAuthError(code="denied_authorization", message=msg, http_status=400)

        if not state:
            raise UpstoxAuthError(code="invalid_state", message="Missing OAuth state parameter.", http_status=400)

        now = self.clock()
        matched_state: str | None = None
        for pending, exp in list(self._pending_states.items()):
            if secrets.compare_digest(pending, state):
                matched_state = pending
                if exp <= now:
                    del self._pending_states[pending]
                    raise UpstoxAuthError(
                        code="invalid_state", message="OAuth state expired. Start authorization again.", http_status=400
                    )
                break
        if matched_state is None:
            raise UpstoxAuthError(
                code="invalid_state", message="Invalid OAuth state parameter (CSRF check failed).", http_status=400
            )
        del self._pending_states[matched_state]

        if not code:
            raise UpstoxAuthError(code="missing_code", message="Missing authorization code.", http_status=400)
        if not self._api_key or not self._api_secret:
            raise UpstoxAuthError(
                code="missing_credentials",
                message="UPSTOX_API_KEY and UPSTOX_API_SECRET must be configured on the server.",
                http_status=400,
            )

        try:
            with httpx.Client(transport=self.transport, timeout=15.0) as client:
                response = client.post(
                    UPSTOX_TOKEN_URL,
                    headers={"accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
                    data={
                        "code": code,
                        "client_id": self._api_key,
                        "client_secret": self._api_secret,
                        "redirect_uri": self.redirect_uri,
                        "grant_type": "authorization_code",
                    },
                )
        except httpx.TimeoutException as exc:
            self._last_error_code = "timeout"
            self._last_error_message = "Upstox token endpoint timed out."
            raise UpstoxAuthError(code="timeout", message=self._last_error_message, http_status=504) from exc
        except httpx.HTTPError as exc:
            self._last_error_code = "provider_error"
            self._last_error_message = _scrub("Upstox token request failed.", self._api_key, self._api_secret)
            raise UpstoxAuthError(code="provider_error", message=self._last_error_message, http_status=502) from exc

        if response.status_code == 401:
            self._last_error_code = "invalid_credentials"
            self._last_error_message = "Upstox rejected client credentials or authorization code (HTTP 401)."
            raise UpstoxAuthError(code="invalid_credentials", message=self._last_error_message, http_status=401)
        if response.status_code == 403:
            self._last_error_code = "insufficient_access"
            self._last_error_message = "Upstox denied access for this app or token (HTTP 403)."
            raise UpstoxAuthError(code="insufficient_access", message=self._last_error_message, http_status=403)
        if response.status_code == 429:
            self._last_error_code = "rate_limited"
            self._last_error_message = "Upstox rate limit reached (HTTP 429). Retry later."
            raise UpstoxAuthError(code="rate_limited", message=self._last_error_message, http_status=429)
        if response.status_code >= 400:
            self._last_error_code = "provider_error"
            self._last_error_message = f"Upstox token endpoint returned HTTP {response.status_code}."
            raise UpstoxAuthError(code="provider_error", message=self._last_error_message, http_status=502)

        try:
            body = response.json()
            access_token = body.get("access_token") if isinstance(body, dict) else None
            if not isinstance(access_token, str) or not access_token.strip():
                raise ValueError("Missing access_token")
        except (ValueError, TypeError) as exc:
            self._last_error_code = "malformed_response"
            self._last_error_message = "Upstox token endpoint returned an invalid response payload."
            raise UpstoxAuthError(code="malformed_response", message=self._last_error_message, http_status=502) from exc

        self._access_token = access_token.strip()
        self._expires_at = next_upstox_expiry_ist(now)
        self._auth_method = "oauth"
        self._last_error_code = None
        self._last_error_message = None
        self._last_checked_at = now
        self._persist_token()
        return self.status()

    def probe_quote(self, instrument_key: str = "NSE_EQ|INE002A01018") -> dict[str, Any]:
        """Minimal read-only Upstox market-quote probe. Never returns credentials."""
        token = self.get_active_token()
        now = self.clock()
        self._last_checked_at = now
        if not token:
            st = self.status()
            code = (
                st["status"] if st["status"] in {"missing_credentials", "expired_token"} else "authorization_required"
            )
            raise UpstoxAuthError(code=code, message=st["message"], http_status=401)

        try:
            with httpx.Client(transport=self.transport, timeout=15.0) as client:
                response = client.get(
                    UPSTOX_QUOTE_URL,
                    headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
                    params={"instrument_key": instrument_key},
                )
        except httpx.TimeoutException as exc:
            self._last_error_code = "timeout"
            self._last_error_message = "Upstox quote probe timed out."
            raise UpstoxAuthError(code="timeout", message=self._last_error_message, http_status=504) from exc
        except httpx.HTTPError as exc:
            self._last_error_code = "provider_error"
            self._last_error_message = "Upstox quote probe failed due to network/transport error."
            raise UpstoxAuthError(code="provider_error", message=self._last_error_message, http_status=502) from exc

        if response.status_code == 401:
            self._last_error_code = "expired_token"
            self._last_error_message = "Upstox rejected token (HTTP 401 — expired or revoked)."
            raise UpstoxAuthError(code="expired_token", message=self._last_error_message, http_status=401)
        if response.status_code == 403:
            self._last_error_code = "insufficient_access"
            self._last_error_message = "Upstox denied market-quote access (HTTP 403)."
            raise UpstoxAuthError(code="insufficient_access", message=self._last_error_message, http_status=403)
        if response.status_code == 429:
            self._last_error_code = "rate_limited"
            self._last_error_message = "Upstox rate limit reached (HTTP 429)."
            raise UpstoxAuthError(code="rate_limited", message=self._last_error_message, http_status=429)
        if response.status_code >= 400:
            self._last_error_code = "provider_error"
            self._last_error_message = f"Upstox market quote returned HTTP {response.status_code}."
            raise UpstoxAuthError(code="provider_error", message=self._last_error_message, http_status=502)

        try:
            payload = response.json()
            if not isinstance(payload, dict) or payload.get("status") != "success":
                raise ValueError("Unexpected status")
            data_map = payload.get("data") or {}
            fields_present = (
                sorted(next(iter(data_map.values())).keys())
                if data_map and isinstance(next(iter(data_map.values())), dict)
                else []
            )
        except (ValueError, TypeError) as exc:
            self._last_error_code = "malformed_response"
            self._last_error_message = "Upstox quote probe returned malformed JSON."
            raise UpstoxAuthError(code="malformed_response", message=self._last_error_message, http_status=502) from exc

        self._last_error_code = None
        self._last_error_message = None
        return {
            "endpoint": UPSTOX_QUOTE_URL,
            "http_status": response.status_code,
            "checked_at": now.isoformat(),
            "instrument_key": instrument_key,
            "fields_present": fields_present,
            "freshness": "ok" if data_map else "missing",
            "mode": "read_only",
        }

    def disconnect(self) -> dict[str, Any]:
        self._access_token = None
        self._expires_at = None
        self._auth_method = None
        self._last_error_code = None
        self._last_error_message = None
        self._pending_states.clear()
        self._clear_persisted_token()
        return self.status()
