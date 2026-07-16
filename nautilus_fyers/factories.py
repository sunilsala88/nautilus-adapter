"""Factories used by Nautilus adapter registration."""

from __future__ import annotations

from .config import FyersConfig, FyersDataClientConfig, FyersExecClientConfig
from .data import FyersLiveDataClient
from .execution import FyersLiveExecutionClient
from .http import FyersHttpClient
from .providers import FyersInstrumentProvider


def create_http_client(config: FyersConfig) -> FyersHttpClient:
    return FyersHttpClient(config)


def create_data_client(config: FyersConfig | FyersDataClientConfig) -> FyersLiveDataClient:
    return FyersLiveDataClient(create_http_client(config), config=config)


def create_execution_client(config: FyersConfig | FyersExecClientConfig) -> FyersLiveExecutionClient:
    return FyersLiveExecutionClient(create_http_client(config), config=config)


def create_instrument_provider(**kwargs) -> FyersInstrumentProvider:
    return FyersInstrumentProvider(**kwargs)


# Names matching the NautilusTrader factory convention
FyersLiveDataClientFactory = create_data_client
FyersExecClientFactory = create_execution_client
