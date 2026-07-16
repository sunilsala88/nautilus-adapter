"""WebSocket protocol helpers.

The transport is intentionally injectable: production deployments can provide
their preferred websocket implementation while subscription restoration and
deduplication remain deterministic and testable here.
"""

from __future__ import annotations

import json

from .constants import MODE_LITE


class FyersSubscriptionState:
    """Tracks subscribed symbols so they can be restored after a reconnect."""

    def __init__(self):
        self.symbols: set[str] = set()
        self.modes: dict[str, int] = {}

    def add(self, symbols, mode: int = MODE_LITE) -> None:
        symbols = list(symbols)
        self.symbols.update(symbols)
        for symbol in symbols:
            # Full depth supersedes quote, which supersedes lite.
            self.modes[symbol] = max(mode, self.modes.get(symbol, MODE_LITE))

    def remove(self, symbols) -> None:
        symbols = list(symbols)
        self.symbols.difference_update(symbols)
        for symbol in symbols:
            self.modes.pop(symbol, None)

    def message(self, mode: int = MODE_LITE) -> str:
        return json.dumps(
            {"T": "SUB_L2", "L2LIST": sorted(self.symbols), "SUB_T": mode},
            separators=(",", ":"),
        )

    def messages(self) -> list[str]:
        """One subscribe message per mode in use — used on reconnect."""
        by_mode: dict[int, list[str]] = {}
        for symbol in sorted(self.symbols):
            by_mode.setdefault(self.modes.get(symbol, MODE_LITE), []).append(symbol)
        return [
            json.dumps({"T": "SUB_L2", "L2LIST": symbols, "SUB_T": mode}, separators=(",", ":"))
            for mode, symbols in sorted(by_mode.items())
        ]

    @staticmethod
    def unsubscribe_message(symbols, mode: int = MODE_LITE) -> str:
        return json.dumps(
            {"T": "UNSUB_L2", "L2LIST": sorted(symbols), "SUB_T": mode},
            separators=(",", ":"),
        )


def order_socket_subscribe_message(
    data_types: tuple[str, ...] = ("OnOrders", "OnTrades", "OnPositions"),
) -> str:
    """Subscribe message for the order (execution updates) socket."""
    return json.dumps(
        {"T": "SUB_ORD", "SLIST": list(data_types), "SUB_T": 1},
        separators=(",", ":"),
    )


class EventDeduplicator:
    """Suppresses duplicate events replayed by Fyers after reconnects.

    Bounded so long-running sessions do not grow memory without limit.
    """

    def __init__(self, max_size: int = 100_000):
        self._seen: dict[str, None] = {}  # dict preserves insertion order
        self._max_size = max_size

    def accept(self, event_id: str) -> bool:
        if event_id in self._seen:
            return False
        self._seen[event_id] = None
        if len(self._seen) > self._max_size:
            self._seen.pop(next(iter(self._seen)))
        return True
