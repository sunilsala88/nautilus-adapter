"""Fyers OAuth2 flow helpers and access-token lifecycle management.

Fyers v3 auth flow:

1. Direct the user to :func:`generate_authcode_url` and complete the login.
2. Fyers redirects to your app's redirect URI with an ``auth_code``.
3. Exchange it via :meth:`FyersAuthenticator.validate_authcode` for an
   ``access_token`` (valid until roughly 6 AM IST the next day) plus a
   ``refresh_token`` (valid ~15 days).
4. Renew daily with :meth:`FyersAuthenticator.refresh_access_token`.

:class:`TokenManager` keeps the current token and transparently invokes a
refresh callback shortly before expiry.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable
from urllib.parse import urlencode

AUTHCODE_URL = "https://api-t1.fyers.in/api/v3/generate-authcode"
VALIDATE_AUTHCODE_PATH = "/api/v3/validate-authcode"
VALIDATE_REFRESH_PATH = "/api/v3/validate-refresh-token"


def app_id_hash(client_id: str, secret_key: str) -> str:
    """SHA-256 of ``client_id:secret_key`` as required by the token endpoints."""
    return hashlib.sha256(f"{client_id}:{secret_key}".encode()).hexdigest()


def generate_authcode_url(client_id: str, redirect_uri: str, *, state: str = "nautilus") -> str:
    """Build the login URL the user must visit to obtain an auth code."""
    query = urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "state": state,
    })
    return f"{AUTHCODE_URL}?{query}"


@dataclass
class FyersAuthenticator:
    """Exchanges auth codes / refresh tokens for access tokens.

    ``post`` is an injectable async callable ``(path, body) -> dict`` so the
    authenticator can share the adapter's HTTP client (and be tested without
    network access).
    """

    client_id: str
    secret_key: str
    post: Callable[[str, dict], Awaitable[dict]]

    async def validate_authcode(self, auth_code: str) -> dict[str, Any]:
        payload = await self.post(VALIDATE_AUTHCODE_PATH, {
            "grant_type": "authorization_code",
            "appIdHash": app_id_hash(self.client_id, self.secret_key),
            "code": auth_code,
        })
        self._check(payload)
        return payload

    async def refresh_access_token(self, refresh_token: str, pin: str) -> dict[str, Any]:
        payload = await self.post(VALIDATE_REFRESH_PATH, {
            "grant_type": "refresh_token",
            "appIdHash": app_id_hash(self.client_id, self.secret_key),
            "refresh_token": refresh_token,
            "pin": pin,
        })
        self._check(payload)
        return payload

    @staticmethod
    def _check(payload: dict) -> None:
        if not isinstance(payload, dict) or "access_token" not in payload:
            raise RuntimeError(f"Fyers auth failed: {payload!r}")


@dataclass
class TokenManager:
    access_token: str
    expires_at: float
    refresh_callback: Callable[[], Awaitable[tuple[str, float]]] | None = None
    refresh_margin_seconds: int = 300

    def valid(self) -> bool:
        return bool(self.access_token) and time.time() < self.expires_at - self.refresh_margin_seconds

    async def get(self) -> str:
        if not self.valid() and self.refresh_callback is not None:
            token, expires_at = await self.refresh_callback()
            self.access_token, self.expires_at = token, expires_at
        if not self.access_token:
            raise RuntimeError("Fyers access token is unavailable or expired")
        return self.access_token
