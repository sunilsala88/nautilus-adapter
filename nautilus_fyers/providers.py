"""Fyers symbol-master instrument provider.

Fyers publishes daily symbol-master CSVs at
``https://public.fyers.in/sym_details/<SEGMENT>.csv``.  Those files are
*headerless* positional CSVs; this module parses both that positional layout
and header-based CSVs (used in tests and by downstream tooling), normalizing
each row into a :class:`FyersInstrument` record that is usable without
NautilusTrader installed.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.request import urlopen

from .constants import FYERS, SEGMENT_ALIASES, SUPPORTED_SEGMENTS, SYMBOL_MASTER_BASE_URL

# Positional column layout of the public symbol-master files.  The layout is
# stable across segments; unknown trailing columns are ignored.
POSITIONAL_COLUMNS = (
    "fytoken",
    "symbol_details",
    "exchange_instrument_type",
    "lot_size",
    "tick_size",
    "isin",
    "trading_session",
    "last_update_date",
    "expiry",           # epoch seconds, or blank/-1 for equities
    "symbol",           # e.g. NSE:RELIANCE-EQ
    "exchange",
    "segment_code",
    "scrip_code",
    "underlying_symbol",
    "underlying_scrip_code",
    "strike",           # -1 when not an option
    "option_type",      # XX | CE | PE
    "underlying_fytoken",
)


@dataclass(frozen=True)
class FyersInstrument:
    """Normalized symbol-master record, usable without Nautilus installed."""

    instrument_id: str
    symbol: str
    segment: str
    asset_class: str
    lot_size: int
    tick_size: float
    expiration: datetime | None = None
    strike_price: float | None = None
    option_kind: str | None = None
    raw: Mapping[str, str] | None = None


class FyersInstrumentProvider:
    """Loads Fyers instruments from CSV files or the public symbol master."""

    URLS = {
        "CM": f"{SYMBOL_MASTER_BASE_URL}/NSE_CM.csv",
        "FO": f"{SYMBOL_MASTER_BASE_URL}/NSE_FO.csv",
        "BSE": f"{SYMBOL_MASTER_BASE_URL}/BSE_CM.csv",
    }

    def __init__(self, *, csv_paths: Mapping[str, str | Path] | None = None) -> None:
        self._csv_paths = {self._segment(k): Path(v) for k, v in (csv_paths or {}).items()}
        self._instruments: dict[str, FyersInstrument] = {}

    @property
    def instruments(self) -> dict[str, FyersInstrument]:
        return dict(self._instruments)

    def get(self, instrument_id: str) -> FyersInstrument | None:
        return self._instruments.get(instrument_id)

    async def load_all_async(self, filters: dict | None = None) -> None:
        segments = self._requested_segments(filters)
        for segment in sorted(segments):
            source = self._csv_paths.get(segment)
            if source is None:
                data = await self._download(self.URLS[segment])
            else:
                data = source.read_bytes()
            for instrument in self.parse_csv(data, segment=segment):
                self._instruments[instrument.instrument_id] = instrument

    async def load_ids_async(self, instrument_ids: Iterable[str], filters: dict | None = None) -> None:
        wanted = {str(value) for value in instrument_ids}
        await self.load_all_async(filters)
        self._instruments = {key: value for key, value in self._instruments.items() if key in wanted}

    async def load_async(self, instrument_id: str, filters: dict | None = None) -> FyersInstrument | None:
        await self.load_ids_async([instrument_id], filters)
        return self._instruments.get(instrument_id)

    # -- parsing --------------------------------------------------------------

    @classmethod
    def parse_csv(cls, data: bytes | str, *, segment: str | None = None) -> list[FyersInstrument]:
        text = data.decode("utf-8-sig") if isinstance(data, bytes) else data
        text = text.strip()
        if not text:
            return []
        first_line = text.splitlines()[0].lower()
        if "symbol" in first_line or "ticker" in first_line:
            rows = [cls._normalize_row(row) for row in csv.DictReader(io.StringIO(text))]
        else:
            rows = [cls._positional_row(cells) for cells in csv.reader(io.StringIO(text)) if cells]
        instruments = []
        for row in rows:
            inferred = segment or cls._infer_segment(row)
            instruments.append(cls._to_instrument(row, segment=inferred))
        return instruments

    @staticmethod
    def _positional_row(cells: list[str]) -> dict[str, str]:
        return {name: (cells[i].strip() if i < len(cells) else "") for i, name in enumerate(POSITIONAL_COLUMNS)}

    @staticmethod
    async def _download(url: str) -> bytes:
        # Kept behind a small async wrapper so callers can use the provider in
        # Nautilus' async startup path without adding a dependency here.
        import asyncio

        from .http import _ssl_context
        return await asyncio.to_thread(lambda: urlopen(url, timeout=30, context=_ssl_context()).read())

    @staticmethod
    def _normalize_row(row: Mapping[str, Any]) -> dict[str, str]:
        return {str(k).strip().lower().replace(" ", "_"): str(v or "").strip() for k, v in row.items()}

    @classmethod
    def _infer_segment(cls, row: Mapping[str, str]) -> str:
        explicit = row.get("segment")
        if explicit:
            return cls._segment(explicit)
        # Positional files carry numeric exchange/segment codes:
        # exchange 10=NSE, 12=BSE; segment 10=CM, 11=FO.
        if row.get("exchange") == "12" or row.get("symbol", "").startswith("BSE:"):
            return "BSE"
        segment_code = row.get("segment_code", "")
        if segment_code == "11":
            return "FO"
        if segment_code == "10":
            return "CM"
        strike = cls._number(row.get("strike"))
        if (strike is not None and strike > 0) or cls._option(row.get("option_type")):
            return "FO"
        return "CM"

    @classmethod
    def _to_instrument(cls, row: Mapping[str, str], *, segment: str) -> FyersInstrument:
        symbol = row.get("symbol") or row.get("ticker") or row.get("fytoken")
        if not symbol:
            raise ValueError("Fyers symbol-master row has no symbol")
        segment = cls._segment(row.get("segment") or segment)
        option_kind = cls._option(row.get("option_type"))
        if segment in {"CM", "BSE"}:
            asset = "Equity"
        else:
            asset = "Option" if option_kind else "Future"
        strike = cls._number(row.get("strike"))
        if strike is not None and strike < 0:
            strike = None
        return FyersInstrument(
            instrument_id=f"{symbol}.{FYERS}",
            symbol=symbol,
            segment=segment,
            asset_class=asset,
            lot_size=int(float(cls._value(row, "lot_size") or 1)),
            tick_size=float(cls._value(row, "tick_size") or 0.05),
            expiration=cls._date(row.get("expiry")),
            strike_price=strike,
            option_kind=option_kind,
            raw=dict(row),
        )

    @staticmethod
    def _value(row: Mapping[str, str], key: str) -> str:
        return row.get(key) or row.get({"lot_size": "lotsize", "tick_size": "ticksize", "option_type": "opttype"}.get(key, ""), "")

    @staticmethod
    def _number(value: str | None) -> float | None:
        try:
            return float(value) if value not in (None, "") else None
        except ValueError:
            return None

    @staticmethod
    def _date(value: str | None) -> datetime | None:
        if not value or value in ("-1", "0"):
            return None
        try:  # positional files carry expiry as epoch seconds
            epoch = float(value)
            if epoch > 100_000:
                return datetime.fromtimestamp(epoch, tz=timezone.utc)
        except ValueError:
            pass
        for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                pass
        return None

    @staticmethod
    def _option(value: str | None) -> str | None:
        value = (value or "").upper()
        return {"CE": "CALL", "PE": "PUT"}.get(value)

    @staticmethod
    def _segment(value: str) -> str:
        value = SEGMENT_ALIASES.get(value.upper(), value.upper())
        if value not in SUPPORTED_SEGMENTS:
            raise ValueError(f"Unsupported Fyers segment: {value}")
        return value

    @classmethod
    def _requested_segments(cls, filters: dict | None) -> set[str]:
        value = (filters or {}).get("segment") or (filters or {}).get("segments")
        if not value:
            return set(cls.URLS)
        if isinstance(value, str):
            value = [value]
        return {cls._segment(item) for item in value}
