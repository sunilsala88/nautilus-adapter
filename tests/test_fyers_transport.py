import asyncio
import json

import pytest

from nautilus_fyers.constants import MODE_QUOTE
from nautilus_fyers.transport import (
    FyersOrderSocketTransport,
    FyersWebSocketTransport,
)
from tests.conftest import FakeConnector


async def _run_until(transport, connector, expected_messages: int, timeout: float = 2.0):
    received = []

    async def on_message(payload):
        received.append(payload)
        if len(received) >= expected_messages:
            transport.stop()

    await asyncio.wait_for(transport.run(on_message), timeout=timeout)
    return received


async def test_connect_authenticates_via_handshake_header_and_subscribes():
    connector = FakeConnector([[{"symbol": "NSE:SBIN-EQ", "ltp": 800.5}]])
    transport = FyersWebSocketTransport("wss://test", "ID-100:tok", connector=connector, retry_seconds=0.01)
    transport.subscribe(["NSE:SBIN-EQ"], MODE_QUOTE)

    received = await _run_until(transport, connector, expected_messages=1)

    assert received == [{"symbol": "NSE:SBIN-EQ", "ltp": 800.5}]
    # Auth travels on the websocket handshake, per the official SDK.
    assert connector.headers[0] == {"authorization": "ID-100:tok"}
    sent = [json.loads(m) for m in connector.sockets[0].sent]
    assert sent[0] == {"T": "SUB_L2", "L2LIST": ["NSE:SBIN-EQ"], "SUB_T": MODE_QUOTE}


async def test_reconnect_restores_subscriptions():
    connector = FakeConnector([
        [{"symbol": "NSE:SBIN-EQ", "ltp": 1.0}],  # first session then disconnect
        [{"symbol": "NSE:SBIN-EQ", "ltp": 2.0}],  # second session
    ])
    transport = FyersWebSocketTransport("wss://test", "tok", connector=connector, retry_seconds=0.01)
    transport.subscribe(["NSE:SBIN-EQ"])

    received = await _run_until(transport, connector, expected_messages=2)

    assert [m["ltp"] for m in received] == [1.0, 2.0]
    assert len(connector.sockets) == 2
    restored = [json.loads(m) for m in connector.sockets[1].sent]
    assert {"T": "SUB_L2", "L2LIST": ["NSE:SBIN-EQ"], "SUB_T": 1} in restored


async def test_undecodable_binary_frames_and_pong_text_are_skipped():
    connector = FakeConnector([[b"\x01\x02\xff", "pong", {"symbol": "NSE:SBIN-EQ", "ltp": 3.0}]])
    transport = FyersWebSocketTransport("wss://test", "tok", connector=connector, retry_seconds=0.01)

    received = await _run_until(transport, connector, expected_messages=1)

    assert received == [{"symbol": "NSE:SBIN-EQ", "ltp": 3.0}]


async def test_order_socket_subscribes_to_topics():
    connector = FakeConnector([[{"orders": {"id": "1", "status": 2}}]])
    transport = FyersOrderSocketTransport("wss://orders", "ID-100:tok", connector=connector, retry_seconds=0.01)

    received = await _run_until(transport, connector, expected_messages=1)

    assert received[0]["orders"]["id"] == "1"
    assert connector.headers[0] == {"authorization": "ID-100:tok"}
    sent = [json.loads(m) for m in connector.sockets[0].sent]
    assert sent[0] == {"T": "SUB_ORD", "SLIST": ["OnOrders", "OnTrades", "OnPositions"], "SUB_T": 1}


async def test_send_raises_when_not_connected():
    transport = FyersWebSocketTransport("wss://test", "tok", connector=FakeConnector([]))
    with pytest.raises(RuntimeError):
        await transport.send("{}")
