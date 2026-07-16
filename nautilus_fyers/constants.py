"""Constants used by the Fyers adapter."""

FYERS = "FYERS"

REST_BASE_URL = "https://api-t1.fyers.in"
# WebSocket URLs verified against the official fyers-apiv3 SDK (v3.1.x):
DATA_WS_URL = "wss://socket.fyers.in/hsm/v1-5/prod"      # binary HSM protocol
ORDER_WS_URL = "wss://socket.fyers.in/trade/v3"           # JSON order/trade/position updates
TBT_WS_URL = "wss://rtsocket-api.fyers.in/versova"        # protobuf tick-by-tick depth
SYMBOL_TOKEN_URL = "https://api-t1.fyers.in/data/symbol-token"  # symbol -> HSM token
SYMBOL_MASTER_BASE_URL = "https://public.fyers.in/sym_details"

SUPPORTED_SEGMENTS = frozenset({"CM", "FO", "BSE"})
SEGMENT_ALIASES = {"NSE_CM": "CM", "NSE_FO": "FO", "BSE_CM": "BSE"}

# Data WebSocket subscription modes (SUB_T values)
MODE_LITE = 1   # LTP only
MODE_QUOTE = 2  # OHLCV + top-of-book
MODE_FULL = 3   # Level-2 market depth

# Fyers numeric order-status codes (order book / order socket payloads)
ORDER_STATUS_CODES = {
    1: "CANCELLED",
    2: "TRADED",
    3: "FOR_FUTURE_USE",
    4: "TRANSIT",
    5: "REJECTED",
    6: "PENDING",
}

# Fyers numeric order-type codes
ORDER_TYPE_CODES = {1: "LIMIT", 2: "MARKET", 3: "STOP", 4: "STOP_LIMIT"}
ORDER_TYPE_TO_CODE = {v: k for k, v in ORDER_TYPE_CODES.items()}

# Fyers side codes
SIDE_CODES = {1: "BUY", -1: "SELL"}
SIDE_TO_CODE = {v: k for k, v in SIDE_CODES.items()}
