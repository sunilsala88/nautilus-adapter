"""Configuration for Fyers data and execution clients."""

from __future__ import annotations

import os
from dataclasses import dataclass

from .constants import DATA_WS_URL, MODE_LITE, ORDER_WS_URL, REST_BASE_URL


@dataclass(frozen=True)
class FyersConfig:
    """Shared connection configuration for the Fyers v3 API.

    ``client_id`` is the Fyers app id (e.g. ``"ABCD1234-100"``).  Fyers expects
    the Authorization header in the form ``"<client_id>:<access_token>"``.
    """

    client_id: str
    access_token: str
    base_url: str = REST_BASE_URL
    base_url_data_ws: str = DATA_WS_URL
    base_url_order_ws: str = ORDER_WS_URL
    timeout_seconds: float = 30.0
    max_requests_per_second: float = 10.0  # documented Fyers REST limit
    max_retries: int = 2
    retry_backoff_seconds: float = 0.5

    @classmethod
    def from_env(cls, **overrides) -> "FyersConfig":
        client_id = os.getenv("FYERS_CLIENT_ID", "")
        token = os.getenv("FYERS_ACCESS_TOKEN", "")
        if not token:
            raise ValueError("FYERS_ACCESS_TOKEN is required")
        return cls(client_id=client_id, access_token=token, **overrides)

    def authorization(self) -> str:
        if self.client_id:
            return f"{self.client_id}:{self.access_token}"
        return self.access_token


@dataclass(frozen=True)
class FyersDataClientConfig(FyersConfig):
    """Configuration for the live market-data client."""

    subscription_mode: int = MODE_LITE
    instrument_segments: tuple[str, ...] = ("CM", "FO", "BSE")


@dataclass(frozen=True)
class FyersExecClientConfig(FyersConfig):
    """Configuration for the live execution client."""

    default_product_type: str = "INTRADAY"  # INTRADAY | CNC | MARGIN | CO | BO
