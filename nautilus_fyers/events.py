"""Conversion of normalized Fyers payloads into adapter-neutral events.

These dataclasses are deliberately framework-neutral: the Nautilus wiring in
``integration.py`` maps them onto ``QuoteTick`` / ``TradeTick`` / execution
events, while tests and standalone use work without Nautilus installed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .constants import ORDER_STATUS_CODES, ORDER_TYPE_CODES, SIDE_CODES


@dataclass(frozen=True)
class QuoteEvent:
    symbol: str
    bid: float | None
    ask: float | None
    last: float | None
    timestamp: int | None
    bid_size: float | None = None
    ask_size: float | None = None
    volume: int | None = None


@dataclass(frozen=True)
class TradeEvent:
    symbol: str
    price: float
    size: float
    timestamp: int | None


@dataclass(frozen=True)
class BarEvent:
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    timestamp: int | None


@dataclass(frozen=True)
class DepthLevel:
    price: float
    size: float
    orders: int | None = None


@dataclass(frozen=True)
class DepthEvent:
    symbol: str
    bids: tuple[DepthLevel, ...] = field(default=())
    asks: tuple[DepthLevel, ...] = field(default=())
    timestamp: int | None = None


@dataclass(frozen=True)
class OrderEvent:
    event_id: str
    order_id: str
    status: str
    symbol: str | None
    filled_qty: float | None
    average_price: float | None
    side: str | None = None
    order_type: str | None = None
    quantity: float | None = None
    limit_price: float | None = None
    stop_price: float | None = None
    client_order_id: str | None = None
    reason: str | None = None
    timestamp: int | None = None


@dataclass(frozen=True)
class PositionEvent:
    symbol: str
    net_qty: float
    avg_price: float | None
    realized_pnl: float | None
    unrealized_pnl: float | None
    product_type: str | None = None


def _get(payload: dict, *keys, default=None):
    for key in keys:
        if key in payload and payload[key] is not None:
            return payload[key]
    return default


def normalize_status(value) -> str:
    if isinstance(value, int) or (isinstance(value, str) and value.isdigit()):
        return ORDER_STATUS_CODES.get(int(value), "UNKNOWN")
    return str(value or "UNKNOWN").upper()


def normalize_side(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, int) or (isinstance(value, str) and value.lstrip("-").isdigit()):
        return SIDE_CODES.get(int(value))
    return str(value).upper()


def normalize_order_type(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, int) or (isinstance(value, str) and value.isdigit()):
        return ORDER_TYPE_CODES.get(int(value))
    return str(value).upper()


def parse_quote(payload: dict) -> QuoteEvent:
    return QuoteEvent(
        symbol=str(_get(payload, "symbol", default="")),
        bid=_get(payload, "bid_price", "bid", "bidPrice"),
        ask=_get(payload, "ask_price", "ask", "askPrice"),
        last=_get(payload, "ltp", "last_price", "lp"),
        timestamp=_get(payload, "timestamp", "last_traded_time", "exch_feed_time", "tt"),
        bid_size=_get(payload, "bid_size", "bidQty"),
        ask_size=_get(payload, "ask_size", "askQty"),
        volume=_get(payload, "vol_traded_today", "volume"),
    )


def parse_trade(payload: dict) -> TradeEvent:
    return TradeEvent(
        symbol=str(_get(payload, "symbol", default="")),
        price=float(_get(payload, "ltp", "last_price", "price", default=0.0)),
        size=float(_get(payload, "last_traded_qty", "ltq", "qty", default=0.0)),
        timestamp=_get(payload, "last_traded_time", "timestamp", "tt"),
    )


def parse_bar(payload: dict) -> BarEvent:
    return BarEvent(
        symbol=str(_get(payload, "symbol", default="")),
        open=float(_get(payload, "open_price", "open", "o", default=0.0)),
        high=float(_get(payload, "high_price", "high", "h", default=0.0)),
        low=float(_get(payload, "low_price", "low", "l", default=0.0)),
        close=float(_get(payload, "close_price", "close", "c", "ltp", default=0.0)),
        volume=float(_get(payload, "vol_traded_today", "volume", "v", default=0.0)),
        timestamp=_get(payload, "timestamp", "t", "tt"),
    )


def parse_depth(payload: dict) -> DepthEvent:
    def levels(entries) -> tuple[DepthLevel, ...]:
        result = []
        for entry in entries or []:
            result.append(DepthLevel(
                price=float(_get(entry, "price", "p", default=0.0)),
                size=float(_get(entry, "volume", "qty", "v", default=0.0)),
                orders=_get(entry, "ord", "num_orders", "o"),
            ))
        return tuple(result)

    return DepthEvent(
        symbol=str(_get(payload, "symbol", default="")),
        bids=levels(_get(payload, "bids", "bid", default=[])),
        asks=levels(_get(payload, "ask", "asks", default=[])),
        timestamp=_get(payload, "timestamp", "tt"),
    )


def parse_order(payload: dict) -> OrderEvent:
    # Key aliases cover the REST order book, the SDK-mapped names, and the raw
    # order-socket wire names from fyers-apiv3's map.json (qty_filled,
    # price_limit, tran_side, ...).
    order_id = str(_get(payload, "id", "order_id", "orderNumber", default=""))
    status = normalize_status(_get(payload, "status", "org_ord_status"))
    filled = _get(payload, "filledQty", "filled_qty", "qty_filled", "tradedQty", "qty_traded")
    return OrderEvent(
        event_id=str(_get(payload, "event_id", default="") or order_id),
        order_id=order_id,
        status=status,
        symbol=_get(payload, "symbol"),
        filled_qty=filled,
        average_price=_get(payload, "avgPrice", "avg_price", "tradedPrice", "price_traded", "tradePrice"),
        side=normalize_side(_get(payload, "side", "tran_side")),
        order_type=normalize_order_type(_get(payload, "type", "ord_type")),
        quantity=_get(payload, "qty", "quantity"),
        limit_price=_get(payload, "limitPrice", "limit_price", "price_limit"),
        stop_price=_get(payload, "stopPrice", "stop_price", "price_stop"),
        client_order_id=_get(payload, "orderTag", "client_order_id", "ordertag"),
        reason=_get(payload, "message", "reason", "oms_msg"),
        timestamp=_get(payload, "orderDateTime", "timestamp", "time_oms"),
    )


def order_dedupe_key(event: OrderEvent) -> str:
    """Key identifying a unique order lifecycle transition (for replay dedup)."""
    return f"{event.order_id}:{event.status}:{event.filled_qty or 0}"


def parse_position(payload: dict) -> PositionEvent:
    return PositionEvent(
        symbol=str(_get(payload, "symbol", default="")),
        net_qty=float(_get(payload, "netQty", "net_qty", default=0.0)),
        avg_price=_get(payload, "netAvg", "net_avg", "avg_price", "avgPrice"),
        realized_pnl=_get(payload, "realized_profit", "realizedPnl", "pl_realized"),
        unrealized_pnl=_get(payload, "unrealized_profit", "unrealizedPnl", "pl_unrealized"),
        product_type=_get(payload, "productType", "product_type"),
    )
