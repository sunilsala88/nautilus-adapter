"""Fyers adapter for NautilusTrader."""

from .auth import FyersAuthenticator, TokenManager, generate_authcode_url
from .config import FyersConfig, FyersDataClientConfig, FyersExecClientConfig
from .constants import FYERS
from .data import FyersLiveDataClient
from .events import (
    BarEvent,
    DepthEvent,
    OrderEvent,
    PositionEvent,
    QuoteEvent,
    TradeEvent,
)
from .execution import FyersLiveExecutionClient
from .factories import (
    FyersExecClientFactory,
    FyersLiveDataClientFactory,
    create_data_client,
    create_execution_client,
    create_instrument_provider,
)
from .http import FyersHttpClient, FyersHttpError
from .providers import FyersInstrument, FyersInstrumentProvider
from .transport import FyersOrderSocketTransport, FyersWebSocketTransport

__all__ = [
    "FYERS",
    "BarEvent",
    "DepthEvent",
    "FyersAuthenticator",
    "FyersConfig",
    "FyersDataClientConfig",
    "FyersExecClientConfig",
    "FyersExecClientFactory",
    "FyersHttpClient",
    "FyersHttpError",
    "FyersInstrument",
    "FyersInstrumentProvider",
    "FyersLiveDataClient",
    "FyersLiveDataClientFactory",
    "FyersLiveExecutionClient",
    "FyersOrderSocketTransport",
    "FyersWebSocketTransport",
    "OrderEvent",
    "PositionEvent",
    "QuoteEvent",
    "TokenManager",
    "TradeEvent",
    "create_data_client",
    "create_execution_client",
    "create_instrument_provider",
    "generate_authcode_url",
]
