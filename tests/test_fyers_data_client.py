import asyncio
import json

from nautilus_fyers.config import FyersDataClientConfig
from nautilus_fyers.constants import MODE_FULL, MODE_QUOTE
from nautilus_fyers.data import FyersLiveDataClient
from nautilus_fyers.events import BarEvent, DepthEvent, QuoteEvent, TradeEvent
from nautilus_fyers.http import FyersHttpClient
from nautilus_fyers.transport import FyersWebSocketTransport
from tests.conftest import FakeConnector, FakeHttpTransport, load_fixture


def make_client(sessions=None, responses=None):
    config = FyersDataClientConfig(client_id="ABCD1234-100", access_token="tok")
    http_transport = FakeHttpTransport(responses or {})
    http = FyersHttpClient(config, transport=http_transport)
    connector = FakeConnector(sessions or [])
    ws = FyersWebSocketTransport("wss://test", "tok", connector=connector, retry_seconds=0.01)
    client = FyersLiveDataClient(http, config=config, transport=ws)
    return client, connector, http_transport


def test_parse_message_classification():
    client, *_ = make_client()
    assert isinstance(client.parse_message(load_fixture("ws_ltp_update.json")), QuoteEvent)
    assert isinstance(client.parse_message(load_fixture("ws_trade_update.json")), TradeEvent)
    assert isinstance(client.parse_message(load_fixture("ws_depth_update.json")), DepthEvent)
    assert client.parse_message({"T": "cn", "code": 200}) is None
    assert client.parse_message({"no_symbol": True}) is None


async def test_streaming_quote_reaches_registered_handler():
    client, connector, _ = make_client(sessions=[[load_fixture("ws_ltp_update.json")]])
    received = []

    async def handler(event):
        received.append(event)
        await client.disconnect()

    client.on(QuoteEvent, handler)
    await client.subscribe_quotes(["NSE:SBIN-EQ"])
    await client.connect()
    for _ in range(100):
        if received:
            break
        await asyncio.sleep(0.01)

    assert received and received[0].last == 800.5
    subscribed = [json.loads(m) for m in connector.sockets[0].sent]
    assert {"T": "SUB_L2", "L2LIST": ["NSE:SBIN-EQ"], "SUB_T": MODE_QUOTE} in subscribed


async def test_subscribe_depth_uses_full_mode():
    client, connector, _ = make_client(sessions=[[]])
    await client.subscribe_depth(["NSE:SBIN-EQ"])
    assert client.transport.state.modes["NSE:SBIN-EQ"] == MODE_FULL


async def test_request_bars_parses_candles():
    client, _, _ = make_client(responses={("GET", "/data/history"): load_fixture("http_get_history.json")})
    bars = await client.request_bars("NSE:SBIN-EQ", resolution="D")
    assert len(bars) == 2
    assert isinstance(bars[0], BarEvent)
    assert bars[0].open == 796.9
    assert bars[0].timestamp == 1721016000
    assert bars[1].close == 804.3


async def test_request_depth_parses_rest_payload():
    client, _, _ = make_client(responses={("GET", "/data/depth"): load_fixture("http_get_depth.json")})
    depth = await client.request_depth("NSE:SBIN-EQ")
    assert depth.symbol == "NSE:SBIN-EQ"
    assert depth.bids[0].price == 800.4
    assert depth.asks[1].size == 800


async def test_snapshot_fetches_quotes(load=None):
    client, _, http_transport = make_client(responses={("GET", "/data/quotes"): load_fixture("http_get_quotes.json")})
    payload = await client.snapshot("NSE:SBIN-EQ")
    assert payload["d"][0]["n"] == "NSE:SBIN-EQ"
    assert "symbols=NSE%3ASBIN-EQ" in http_transport.requests[0]["query"]
