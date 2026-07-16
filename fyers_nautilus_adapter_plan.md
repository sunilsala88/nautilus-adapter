# Fyers Broker Adapter for NautilusTrader — Implementation Plan

## Overview

This document outlines a phased plan to build a production-grade NautilusTrader adapter for
Fyers (Indian broker). The adapter bridges Fyers API v3 (REST + WebSocket) into NautilusTrader's
unified event-driven architecture, enabling backtesting and live trading on NSE/BSE instruments.

---

## Architecture Summary

NautilusTrader adapters follow a two-layer pattern:

```
Python Layer (strategy logic, config, orchestration)
        ↕
Rust Core (HTTP client, WebSocket client, parsing, performance)
```

For Fyers, the architecture will be:

```
FyersInstrumentProvider   →  loads NSE/BSE instruments via Fyers REST API
FyersLiveDataClient       →  subscribes to real-time quotes/trades via Data WebSocket
FyersLiveExecutionClient  →  places/cancels orders, tracks fills via Order WebSocket
```

---

## Phase 0 — Prerequisites & Setup

**Goal:** Understand Fyers API deeply before writing a single line of code.

### Tasks

1. **Get Fyers API credentials**
   - Register at [myapi.fyers.in](https://myapi.fyers.in)
   - Create an app to get `client_id` and `secret_key`
   - Enable paper trading (sandbox) if available

2. **Study Fyers API v3**
   - Auth flow: OAuth2 login → `auth_code` → `access_token` (valid 1 day)
   - REST endpoints: `/quotes`, `/market-depth`, `/orders`, `/positions`, `/holdings`, `/funds`
   - Data WebSocket: `wss://api.fyers.in/fw/v3/feed` — real-time LTP, depth, OHLCV
   - Order WebSocket: `wss://api.fyers.in/fw/v3/orders` — order/trade/position updates

3. **Study an existing NautilusTrader adapter**
   - Clone repo: `git clone https://github.com/nautechsystems/nautilus_trader`
   - Study `crates/adapters/binance/` and `nautilus_trader/adapters/binance/` as reference
   - Understand `InstrumentProvider`, `LiveDataClient`, `LiveExecutionClient` interfaces

4. **Set up Rust + Python dev environment**
   - Rust toolchain (stable), `maturin` for building Python bindings
   - Python 3.11+, NautilusTrader installed from source
   - `fyers-apiv3` Python SDK for reference (not used directly — we build native)

---

## Phase 1 — Instrument Provider

**Goal:** Load and normalize NSE/BSE instruments from Fyers into NautilusTrader `Instrument` objects.

### File: `nautilus_trader/adapters/fyers/providers.py`

```python
class FyersInstrumentProvider(InstrumentProvider):
    async def load_all_async(self, filters: dict | None = None) -> None: ...
    async def load_ids_async(self, instrument_ids, filters=None) -> None: ...
    async def load_async(self, instrument_id, filters=None) -> None: ...
```

### Key mapping

| Fyers Field       | NautilusTrader Type    | Notes                              |
|-------------------|------------------------|------------------------------------|
| `symbol` (NSE:RELIANCE-EQ) | `InstrumentId`  | Venue = FYERS                 |
| `segment` (CM/FO) | `AssetClass`           | CM→Equity, FO→Future/Option        |
| `lot_size`        | `Quantity`             | Important for F&O                  |
| `tick_size`       | `Price`                | INR precision                      |
| `expiry`          | `expiration`           | Options/Futures only               |
| `strike`          | `strike_price`         | Options only                       |
| `option_type` (CE/PE) | `OptionKind`       | Call / Put                         |

### Data source
- Fyers provides a daily symbol master CSV downloadable at:
  `https://public.fyers.in/sym_details/NSE_CM.csv` (and FO, BSE variants)
- Download, parse, convert to `Equity`, `Future`, `Option` Nautilus objects

### Deliverable
- `FyersInstrumentProvider` passes unit tests with real symbol master data
- Supports filtering by segment (CM, FO, BSE)

---

## Phase 2 — HTTP Client (Rust Core)

**Goal:** Build a raw + domain HTTP client in Rust for all Fyers REST endpoints needed.

### File structure
```
crates/adapters/fyers/src/
├── common/
│   ├── credential.rs     # API key + access token management
│   ├── urls.rs           # Base URLs, endpoint constants
│   ├── enums.rs          # Fyers-specific enums (OrderType, ProductType, etc.)
│   ├── models.rs         # Serde structs mirroring Fyers REST responses
│   ├── parse.rs          # Convert Fyers models → Nautilus domain types
│   └── error.rs          # FyersHttpError enum
├── http/
│   ├── client.rs         # FyersRawHttpClient + FyersHttpClient
│   ├── models.rs         # Request/response structs
│   └── parse.rs          # Response parsing
```

### Endpoints to implement

| Purpose              | Method | Fyers Endpoint              |
|----------------------|--------|-----------------------------|
| Get quotes           | GET    | `/data/quotes`              |
| Get market depth     | GET    | `/data/depth`               |
| Get historical OHLCV | GET    | `/data/history`             |
| Place order          | POST   | `/orders/sync`              |
| Modify order         | PUT    | `/orders/sync`              |
| Cancel order         | DELETE | `/orders/sync`              |
| Get order book       | GET    | `/orders`                   |
| Get positions        | GET    | `/positions`                |
| Get holdings         | GET    | `/holdings`                 |
| Get funds/margin     | GET    | `/funds`                    |
| Get trade book       | GET    | `/tradebook`                |

### Auth handling
- Fyers uses OAuth2: access token passed as `Authorization: Bearer <token>` header
- Token expires daily — implement `TokenManager` that refreshes before expiry
- Store credentials via `credential.rs` with env var support:
  `FYERS_CLIENT_ID`, `FYERS_SECRET_KEY`, `FYERS_ACCESS_TOKEN`

### Deliverable
- All endpoints return typed Rust structs
- Unit tests for every model deserialization using real fixture JSON from Fyers API

---

## Phase 3 — Data WebSocket Client (Rust Core)

**Goal:** Connect to Fyers Data WebSocket for real-time market data.

### File structure
```
crates/adapters/fyers/src/websocket/
├── client.rs        # FyersDataWsClient (outer) — lifecycle, subscriptions
├── handler.rs       # FyersDataWsFeedHandler (inner) — Tokio task, I/O
├── messages.rs      # FyersWsFrame and FyersWsMessage enums
├── parse.rs         # Binary/JSON frame parser → Nautilus QuoteTick, TradeTick, etc.
└── dispatch.rs      # Route parsed messages to data engine
```

### Fyers WebSocket details
- **URL:** `wss://api.fyers.in/fw/v3/feed`
- **Auth:** Send access token in initial connect message
- **Subscribe message format:**
  ```json
  {"T": "SUB_L2", "L2LIST": ["NSE:RELIANCE-EQ"], "SUB_T": 1}
  ```
- **Message modes:**
  - Lite Mode (LTP only) — `SUB_T: 1`
  - Quote Mode (OHLCV + depth) — `SUB_T: 2`
  - Full Mode (Level 2 depth) — `SUB_T: 3`
- **Message format:** Binary (protobuf-like) for market data

### Nautilus types to emit
| Fyers Event      | NautilusTrader Type  |
|------------------|----------------------|
| LTP update       | `QuoteTick`          |
| Trade tick       | `TradeTick`          |
| OHLCV candle     | `Bar`                |
| Market depth     | `OrderBookDeltas`    |
| Symbol status    | `InstrumentStatus`   |

### Deliverable
- WebSocket connects, authenticates, subscribes to symbols
- Emits correctly typed Nautilus events to the data engine
- Handles reconnect with subscription restore

---

## Phase 4 — Order WebSocket Client (Rust Core)

**Goal:** Receive real-time order, trade, and position updates from Fyers.

### File structure
```
crates/adapters/fyers/src/websocket_orders/
├── client.rs        # FyersOrderWsClient
├── handler.rs       # FyersOrderWsFeedHandler
├── messages.rs      # Order/trade/position update message types
├── parse.rs         # Convert Fyers order events → Nautilus execution events
└── dispatch.rs      # WsDispatchState for dedup, route to execution engine
```

### Fyers Order WebSocket details
- **URL:** `wss://api.fyers.in/fw/v3/orders`
- **Auth:** Same access token
- **Events received:**
  - Order updates (placed, modified, cancelled, rejected)
  - Trade updates (filled, partially filled)
  - Position updates

### Nautilus execution events to emit
| Fyers Event         | NautilusTrader Event     |
|---------------------|--------------------------|
| Order accepted      | `OrderAccepted`          |
| Order rejected      | `OrderRejected`          |
| Order filled        | `OrderFilled`            |
| Order partially filled | `OrderFilled` (partial) |
| Order cancelled     | `OrderCanceled`          |
| Order modified      | `OrderUpdated`           |

### Deliverable
- Real-time order lifecycle events emitted correctly
- Deduplication via `WsDispatchState` (no double-emit on reconnect)

---

## Phase 5 — Python Layer

**Goal:** Wire the Rust core into NautilusTrader's Python data and execution engines.

### Files

```
nautilus_trader/adapters/fyers/
├── __init__.py
├── config.py          # FyersDataClientConfig, FyersExecClientConfig
├── constants.py       # FYERS venue ID, segment codes
├── providers.py       # FyersInstrumentProvider (Phase 1)
├── data.py            # FyersLiveDataClient
├── execution.py       # FyersLiveExecutionClient
└── factories.py       # FyersLiveDataClientFactory, FyersExecClientFactory
```

### `config.py`
```python
@dataclass
class FyersDataClientConfig(LiveDataClientConfig):
    client_id: str = ""
    access_token: str = ""
    base_url_ws: str = "wss://api.fyers.in/fw/v3/feed"

@dataclass
class FyersExecClientConfig(LiveExecClientConfig):
    client_id: str = ""
    access_token: str = ""
    base_url_http: str = "https://api-t1.fyers.in/api/v3"
    base_url_ws: str = "wss://api.fyers.in/fw/v3/orders"
```

### `data.py` — `FyersLiveDataClient`
```python
class FyersLiveDataClient(LiveMarketDataClient):
    async def _connect(self) -> None: ...
    async def _disconnect(self) -> None: ...
    async def _subscribe_quote_ticks(self, instrument_id) -> None: ...
    async def _subscribe_trade_ticks(self, instrument_id) -> None: ...
    async def _subscribe_bars(self, bar_type) -> None: ...
    async def _subscribe_order_book_deltas(self, instrument_id) -> None: ...
    async def _request_bars(self, request) -> None: ...       # historical OHLCV
    async def _request_instrument(self, request) -> None: ... # single instrument
```

### `execution.py` — `FyersLiveExecutionClient`
```python
class FyersLiveExecutionClient(LiveExecutionClient):
    async def _connect(self) -> None: ...
    async def _disconnect(self) -> None: ...
    async def _submit_order(self, command) -> None: ...
    async def _modify_order(self, command) -> None: ...
    async def _cancel_order(self, command) -> None: ...
    async def _cancel_all_orders(self, command) -> None: ...
    async def generate_order_status_report(self, ...) -> OrderStatusReport: ...
    async def generate_order_status_reports(self, ...) -> list[OrderStatusReport]: ...
    async def generate_trade_reports(self, ...) -> list[TradeReport]: ...
    async def generate_position_status_reports(self, ...) -> list[PositionStatusReport]: ...
```

### Deliverable
- Full Python layer wired to Rust core via PyO3
- `factories.py` allows plug-and-play config in a NautilusTrader `TradingNode`

---

## Phase 6 — Testing

**Goal:** Comprehensive test coverage at unit, integration, and live levels.

### Unit Tests (Rust)
- Deserialize every Fyers REST response model from fixture JSON
- Round-trip: serialize request → deserialize response
- Parse functions: Fyers symbol → `InstrumentId`, Fyers price → `Price`, etc.
- Enum conversions: `BUY/SELL` → `OrderSide`, `LIMIT/MARKET` → `OrderType`
- Credential resolution from env vars

### Integration Tests (Rust + Python)
- Mock Axum HTTP server returns fixture responses → assert correct Nautilus types
- Mock WebSocket server sends fixture frames → assert `QuoteTick`, `TradeTick`, `OrderFilled`
- Reconnect scenario: disconnect mock server → reconnect → verify subscriptions restored
- Order lifecycle: submit → accept → fill → assert `OrderFilled` event

### Live Paper Tests
- Connect to Fyers with real credentials (paper/sandbox mode)
- Subscribe to NIFTY50 and RELIANCE-EQ quotes for 1 minute
- Place a limit order far from market → verify `OrderAccepted`
- Cancel order → verify `OrderCanceled`
- Check account state and positions reconcile correctly

### Test data
- All fixtures sourced from real Fyers API responses, stored under `test_data/`
- Naming: `http_get_quotes.json`, `ws_ltp_update.json`, `ws_order_filled.json`

---

## Phase 7 — Packaging & Documentation

**Goal:** Make the adapter easy to install and use.

### Package structure

```
nautilus_fyers/                  # Standalone PyPI package (optional)
├── nautilus_trader/
│   └── adapters/
│       └── fyers/
├── crates/
│   └── adapters/
│       └── fyers/
├── pyproject.toml
├── README.md
└── examples/
    ├── basic_data_subscription.py
    ├── live_trading_node.py
    └── backtest_with_fyers_data.py
```

### Example usage (target API)

```python
from nautilus_trader.live.node import TradingNode
from nautilus_trader.adapters.fyers.config import FyersDataClientConfig, FyersExecClientConfig
from nautilus_trader.adapters.fyers.factories import FyersLiveDataClientFactory, FyersExecClientFactory

config = TradingNodeConfig(
    trader_id="FYERS-TRADER-001",
    data_clients={
        "FYERS": FyersDataClientConfig(
            client_id="YOUR_CLIENT_ID",
            access_token="YOUR_ACCESS_TOKEN",
        )
    },
    exec_clients={
        "FYERS": FyersExecClientConfig(
            client_id="YOUR_CLIENT_ID",
            access_token="YOUR_ACCESS_TOKEN",
        )
    },
)

node = TradingNode(config=config)
node.add_data_client_factory("FYERS", FyersLiveDataClientFactory)
node.add_exec_client_factory("FYERS", FyersExecClientFactory)
node.build()
node.run()
```

---

## Phase 8 — Known Challenges & Mitigations

| Challenge | Mitigation |
|-----------|------------|
| Fyers access token expires daily | Build `TokenManager` that auto-refreshes via stored refresh flow |
| Binary WebSocket frames (non-JSON) | Reverse-engineer frame structure from `fyers-apiv3` SDK source code |
| NSE symbol format (`NSE:RELIANCE-EQ`) differs from Nautilus convention | Build bidirectional `FyersSymbol ↔ InstrumentId` converter in `symbol.rs` |
| No paper trading sandbox | Use limit orders far from market; test in off-market hours |
| Rate limits (Fyers: 10 req/sec REST) | Implement `RetryManager` with token-bucket rate limiting |
| F&O contract expiry handling | Refresh instrument provider daily to pick up new contracts |

---

## Timeline Estimate

| Phase | Effort |
|-------|--------|
| 0 — Prerequisites | 1–2 days |
| 1 — Instrument Provider | 2–3 days |
| 2 — HTTP Client (Rust) | 3–5 days |
| 3 — Data WebSocket (Rust) | 4–6 days |
| 4 — Order WebSocket (Rust) | 3–5 days |
| 5 — Python Layer | 2–3 days |
| 6 — Testing | 4–6 days |
| 7 — Packaging & Docs | 1–2 days |
| **Total** | **~4–6 weeks** |

---

## Key References

- NautilusTrader adapter guide: https://nautilustrader.io/docs/latest/developer_guide/adapters/
- NautilusTrader Binance adapter (reference): `crates/adapters/binance/` in repo
- Fyers API v3 docs: https://myapi.fyers.in
- Fyers WebSocket KB: https://support.fyers.in/portal/en/kb/fyers-api-integrations/fyers-api/api-v3/websocket
- Fyers Python SDK (for frame format reference): https://pypi.org/project/fyers-apiv3/
- Symbol master files: https://public.fyers.in/sym_details/
