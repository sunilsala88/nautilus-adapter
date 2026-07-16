from nautilus_fyers.events import (
    normalize_order_type,
    normalize_side,
    normalize_status,
    order_dedupe_key,
    parse_bar,
    parse_depth,
    parse_order,
    parse_position,
    parse_quote,
    parse_trade,
)
from tests.conftest import load_fixture


def test_parse_quote():
    event = parse_quote({"symbol": "NSE:SBIN-EQ", "ltp": 800.5, "timestamp": 10})
    assert event.symbol == "NSE:SBIN-EQ"
    assert event.last == 800.5


def test_parse_quote_from_ws_fixture():
    event = parse_quote(load_fixture("ws_ltp_update.json"))
    assert event.symbol == "NSE:SBIN-EQ"
    assert event.bid == 800.4
    assert event.ask == 800.55
    assert event.last == 800.5
    assert event.bid_size == 1200
    assert event.volume == 12345678
    assert event.timestamp == 1721107800


def test_parse_trade_from_ws_fixture():
    event = parse_trade(load_fixture("ws_trade_update.json"))
    assert event.symbol == "NSE:SBIN-EQ"
    assert event.price == 800.5
    assert event.size == 25
    assert event.timestamp == 1721107801


def test_parse_depth_from_ws_fixture():
    event = parse_depth(load_fixture("ws_depth_update.json"))
    assert event.symbol == "NSE:SBIN-EQ"
    assert len(event.bids) == 2
    assert len(event.asks) == 2
    assert event.bids[0].price == 800.4
    assert event.bids[0].size == 1200
    assert event.bids[0].orders == 8
    assert event.asks[0].price == 800.55


def test_parse_bar():
    event = parse_bar({"symbol": "NSE:SBIN-EQ", "open_price": 796.9, "high_price": 803.1, "low_price": 794.25, "close_price": 800.45, "vol_traded_today": 100, "timestamp": 5})
    assert event.open == 796.9
    assert event.close == 800.45
    assert event.volume == 100


def test_parse_order():
    event = parse_order({"id": "abc", "status": "TRADED", "filledQty": 2})
    assert event.event_id == "abc"
    assert event.filled_qty == 2


def test_parse_order_from_ws_fixture_normalizes_codes():
    payload = load_fixture("ws_order_filled.json")["orders"]
    event = parse_order(payload)
    assert event.order_id == "808058117761"
    assert event.status == "TRADED"
    assert event.side == "BUY"
    assert event.order_type == "MARKET"
    assert event.filled_qty == 10
    assert event.average_price == 800.05
    assert event.client_order_id == "NAUTILUS-001"


def test_parse_order_accepts_raw_wire_field_names():
    # Raw order-socket frames use short names (map.json in fyers-apiv3)
    # before the SDK remaps them; the parser must handle both.
    payload = load_fixture("ws_order_wire_raw.json")["orders"]
    event = parse_order(payload)
    assert event.order_id == "808058117761"
    assert event.status == "TRADED"
    assert event.side == "BUY"
    assert event.order_type == "MARKET"
    assert event.filled_qty == 10
    assert event.average_price == 800.05
    assert event.client_order_id == "NAUTILUS-001"


def test_order_dedupe_key_distinguishes_lifecycle_transitions():
    accepted = parse_order({"id": "1", "status": 6, "filledQty": 0})
    partial = parse_order({"id": "1", "status": 6, "filledQty": 5})
    filled = parse_order({"id": "1", "status": 2, "filledQty": 10})
    keys = {order_dedupe_key(e) for e in (accepted, partial, filled)}
    assert len(keys) == 3


def test_parse_position_from_fixture():
    payload = load_fixture("ws_position_update.json")["positions"]
    event = parse_position(payload)
    assert event.symbol == "NSE:SBIN-EQ"
    assert event.net_qty == 10
    assert event.avg_price == 795.2
    assert event.unrealized_pnl == 52.5
    assert event.product_type == "INTRADAY"


def test_normalizers_handle_codes_and_strings():
    assert normalize_status(2) == "TRADED"
    assert normalize_status("5") == "REJECTED"
    assert normalize_status("Cancelled") == "CANCELLED"
    assert normalize_side(1) == "BUY"
    assert normalize_side(-1) == "SELL"
    assert normalize_side("-1") == "SELL"
    assert normalize_order_type(1) == "LIMIT"
    assert normalize_order_type(2) == "MARKET"
    assert normalize_order_type("4") == "STOP_LIMIT"
