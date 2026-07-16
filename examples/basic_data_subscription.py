"""Subscribe to live quotes for NIFTY 50 and RELIANCE via the Fyers data socket.

Prerequisites:
    pip install websockets
    export FYERS_CLIENT_ID="ABCD1234-100"
    export FYERS_ACCESS_TOKEN="..."   # see examples/generate_access_token.py
"""

import asyncio

from nautilus_fyers import (
    FyersDataClientConfig,
    QuoteEvent,
    create_data_client,
)

SYMBOLS = ["NSE:NIFTY50-INDEX", "NSE:RELIANCE-EQ"]


async def main() -> None:
    config = FyersDataClientConfig.from_env()
    client = create_data_client(config)

    async def on_quote(event: QuoteEvent) -> None:
        print(f"{event.symbol}: last={event.last} bid={event.bid} ask={event.ask}")

    client.on(QuoteEvent, on_quote)
    await client.subscribe_quotes(SYMBOLS)
    await client.connect()

    try:
        await asyncio.sleep(60)  # stream for one minute
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
