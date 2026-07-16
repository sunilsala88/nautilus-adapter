from datetime import datetime, timezone

import pytest

from nautilus_fyers.providers import FyersInstrumentProvider
from tests.conftest import TEST_DATA


def test_parse_csv_normalizes_equity_and_option_rows():
    data = """symbol,segment,lot_size,tick_size,expiry,strike,option_type
NSE:RELIANCE-EQ,CM,1,0.05,,,,
NSE:NIFTY25JUL25000CE,FO,75,0.05,25-Jul-2026,25000,CE
"""

    instruments = FyersInstrumentProvider.parse_csv(data)

    assert instruments[0].instrument_id == "NSE:RELIANCE-EQ.FYERS"
    assert instruments[0].asset_class == "Equity"
    assert instruments[1].asset_class == "Option"
    assert instruments[1].lot_size == 75
    assert instruments[1].option_kind == "CALL"
    assert instruments[1].strike_price == 25000


def test_parse_positional_symbol_master():
    data = (TEST_DATA / "symbol_master_positional.csv").read_text()
    instruments = {i.symbol: i for i in FyersInstrumentProvider.parse_csv(data)}

    equity = instruments["NSE:RELIANCE-EQ"]
    assert equity.instrument_id == "NSE:RELIANCE-EQ.FYERS"
    assert equity.segment == "CM"
    assert equity.asset_class == "Equity"
    assert equity.lot_size == 1
    assert equity.tick_size == 0.05
    assert equity.expiration is None
    assert equity.strike_price is None

    call = instruments["NSE:NIFTY25JUL25000CE"]
    assert call.segment == "FO"
    assert call.asset_class == "Option"
    assert call.option_kind == "CALL"
    assert call.strike_price == 25000
    assert call.lot_size == 75
    assert call.expiration == datetime.fromtimestamp(1753525800, tz=timezone.utc)

    put = instruments["NSE:NIFTY25JUL25000PE"]
    assert put.option_kind == "PUT"

    future = instruments["NSE:NIFTY25JULFUT"]
    assert future.asset_class == "Future"
    assert future.option_kind is None
    assert future.strike_price is None

    bse = instruments["BSE:HDFCBANK-A"]
    assert bse.segment == "BSE"
    assert bse.asset_class == "Equity"


async def test_load_all_async_from_local_csv_with_segment_filter():
    provider = FyersInstrumentProvider(csv_paths={"CM": TEST_DATA / "symbol_master_positional.csv"})
    await provider.load_all_async({"segment": "CM"})

    assert "NSE:RELIANCE-EQ.FYERS" in provider.instruments
    assert provider.get("NSE:SBIN-EQ.FYERS").asset_class == "Equity"


async def test_load_ids_async_filters_to_requested_instruments():
    provider = FyersInstrumentProvider(csv_paths={"CM": TEST_DATA / "symbol_master_positional.csv"})
    await provider.load_ids_async(["NSE:SBIN-EQ.FYERS"], {"segment": "CM"})

    assert set(provider.instruments) == {"NSE:SBIN-EQ.FYERS"}


def test_unsupported_segment_is_rejected():
    with pytest.raises(ValueError):
        FyersInstrumentProvider(csv_paths={"MCX": "/tmp/nope.csv"})


def test_parse_csv_empty_input_returns_no_instruments():
    assert FyersInstrumentProvider.parse_csv("") == []
