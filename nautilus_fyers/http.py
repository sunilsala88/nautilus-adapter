"""Typed REST client for the Fyers v3 API.

Trading endpoints live under ``/api/v3`` and market-data endpoints under
``/data`` on ``api-t1.fyers.in``.  The client adds:

- token-bucket rate limiting (Fyers allows ~10 requests/second),
- bounded retries with backoff for transport-level failures,
- normalization of Fyers ``{"s": "error", ...}`` payloads into
  :class:`FyersHttpError`.

The raw transport is injectable (``transport`` argument) so tests can run
without network access; the default uses ``urllib`` in a worker thread.
"""

from __future__ import annotations

import asyncio
import json
import ssl
import time
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import FyersConfig


def _ssl_context() -> ssl.SSLContext:
    # Framework builds of Python on macOS don't see the system trust store;
    # prefer certifi's CA bundle when it is installed.
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


class FyersHttpError(RuntimeError):
    def __init__(self, status: int, message: str, payload: Any = None):
        super().__init__(f"Fyers HTTP {status}: {message}")
        self.status, self.payload = status, payload

    @property
    def retryable(self) -> bool:
        return self.status in (0, 408, 429, 500, 502, 503, 504)


class TokenBucket:
    """Simple async token bucket used to respect Fyers REST rate limits."""

    def __init__(self, rate: float, capacity: float | None = None):
        self.rate = max(rate, 0.001)
        self.capacity = capacity if capacity is not None else max(rate, 1.0)
        self._tokens = self.capacity
        self._last = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = time.monotonic()
                self._tokens = min(self.capacity, self._tokens + (now - self._last) * self.rate)
                self._last = now
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                await asyncio.sleep((1.0 - self._tokens) / self.rate)


class FyersHttpClient:
    def __init__(
        self,
        config: FyersConfig,
        *,
        transport: Callable[[str, str, dict, bytes | None], Any] | None = None,
        token_provider: Callable[[], Any] | None = None,
    ):
        self.config = config
        self._transport = transport or self._urllib_transport
        self._token_provider = token_provider  # optional async () -> str
        self._bucket = TokenBucket(config.max_requests_per_second)

    # -- core -----------------------------------------------------------

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        body: Mapping[str, Any] | None = None,
        authenticated: bool = True,
    ) -> Any:
        query = f"?{urlencode({k: v for k, v in (params or {}).items() if v is not None})}" if params else ""
        url = self.config.base_url.rstrip("/") + path + query
        data = json.dumps(body).encode() if body is not None else None
        headers = {
            "Content-Type": "application/json",
            "version": "3",  # required by Fyers v3 endpoints
            "User-Agent": "nautilus-fyers/0.1.0",
        }
        if authenticated:
            headers["Authorization"] = await self._authorization()

        attempt = 0
        while True:
            await self._bucket.acquire()
            try:
                payload = await self._call_transport(method.upper(), url, headers, data)
            except FyersHttpError as exc:
                attempt += 1
                if not exc.retryable or attempt > self.config.max_retries:
                    raise
                await asyncio.sleep(self.config.retry_backoff_seconds * (2 ** (attempt - 1)))
                continue
            if isinstance(payload, dict) and payload.get("s") == "error":
                raise FyersHttpError(200, str(payload.get("message", "Fyers API error")), payload)
            return payload

    async def _authorization(self) -> str:
        if self._token_provider is not None:
            token = await self._token_provider()
            if self.config.client_id:
                return f"{self.config.client_id}:{token}"
            return token
        return self.config.authorization()

    async def _call_transport(self, method: str, url: str, headers: dict, data: bytes | None) -> Any:
        result = self._transport(method, url, headers, data)
        if asyncio.iscoroutine(result):
            return await result
        return result

    async def _urllib_transport(self, method: str, url: str, headers: dict, data: bytes | None) -> Any:
        return await asyncio.to_thread(self._urllib_sync, method, url, headers, data)

    def _urllib_sync(self, method: str, url: str, headers: dict, data: bytes | None) -> Any:
        request = Request(url, data=data, method=method, headers=headers)
        try:
            with urlopen(request, timeout=self.config.timeout_seconds, context=_ssl_context()) as response:
                return json.loads(response.read().decode() or "{}")
        except HTTPError as exc:
            raw = exc.read().decode(errors="replace")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = raw
            raise FyersHttpError(exc.code, str(payload), payload) from exc
        except URLError as exc:
            raise FyersHttpError(0, str(exc.reason)) from exc

    # -- market data ------------------------------------------------------

    async def quotes(self, symbols: list[str]) -> Any:
        return await self.request("GET", "/data/quotes", params={"symbols": ",".join(symbols)})

    async def market_depth(self, symbol: str, *, ohlcv_flag: int = 1) -> Any:
        return await self.request("GET", "/data/depth", params={"symbol": symbol, "ohlcv_flag": ohlcv_flag})

    async def history(
        self,
        symbol: str,
        *,
        resolution: str = "D",
        range_from: str | int | None = None,
        range_to: str | int | None = None,
        date_format: int = 1,
        cont_flag: int = 1,
        **extra: Any,
    ) -> Any:
        params = {
            "symbol": symbol,
            "resolution": resolution,
            "date_format": date_format,
            "range_from": range_from,
            "range_to": range_to,
            "cont_flag": cont_flag,
            **extra,
        }
        return await self.request("GET", "/data/history", params=params)

    # -- trading ----------------------------------------------------------

    async def place_order(self, order: Mapping[str, Any]) -> Any:
        return await self.request("POST", "/api/v3/orders/sync", body=dict(order))

    async def modify_order(self, order: Mapping[str, Any]) -> Any:
        return await self.request("PATCH", "/api/v3/orders/sync", body=dict(order))

    async def cancel_order(self, order_id: str) -> Any:
        return await self.request("DELETE", "/api/v3/orders/sync", body={"id": order_id})

    async def orders(self, order_id: str | None = None) -> Any:
        params = {"id": order_id} if order_id else None
        return await self.request("GET", "/api/v3/orders", params=params)

    async def positions(self) -> Any:
        return await self.request("GET", "/api/v3/positions")

    async def holdings(self) -> Any:
        return await self.request("GET", "/api/v3/holdings")

    async def funds(self) -> Any:
        return await self.request("GET", "/api/v3/funds")

    async def tradebook(self) -> Any:
        return await self.request("GET", "/api/v3/tradebook")

    # -- auth (unauthenticated token exchange) -----------------------------

    async def post_auth(self, path: str, body: Mapping[str, Any]) -> Any:
        return await self.request("POST", path, body=body, authenticated=False)
