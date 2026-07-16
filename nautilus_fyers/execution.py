"""Live execution client: order lifecycle over REST, updates over WebSocket.

Order/trade/position updates stream from the Fyers order socket; commands go
through the REST endpoints.  Duplicate lifecycle events replayed after a
reconnect are suppressed with :class:`EventDeduplicator`.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping

from .config import FyersExecClientConfig
from .constants import ORDER_TYPE_TO_CODE, SIDE_TO_CODE
from .events import OrderEvent, PositionEvent, order_dedupe_key, parse_order, parse_position
from .http import FyersHttpClient
from .transport import FyersOrderSocketTransport
from .ws import EventDeduplicator

OrderHandler = Callable[[OrderEvent], Awaitable[None]]
PositionHandler = Callable[[PositionEvent], Awaitable[None]]


class FyersLiveExecutionClient:
    def __init__(
        self,
        http: FyersHttpClient,
        *,
        config: FyersExecClientConfig | None = None,
        transport: FyersOrderSocketTransport | None = None,
    ):
        self.http = http
        self.config = config or http.config
        self.transport = transport
        self._dedupe = EventDeduplicator()
        self._order_handlers: list[OrderHandler] = []
        self._position_handlers: list[PositionHandler] = []
        self._task: asyncio.Task | None = None

    # -- lifecycle --------------------------------------------------------

    async def connect(self) -> None:
        if self.transport is None:
            self.transport = FyersOrderSocketTransport(
                url=getattr(self.config, "base_url_order_ws", ""),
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

    def on_order_event(self, handler: OrderHandler) -> None:
        self._order_handlers.append(handler)

    def on_position_event(self, handler: PositionHandler) -> None:
        self._position_handlers.append(handler)

    # -- commands -----------------------------------------------------------

    async def submit_order(
        self,
        symbol: str,
        side: str,
        qty: float,
        *,
        order_type: str = "MARKET",
        limit_price: float = 0.0,
        stop_price: float = 0.0,
        product_type: str | None = None,
        validity: str = "DAY",
        client_order_id: str | None = None,
        **extra,
    ):
        body = {
            "symbol": symbol,
            "qty": qty,
            "type": ORDER_TYPE_TO_CODE.get(order_type.upper(), 2),
            "side": SIDE_TO_CODE[side.upper()],
            "productType": product_type or getattr(self.config, "default_product_type", "INTRADAY"),
            "limitPrice": limit_price,
            "stopPrice": stop_price,
            "validity": validity,
            "disclosedQty": 0,
            "offlineOrder": False,
            **extra,
        }
        if client_order_id:
            body["orderTag"] = client_order_id
        return await self.http.place_order(body)

    async def submit_order_raw(self, order: Mapping) -> dict:
        return await self.http.place_order(order)

    async def modify_order(
        self,
        order_id: str,
        *,
        qty: float | None = None,
        limit_price: float | None = None,
        stop_price: float | None = None,
        order_type: str | None = None,
    ):
        body: dict = {"id": order_id}
        if qty is not None:
            body["qty"] = qty
        if limit_price is not None:
            body["limitPrice"] = limit_price
        if stop_price is not None:
            body["stopPrice"] = stop_price
        if order_type is not None:
            body["type"] = ORDER_TYPE_TO_CODE.get(order_type.upper(), 2)
        return await self.http.modify_order(body)

    async def cancel_order(self, order_id: str):
        return await self.http.cancel_order(order_id)

    async def cancel_all_orders(self) -> list[dict]:
        payload = await self.http.orders()
        results = []
        for order in (payload or {}).get("orderBook", []):
            if int(order.get("status", 0)) == 6:  # PENDING
                results.append(await self.http.cancel_order(str(order["id"])))
        return results

    # -- reports (reconciliation) ---------------------------------------------

    async def generate_order_status_reports(self) -> list[OrderEvent]:
        payload = await self.http.orders()
        return [parse_order(order) for order in (payload or {}).get("orderBook", [])]

    async def generate_order_status_report(self, order_id: str) -> OrderEvent | None:
        payload = await self.http.orders(order_id)
        orders = (payload or {}).get("orderBook", [])
        return parse_order(orders[0]) if orders else None

    async def generate_trade_reports(self) -> list[OrderEvent]:
        payload = await self.http.tradebook()
        return [parse_order(trade) for trade in (payload or {}).get("tradeBook", [])]

    async def generate_position_status_reports(self) -> list[PositionEvent]:
        payload = await self.http.positions()
        return [parse_position(pos) for pos in (payload or {}).get("netPositions", [])]

    async def reconcile(self) -> dict:
        return {
            "orders": await self.generate_order_status_reports(),
            "positions": await self.generate_position_status_reports(),
            "trades": await self.generate_trade_reports(),
        }

    # -- message routing --------------------------------------------------------

    async def _on_raw_message(self, payload: dict) -> None:
        event = self.parse_message(payload)
        if event is None:
            return
        if isinstance(event, OrderEvent):
            if not self._dedupe.accept(order_dedupe_key(event)):
                return
            for handler in self._order_handlers:
                await handler(event)
        elif isinstance(event, PositionEvent):
            for handler in self._position_handlers:
                await handler(event)

    @staticmethod
    def parse_message(payload: dict):
        """Classify and parse a raw order-socket payload into a neutral event."""
        if not isinstance(payload, dict):
            return None
        if "orders" in payload:
            return parse_order(payload["orders"])
        if "trades" in payload:
            return parse_order(payload["trades"])
        if "positions" in payload:
            return parse_position(payload["positions"])
        if "netQty" in payload:
            return parse_position(payload)
        if "id" in payload or "order_id" in payload or "status" in payload:
            return parse_order(payload)
        return None
