import time

import pytest

from nautilus_fyers.config import FyersConfig
from nautilus_fyers.http import FyersHttpClient, FyersHttpError, TokenBucket

from .conftest import FakeHttpTransport, load_fixture


async def test_authorization_header_is_client_id_colon_token(http, fake_transport):
    await http.quotes(["NSE:SBIN-EQ"])
    request = fake_transport.requests[0]
    assert request["headers"]["Authorization"] == "ABCD1234-100:test-token"
    assert request["path"] == "/data/quotes"
    assert "symbols=NSE%3ASBIN-EQ" in request["query"]


async def test_error_payload_is_normalized_to_exception(config):
    transport = FakeHttpTransport({("GET", "/api/v3/funds"): {"s": "error", "code": -15, "message": "Invalid token"}})
    http = FyersHttpClient(config, transport=transport)
    with pytest.raises(FyersHttpError) as excinfo:
        await http.funds()
    assert "Invalid token" in str(excinfo.value)
    assert excinfo.value.payload["code"] == -15


async def test_transient_errors_are_retried_then_succeed(config):
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise FyersHttpError(503, "unavailable")
        return load_fixture("http_get_positions.json")

    transport = FakeHttpTransport({("GET", "/api/v3/positions"): flaky})
    http = FyersHttpClient(config, transport=transport)
    payload = await http.positions()
    assert len(attempts) == 3
    assert payload["netPositions"][0]["symbol"] == "NSE:SBIN-EQ"


async def test_non_retryable_error_raises_immediately(config):
    attempts = []

    def unauthorized():
        attempts.append(1)
        raise FyersHttpError(401, "unauthorized")

    transport = FakeHttpTransport({("GET", "/api/v3/orders"): unauthorized})
    http = FyersHttpClient(config, transport=transport)
    with pytest.raises(FyersHttpError):
        await http.orders()
    assert len(attempts) == 1


async def test_trading_endpoints_use_api_v3_paths(http, fake_transport):
    await http.place_order({"symbol": "NSE:SBIN-EQ", "qty": 1})
    await http.cancel_order("808058117761")
    await http.orders()
    await http.tradebook()
    paths = [(r["method"], r["path"]) for r in fake_transport.requests]
    assert ("POST", "/api/v3/orders/sync") in paths
    assert ("DELETE", "/api/v3/orders/sync") in paths
    assert ("GET", "/api/v3/orders") in paths
    assert ("GET", "/api/v3/tradebook") in paths


async def test_history_builds_expected_query(http, fake_transport):
    await http.history("NSE:SBIN-EQ", resolution="5", range_from="2026-07-01", range_to="2026-07-15")
    request = fake_transport.requests[0]
    assert request["path"] == "/data/history"
    assert "resolution=5" in request["query"]
    assert "range_from=2026-07-01" in request["query"]


async def test_token_provider_overrides_static_token(config):
    transport = FakeHttpTransport()

    async def provider():
        return "dynamic-token"

    http = FyersHttpClient(config, transport=transport, token_provider=provider)
    await http.funds()
    assert transport.requests[0]["headers"]["Authorization"] == "ABCD1234-100:dynamic-token"


async def test_token_bucket_throttles_burst_beyond_capacity():
    bucket = TokenBucket(rate=100.0, capacity=1.0)
    start = time.monotonic()
    await bucket.acquire()
    await bucket.acquire()  # must wait ~10ms for refill
    elapsed = time.monotonic() - start
    assert elapsed >= 0.008
