"""WebSocket transports with reconnect and subscription restoration.

Protocol details verified against the official ``fyers-apiv3`` SDK:

- Authentication happens on the WebSocket *handshake* via an
  ``authorization: <client_id>:<access_token>`` header (there is no JSON
  "CONNECT" frame).
- The order socket (``wss://socket.fyers.in/trade/v3``) speaks JSON and is
  subscribed with ``{"T": "SUB_ORD", "SLIST": [...], "SUB_T": 1}``.
- The data socket (``wss://socket.fyers.in/hsm/v1-5/prod``) speaks a binary
  HSM protocol that additionally requires converting symbols to HSM tokens
  via REST first; until that codec is implemented this transport connects
  and safely skips undecodable binary frames.
- The SDK keeps connections alive with a literal ``"ping"`` text frame.

The websocket implementation is injectable (``connector``) so tests can drive
the transport with an in-memory fake; connectors receive
``(url, headers=...)`` and may ignore ``headers``.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable

from .constants import MODE_LITE
from .ws import FyersSubscriptionState, order_socket_subscribe_message

PING_INTERVAL_SECONDS = 30.0


def _default_connector():
    try:
        import websockets
    except ImportError as exc:
        raise RuntimeError("Install the optional 'websockets' dependency for live streaming") from exc

    def connector(url: str, headers: dict | None = None):
        try:
            return websockets.connect(url, additional_headers=headers)  # websockets >= 13
        except TypeError:
            return websockets.connect(url, extra_headers=headers)  # websockets < 13
    return connector


class FyersWebSocketTransport:
    """Base transport: handshake auth, reconnect with backoff, keepalive."""

    def __init__(
        self,
        url: str,
        token: str,
        *,
        connector=None,
        retry_seconds: float = 1.0,
        max_retry_seconds: float = 30.0,
        ping_interval: float | None = PING_INTERVAL_SECONDS,
        on_connect: Callable[[], Awaitable[None]] | None = None,
    ):
        self.url, self.token = url, token
        self.connector = connector
        self.retry_seconds = retry_seconds
        self.max_retry_seconds = max_retry_seconds
        self.ping_interval = ping_interval
        self.on_connect = on_connect
        self.state = FyersSubscriptionState()
        self._running = False
        self._socket = None

    def auth_headers(self) -> dict:
        return {"authorization": self.token}

    def subscribe(self, symbols: list[str], mode: int = MODE_LITE) -> None:
        self.state.add(symbols, mode)

    def unsubscribe(self, symbols: list[str]) -> None:
        self.state.remove(symbols)

    async def send(self, message: str) -> None:
        if self._socket is None:
            raise RuntimeError("WebSocket is not connected")
        await self._socket.send(message)

    def _open(self):
        try:
            return self.connector(self.url, headers=self.auth_headers())
        except TypeError:
            return self.connector(self.url)

    async def _post_connect(self, socket) -> None:
        for message in self.state.messages():
            await socket.send(message)

    async def _keepalive(self, socket) -> None:
        while True:
            await asyncio.sleep(self.ping_interval)
            await socket.send("ping")

    async def run(self, on_message: Callable[[dict], Awaitable[None]]) -> None:
        if self.connector is None:
            self.connector = _default_connector()
        self._running = True
        backoff = self.retry_seconds
        while self._running:
            ping_task = None
            try:
                async with self._open() as socket:
                    self._socket = socket
                    await self._post_connect(socket)
                    if self.on_connect is not None:
                        await self.on_connect()
                    if self.ping_interval:
                        ping_task = asyncio.ensure_future(self._keepalive(socket))
                    backoff = self.retry_seconds  # reset after successful connect
                    async for raw in socket:
                        payload = self._decode(raw)
                        if payload is not None:
                            await on_message(payload)
            except asyncio.CancelledError:
                raise
            except (OSError, ConnectionError):
                pass
            finally:
                self._socket = None
                if ping_task is not None:
                    ping_task.cancel()
            if self._running:
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, self.max_retry_seconds)

    @staticmethod
    def _decode(raw) -> dict | None:
        """Decode a JSON frame; binary HSM frames and 'pong' text are skipped
        (the HSM codec is not implemented yet)."""
        try:
            if isinstance(raw, (bytes, bytearray)):
                return json.loads(raw.decode())
            return json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

    def stop(self) -> None:
        self._running = False


class FyersOrderSocketTransport(FyersWebSocketTransport):
    """Order-socket transport: subscribes to order/trade/position topics."""

    def __init__(self, url: str, token: str, **kwargs):
        super().__init__(url, token, **kwargs)
        self.topics: tuple[str, ...] = ("OnOrders", "OnTrades", "OnPositions")

    async def _post_connect(self, socket) -> None:
        await socket.send(order_socket_subscribe_message(self.topics))
