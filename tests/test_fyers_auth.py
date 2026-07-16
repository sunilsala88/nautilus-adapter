import hashlib
import time
from urllib.parse import parse_qs, urlparse

import pytest

from nautilus_fyers.auth import (
    FyersAuthenticator,
    TokenManager,
    app_id_hash,
    generate_authcode_url,
)


def test_app_id_hash_matches_sha256_of_id_and_secret():
    expected = hashlib.sha256(b"ABCD1234-100:sekret").hexdigest()
    assert app_id_hash("ABCD1234-100", "sekret") == expected


def test_generate_authcode_url_contains_required_query_params():
    url = generate_authcode_url("ABCD1234-100", "https://example.com/callback", state="xyz")
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert query["client_id"] == ["ABCD1234-100"]
    assert query["redirect_uri"] == ["https://example.com/callback"]
    assert query["response_type"] == ["code"]
    assert query["state"] == ["xyz"]


async def test_validate_authcode_posts_grant_and_returns_tokens():
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"s": "ok", "access_token": "new-token", "refresh_token": "refresh"}

    auth = FyersAuthenticator(client_id="ABCD1234-100", secret_key="sekret", post=fake_post)
    payload = await auth.validate_authcode("the-auth-code")

    assert payload["access_token"] == "new-token"
    path, body = calls[0]
    assert path == "/api/v3/validate-authcode"
    assert body["grant_type"] == "authorization_code"
    assert body["code"] == "the-auth-code"
    assert body["appIdHash"] == app_id_hash("ABCD1234-100", "sekret")


async def test_refresh_access_token_posts_refresh_grant():
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"s": "ok", "access_token": "refreshed"}

    auth = FyersAuthenticator(client_id="ABCD1234-100", secret_key="sekret", post=fake_post)
    payload = await auth.refresh_access_token("refresh-token", pin="1234")

    assert payload["access_token"] == "refreshed"
    path, body = calls[0]
    assert path == "/api/v3/validate-refresh-token"
    assert body["grant_type"] == "refresh_token"
    assert body["refresh_token"] == "refresh-token"
    assert body["pin"] == "1234"


async def test_validate_authcode_raises_on_error_payload():
    async def fake_post(path, body):
        return {"s": "error", "message": "invalid auth code"}

    auth = FyersAuthenticator(client_id="id", secret_key="secret", post=fake_post)
    with pytest.raises(RuntimeError):
        await auth.validate_authcode("bad-code")


async def test_token_manager_refreshes_expired_token():
    async def refresh():
        return "fresh-token", time.time() + 3600

    manager = TokenManager(access_token="stale", expires_at=time.time() - 10, refresh_callback=refresh)
    assert not manager.valid()
    assert await manager.get() == "fresh-token"
    assert manager.valid()


async def test_token_manager_raises_without_token_or_refresh():
    manager = TokenManager(access_token="", expires_at=0)
    with pytest.raises(RuntimeError):
        await manager.get()
