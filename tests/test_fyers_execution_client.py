import asyncio

from nautilus_fyers.config import FyersExecClientConfig
from nautilus_fyers.events import OrderEvent, PositionEvent
from nautilus_fyers.execution import FyersLiveExecutionClient
from nautilus_fyers.http import FyersHttpClient
from nautilus_fyers.transport import FyersOrderSocketTransport
from tests.conftest import FakeConnector, FakeHttpTransport, load_fixture


def make_client(sessions=None, responses=None):
    config = FyersExecClientConfig(client_id="ABCD1234-100", access_token="tok")
    http_transport = FakeHttpTransport(responses or {})
    http = FyersHttpClient(config, transport=http_transport)
    connector = FakeConnector(sessions or [])
    ws = FyersOrderSocketTransport("wss://orders", "tok", connector=connector, retry_seconds=0.01)
    client = FyersLiveExecutionClient(http, config=config, transport=ws)
    return client, connector, http_transport


async def test_submit_order_builds_fyers_body():
    client, _, http_transport = make_client(responses={("POST", "/api/v3/orders/sync"): load_fixture("http_place_order.json")})
    payload = await client.submit_order(
        "NSE:SBIN-EQ", "BUY", 10,
        order_type="LIMIT", limit_price=795.0, client_order_id="NAUTILUS-001",
    )
    assert payload["id"] == "808058117761"
    body = http_transport.requests[0]["body"]
    assert body["symbol"] == "NSE:SBIN-EQ"
    assert body["qty"] == 10
    assert body["side"] == 1
    assert body["type"] == 1  # LIMIT
    assert body["limitPrice"] == 795.0
    assert body["productType"] == "INTRADAY"
    assert body["orderTag"] == "NAUTILUS-001"


async def test_modify_and_cancel_order_bodies():
    client, _, http_transport = make_client()
    await client.modify_order("808058117761", qty=5, limit_price=790.0)
    await client.cancel_order("808058117761")
    modify, cancel = http_transport.requests
    assert modify["method"] == "PATCH"
    assert modify["body"] == {"id": "808058117761", "qty": 5, "limitPrice": 790.0}
    assert cancel["method"] == "DELETE"
    assert cancel["body"] == {"id": "808058117761"}


async def test_cancel_all_orders_cancels_only_pending():
    client, _, http_transport = make_client(responses={("GET", "/api/v3/orders"): load_fixture("http_get_orders.json")})
    await client.cancel_all_orders()
    cancels = [r for r in http_transport.requests if r["method"] == "DELETE"]
    assert len(cancels) == 1
    assert cancels[0]["body"] == {"id": "808058117762"}  # only the PENDING order


async def test_order_status_reports_from_order_book():
    client, _, _ = make_client(responses={("GET", "/api/v3/orders"): load_fixture("http_get_orders.json")})
    reports = await client.generate_order_status_reports()
    assert len(reports) == 2
    filled, pending = reports
    assert filled.status == "TRADED"
    assert filled.side == "BUY"
    assert filled.filled_qty == 10
    assert pending.status == "PENDING"
    assert pending.order_type == "LIMIT"
    assert pending.limit_price == 3050.0


async def test_position_status_reports():
    client, _, _ = make_client(responses={("GET", "/api/v3/positions"): load_fixture("http_get_positions.json")})
    reports = await client.generate_position_status_reports()
    assert len(reports) == 1
    assert reports[0].symbol == "NSE:SBIN-EQ"
    assert reports[0].net_qty == 10


async def test_reconcile_gathers_orders_positions_trades():
    client, _, _ = make_client(responses={
        ("GET", "/api/v3/orders"): load_fixture("http_get_orders.json"),
        ("GET", "/api/v3/positions"): load_fixture("http_get_positions.json"),
        ("GET", "/api/v3/tradebook"): load_fixture("http_get_tradebook.json"),
    })
    state = await client.reconcile()
    assert len(state["orders"]) == 2
    assert len(state["positions"]) == 1
    assert len(state["trades"]) == 1


async def test_order_socket_events_are_routed_and_deduplicated():
    fill = load_fixture("ws_order_filled.json")
    position = load_fixture("ws_position_update.json")
    # The same fill is replayed (as happens after reconnect) and must be suppressed.
    client, _, _ = make_client(sessions=[[fill, fill, position]])
    orders, positions = [], []

    async def on_order(event: OrderEvent):
        orders.append(event)

    async def on_position(event: PositionEvent):
        positions.append(event)
        await client.disconnect()

    client.on_order_event(on_order)
    client.on_position_event(on_position)
    await client.connect()
    for _ in range(100):
        if positions:
            break
        await asyncio.sleep(0.01)

    assert len(orders) == 1
    assert orders[0].status == "TRADED"
    assert len(positions) == 1
    assert positions[0].net_qty == 10
