# nautilus-fyers

A [NautilusTrader](https://nautilustrader.io)-style adapter for **Fyers** (Indian broker, API v3),
bridging Fyers REST + WebSocket APIs for live market data and execution on NSE/BSE instruments.

Built following the phased plan in [fyers_nautilus_adapter_plan.md](fyers_nautilus_adapter_plan.md).

## Architecture

```
Python layer  nautilus_fyers/   framework-neutral clients, config, auth
Rust core     crates/adapters/fyers/            wire models, enums, parsing, protocol state
```

The Python layer is fully functional standalone (stdlib only; `websockets` needed for live
streaming). The Rust crate mirrors the NautilusTrader adapter crate layout (models/enums/parse
per module, no async runtime dependency) so it can later be vendored into the
`nautilus_trader` workspace and bound via PyO3.

| Component | Module | Status |
|---|---|---|
| Instrument provider (symbol master, positional + header CSV) | `providers.py` | ✅ tested |
| OAuth2 auth flow + daily token refresh | `auth.py` | ✅ tested |
| REST client (quotes, depth, history, orders, positions, holdings, funds, tradebook) | `http.py` | ✅ tested |
| Rate limiting (token bucket, 10 req/s) + retries with backoff | `http.py` | ✅ tested |
| Data socket (lite/quote/full-depth modes, reconnect + subscription restore) | `transport.py`, `ws.py`, `data.py` | ✅ tested |
| Order socket (order/trade/position updates, replay dedup) | `transport.py`, `execution.py` | ✅ tested |
| Order lifecycle (submit/modify/cancel/cancel-all) + reconciliation reports | `execution.py` | ✅ tested |
| Nautilus object conversion | `integration.py` | ⚠️ partial (Equity only; needs NautilusTrader installed) |
| Rust core (models, enums, parse, protocol state) | `crates/adapters/fyers` | ✅ tested |

## Quick start

### 1. Get an access token (daily)

```bash
export FYERS_CLIENT_ID="ABCD1234-100"
export FYERS_SECRET_KEY="..."
python examples/generate_access_token.py
export FYERS_ACCESS_TOKEN="<printed token>"
```

### 2. Stream live quotes

```bash
pip install websockets
python examples/basic_data_subscription.py
```

```python
from nautilus_fyers import FyersDataClientConfig, QuoteEvent, create_data_client

client = create_data_client(FyersDataClientConfig.from_env())
client.on(QuoteEvent, my_async_handler)
await client.subscribe_quotes(["NSE:RELIANCE-EQ"])
await client.connect()
```

### 3. Trade

```python
from nautilus_fyers import FyersExecClientConfig, create_execution_client

exec_client = create_execution_client(FyersExecClientConfig.from_env())
await exec_client.connect()   # order socket: real-time order/trade/position updates
response = await exec_client.submit_order(
    "NSE:SBIN-EQ", "BUY", 1, order_type="LIMIT", limit_price=795.0,
)
await exec_client.cancel_order(response["id"])
state = await exec_client.reconcile()  # orders + positions + trades
```

See [examples/](examples/) for complete scripts, including a safe live order-lifecycle
test that uses a far-from-market limit order (Fyers has no paper-trading sandbox).

### 4. Load instruments

```python
from nautilus_fyers import FyersInstrumentProvider

provider = FyersInstrumentProvider()
await provider.load_all_async({"segment": ["CM", "FO"]})  # downloads the daily symbol master
instrument = provider.get("NSE:RELIANCE-EQ.FYERS")
```

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest                      # Python tests
cargo test --manifest-path crates/adapters/fyers/Cargo.toml   # Rust tests
```

All test fixtures live under [test_data/](test_data/) and mirror real Fyers API payload shapes
(`http_*.json` for REST, `ws_*.json` for WebSocket frames, plus a positional symbol-master CSV).

## Implementation notes & deviations from the plan

- **Authorization header**: Fyers v3 expects `Authorization: <client_id>:<access_token>`,
  not `Bearer <token>` as sketched in the plan. `FyersConfig.authorization()` builds the
  correct form.
- **Modify order** uses HTTP `PATCH` (matching the official `fyers-apiv3` SDK), not `PUT`.
- **Endpoint paths**: trading endpoints live under `/api/v3/...` and market data under
  `/data/...` on `api-t1.fyers.in`; the plan's single `/orders`, `/data/quotes` paths were
  normalized accordingly.
- **WebSocket protocol** (verified against the official `fyers-apiv3` SDK source): auth
  travels on the websocket *handshake* as an `authorization: <client_id>:<token>` header —
  there is no JSON "CONNECT" frame. The order socket is `wss://socket.fyers.in/trade/v3`
  (JSON), the data socket is `wss://socket.fyers.in/hsm/v1-5/prod` (binary "HSM" protocol
  that first requires symbol→HSM-token conversion via `/data/symbol-token`), and keepalive
  is a literal `"ping"` text frame. Raw order-socket frames use short field names
  (`qty_filled`, `price_limit`, `tran_side`, ...) which the event parsers accept alongside
  the mapped names.
- **Binary data frames**: the HSM binary codec (and the protobuf tick-by-tick socket at
  `rtsocket-api.fyers.in`) is not implemented yet — live *market data* streaming will
  connect but deliver no ticks until then; REST snapshots and historical bars work. The
  order socket is JSON and fully supported.
- **Native Nautilus objects**: NautilusTrader is treated as an optional dependency. The
  adapter emits neutral event dataclasses (`QuoteEvent`, `OrderEvent`, ...) that map 1:1 to
  Nautilus types (`QuoteTick`, `OrderFilled`, ...); the conversion layer in `integration.py`
  is wired for `Equity` and raises informative errors elsewhere.
- **Rust core**: the crate contains the domain layer (models, enums, parsing, subscription
  and dedup state) with fixture-driven unit tests, but no HTTP/WebSocket I/O runtime — that
  arrives when the crate is vendored into the NautilusTrader workspace where
  `nautilus-network` provides the clients.

## Symbol format

Fyers symbols look like `NSE:RELIANCE-EQ`, `NSE:NIFTY25JUL25000CE`, `BSE:HDFCBANK-A`.
Instrument ids append the venue: `NSE:RELIANCE-EQ.FYERS`.

## Rate limits & tokens

- REST: ~10 requests/second (enforced client-side by a token bucket).
- Access tokens expire daily (~6 AM IST). Use `TokenManager` with a refresh callback, or
  re-run `examples/generate_access_token.py`. Refresh tokens last ~15 days.
