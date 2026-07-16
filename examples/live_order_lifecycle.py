"""Place, track, and cancel a far-from-market limit order (safe live test).

Fyers has no paper-trading sandbox, so this follows the plan's mitigation:
place a limit order far below the market so it rests without filling, verify
the PENDING update arrives on the order socket, then cancel it.

    export FYERS_CLIENT_ID="ABCD1234-100"
    export FYERS_ACCESS_TOKEN="..."
    python examples/live_order_lifecycle.py
"""

import asyncio

from nautilus_fyers import (
    FyersExecClientConfig,
    OrderEvent,
    create_execution_client,
)

SYMBOL = "NSE:SBIN-EQ"
FAR_BELOW_MARKET = 100.0  # deliberately unfillable


async def main() -> None:
    config = FyersExecClientConfig.from_env()
    client = create_execution_client(config)

    async def on_order(event: OrderEvent) -> None:
        print(f"order {event.order_id}: {event.status} filled={event.filled_qty}")

    client.on_order_event(on_order)
    await client.connect()

    response = await client.submit_order(
        SYMBOL, "BUY", 1,
        order_type="LIMIT",
        limit_price=FAR_BELOW_MARKET,
        product_type="INTRADAY",
        client_order_id="NAUTILUS-TEST",
    )
    order_id = response["id"]
    print(f"submitted: {order_id}")

    await asyncio.sleep(5)  # wait for the PENDING update on the socket

    print(f"cancelling {order_id}")
    await client.cancel_order(order_id)
    await asyncio.sleep(5)  # wait for the CANCELLED update

    print("final state:", await client.generate_order_status_report(order_id))
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
