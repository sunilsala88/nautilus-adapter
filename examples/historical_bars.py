"""Download historical OHLCV bars for backtesting.

    export FYERS_CLIENT_ID="ABCD1234-100"
    export FYERS_ACCESS_TOKEN="..."
    python examples/historical_bars.py
"""

import asyncio

from nautilus_fyers import FyersConfig, FyersHttpClient
from nautilus_fyers.data import FyersLiveDataClient


async def main() -> None:
    config = FyersConfig.from_env()
    client = FyersLiveDataClient(FyersHttpClient(config))

    bars = await client.request_bars(
        "NSE:SBIN-EQ",
        resolution="D",           # D, 1, 5, 15, 60, ...
        range_from="2026-06-01",
        range_to="2026-07-15",
    )
    for bar in bars:
        print(f"{bar.timestamp}: O={bar.open} H={bar.high} L={bar.low} C={bar.close} V={bar.volume}")


if __name__ == "__main__":
    asyncio.run(main())
