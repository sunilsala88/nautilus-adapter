"""Walk through the Fyers OAuth2 flow to obtain a daily access token.

Usage:
    export FYERS_CLIENT_ID="ABCD1234-100"
    export FYERS_SECRET_KEY="..."
    python examples/generate_access_token.py
"""

import asyncio
import os

from nautilus_fyers import FyersConfig, FyersHttpClient, generate_authcode_url
from nautilus_fyers.auth import FyersAuthenticator

REDIRECT_URI = os.environ.get("FYERS_REDIRECT_URI", "https://trade.fyers.in/api-login/redirect-uri/index.html")


async def main() -> None:
    client_id = os.environ["FYERS_CLIENT_ID"]
    secret_key = os.environ["FYERS_SECRET_KEY"]

    print("1. Open this URL, log in, and authorize the app:")
    print(f"   {generate_authcode_url(client_id, REDIRECT_URI)}")
    auth_code = input("2. Paste the auth_code from the redirect URL: ").strip()

    http = FyersHttpClient(FyersConfig(client_id=client_id, access_token=""))
    authenticator = FyersAuthenticator(client_id=client_id, secret_key=secret_key, post=http.post_auth)
    payload = await authenticator.validate_authcode(auth_code)

    print("\nAccess token (valid until ~6 AM IST tomorrow):")
    print(payload["access_token"])
    if "refresh_token" in payload:
        print("\nRefresh token (valid ~15 days):")
        print(payload["refresh_token"])
    print('\nExport it with: export FYERS_ACCESS_TOKEN="<token>"')


if __name__ == "__main__":
    asyncio.run(main())
