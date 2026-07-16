"""Nautilus integration boundary.

NautilusTrader is an optional runtime dependency for this standalone adapter.
When it is installed, the helpers below convert the adapter's neutral types
into Nautilus domain objects; without it, the framework-neutral clients in
``data.py`` / ``execution.py`` remain fully usable.
"""

from __future__ import annotations

from .events import BarEvent, QuoteEvent, TradeEvent
from .providers import FyersInstrument


def require_nautilus():
    try:
        import nautilus_trader.model  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("Install NautilusTrader to construct live adapter clients") from exc


def make_instrument_provider(*args, **kwargs):
    from .providers import FyersInstrumentProvider
    return FyersInstrumentProvider(*args, **kwargs)


def to_nautilus_instrument(instrument: FyersInstrument):
    """Convert a normalized Fyers record into a Nautilus ``Instrument``."""
    require_nautilus()
    from decimal import Decimal

    from nautilus_trader.model.identifiers import InstrumentId, Symbol, Venue
    from nautilus_trader.model.instruments import Equity
    from nautilus_trader.model.objects import Currency, Price, Quantity

    instrument_id = InstrumentId(Symbol(instrument.symbol), Venue("FYERS"))
    if instrument.asset_class == "Equity":
        return Equity(
            instrument_id=instrument_id,
            raw_symbol=Symbol(instrument.symbol),
            currency=Currency.from_str("INR"),
            price_precision=2,
            price_increment=Price.from_str(f"{instrument.tick_size:.2f}"),
            lot_size=Quantity.from_int(instrument.lot_size),
            margin_init=Decimal("0"),
            margin_maint=Decimal("0"),
            maker_fee=Decimal("0"),
            taker_fee=Decimal("0"),
            ts_event=0,
            ts_init=0,
        )
    raise NotImplementedError(
        f"Nautilus conversion for asset class {instrument.asset_class!r} is not yet wired; "
        "use the neutral FyersInstrument record directly",
    )


def to_nautilus_quote_tick(event: QuoteEvent):  # pragma: no cover - requires Nautilus
    require_nautilus()
    raise NotImplementedError("Wire QuoteEvent -> QuoteTick once NautilusTrader is installed")


def to_nautilus_trade_tick(event: TradeEvent):  # pragma: no cover - requires Nautilus
    require_nautilus()
    raise NotImplementedError("Wire TradeEvent -> TradeTick once NautilusTrader is installed")


def to_nautilus_bar(event: BarEvent):  # pragma: no cover - requires Nautilus
    require_nautilus()
    raise NotImplementedError("Wire BarEvent -> Bar once NautilusTrader is installed")
