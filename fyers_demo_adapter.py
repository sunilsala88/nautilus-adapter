"""Same output as fyers_demo.py, but using the nautilus-fyers adapter
instead of the fyers_apiv3 SDK."""

import asyncio

import pandas as pd

from nautilus_fyers import FyersConfig, FyersHttpClient

client_id = "G80JG7X1EA-200"
with open("access.txt", "r") as file:
    access_token = file.read().strip()

fyers = FyersHttpClient(FyersConfig(client_id=client_id, access_token=access_token))


async def main() -> None:
    # Funds information
    response = await fyers.funds()
    print(response)

    response = await fyers.holdings()
    print(response)

    response = await fyers.positions()
    print(response.get("overall").get("pl_total"))

    response = await fyers.holdings()
    print(response)

    print("-------")
    response = await fyers.tradebook()
    print(response)

    trade_df = pd.DataFrame(response.get("tradeBook"))
    print(trade_df)

    print("-------")
    ord = await fyers.orders()
    print(ord)
    order_df = pd.DataFrame(ord.get("orderBook"))
    print(order_df)

    print("-------")
    pos = await fyers.positions()
    pos_df = pd.DataFrame(pos.get("netPositions"))
    print(pos_df)

    print("------- place order -------")
    # Same body as fyers_apiv3's fyers.place_order(data=...).
    # type: 1=LIMIT 2=MARKET 3=STOP(SL-M) 4=STOPLIMIT(SL-L) | side: 1=BUY -1=SELL
    order = {
        "symbol": "NSE:IDEA-EQ",
        "qty": 1,
        "type": 1,                # LIMIT
        "side": 1,                # BUY
        "productType": "INTRADAY",
        "limitPrice": 13.0,      # far below market so it rests without filling
        "stopPrice": 0,
        "validity": "DAY",
        "disclosedQty": 0,
        "offlineOrder": False,
        "orderTag": "nautilusdemo",
    }
    response = await fyers.place_order(order)
    print(response)
    # order_id = response["id"]

    # # Check it in the order book (status 6 = PENDING)
    # ord = await fyers.orders(order_id)
    # print(pd.DataFrame(ord.get("orderBook")))

    # # Modify it (optional): new price / qty
    # print(await fyers.modify_order({"id": order_id, "limitPrice": 12.0}))

    # # Cancel it so the demo leaves no resting order behind
    # print(await fyers.cancel_order(order_id))

    # A real MARKET buy would be: {**order, "type": 2, "limitPrice": 0} — uncomment to use.
    # market_response = await fyers.place_order({**order, "type": 2, "limitPrice": 0})


if __name__ == "__main__":
    asyncio.run(main())
