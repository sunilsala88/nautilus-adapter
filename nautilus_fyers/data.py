"""Live market-data client: WebSocket streaming plus REST snapshots/history.

Framework-neutral facade; the Nautilus ``LiveMarketDataClient`` wiring in
``integration.py`` delegates to this class.  Handlers receive the neutral
event dataclasses from ``events.py``.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable

from .config import FyersDataClientConfig
from .constants import MODE_FULL, MODE_LITE, MODE_QUOTE
from .events import BarEvent, DepthEvent, QuoteEvent, TradeEvent, parse_bar, parse_depth, parse_quote, parse_trade
from .http import FyersHttpClient
from .transport import FyersWebSocketTransport

EventHandler = Callable[[object], Awaitable[None]]


class FyersLiveDataClient:
    def __init__(
        self,
        http: FyersHttpClient,
        *,
        config: FyersDataClientConfig | None = None,
        transport: FyersWebSocketTransport | None = None,
    ):
        self.http = http
        self.config = config or http.config
        self.transport = transport
        self._handlers: dict[type, list[EventHandler]] = {}
        self._task: asyncio.Task | None = None
        self._depth_symbols: set[str] = set()

    # -- lifecycle --------------------------------------------------------

    async def connect(self) -> None:
        if self.transport is None:
            self.transport = FyersWebSocketTransport(
                url=getattr(self.config, "base_url_data_ws", ""),
                token=self.config.authorization(),
            )
        if self._task is None or self._task.done():
            self._task = asyncio.ensure_future(self.transport.run(self._on_raw_message))

    async def disconnect(self) -> None:
        if self.transport is not None:
            self.transport.stop()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None

    # -- subscriptions ------------------------------------------------------

    def on(self, event_type: type, handler: EventHandler) -> None:
        self._handlers.setdefault(event_type, []).append(handler)

    async def subscribe_quotes(self, symbols: list[str]) -> None:
        await self._subscribe(symbols, MODE_QUOTE)

    async def subscribe_trades(self, symbols: list[str]) -> None:
        await self._subscribe(symbols, MODE_LITE)

    async def subscribe_depth(self, symbols: list[str]) -> None:
        self._depth_symbols.update(symbols)
        await self._subscribe(symbols, MODE_FULL)

    async def unsubscribe(self, symbols: list[str]) -> None:
        self._depth_symbols.difference_update(symbols)
        if self.transport is not None:
            self.transport.unsubscribe(symbols)
            try:
                await self.transport.send(self.transport.state.unsubscribe_message(symbols))
            except RuntimeError:
                pass  # not connected; state already updated for next connect

    async def _subscribe(self, symbols: list[str], mode: int) -> None:
        if self.transport is None:
            await self.connect()
        self.transport.subscribe(symbols, mode)
        try:
            await self.transport.send(json.dumps(
                {"T": "SUB_L2", "L2LIST": sorted(symbols), "SUB_T": mode},
                separators=(",", ":"),
            ))
        except RuntimeError:
            pass  # not yet connected; run() will send restored subscriptions

    # -- message routing ----------------------------------------------------

    async def _on_raw_message(self, payload: dict) -> None:
        event = self.parse_message(payload)
        if event is None:
            return
        for handler in self._handlers.get(type(event), []):
            await handler(event)

    def parse_message(self, payload: dict):
        """Classify and parse a raw data-socket payload into a neutral event."""
        if not isinstance(payload, dict):
            return None
        message_type = str(payload.get("T") or payload.get("type") or "").lower()
        if message_type in ("cn", "connect", "sub_ack", "ful", "sub"):  # control frames
            return None
        symbol = payload.get("symbol")
        if not symbol:
            return None
        if "bids" in payload or ("ask" in payload and isinstance(payload.get("ask"), list)):
            return parse_depth(payload)
        if "open_price" in payload and "ltp" not in payload:
            return parse_bar(payload)
        if "last_traded_qty" in payload or "ltq" in payload:
            return parse_trade(payload)
        return parse_quote(payload)

    # -- REST requests --------------------------------------------------------

    async def snapshot(self, symbols: list[str] | str):
        symbols = [symbols] if isinstance(symbols, str) else symbols
        return await self.http.quotes(symbols)

    async def request_bars(
        self,
        symbol: str,
        *,
        resolution: str = "D",
        range_from: str | int | None = None,
        range_to: str | int | None = None,
    ) -> list[BarEvent]:
        payload = await self.http.history(
            symbol, resolution=resolution, range_from=range_from, range_to=range_to,
        )
        bars = []
        for candle in (payload or {}).get("candles", []):
            # Fyers candles: [epoch, open, high, low, close, volume]
            bars.append(BarEvent(
                symbol=symbol,
                open=float(candle[1]),
                high=float(candle[2]),
                low=float(candle[3]),
                close=float(candle[4]),
                volume=float(candle[5]),
                timestamp=int(candle[0]),
            ))
        return bars

    async def request_depth(self, symbol: str) -> DepthEvent:
        payload = await self.http.market_depth(symbol)
        data = (payload or {}).get("d", {}).get(symbol, {})
        return parse_depth({"symbol": symbol, **data})
