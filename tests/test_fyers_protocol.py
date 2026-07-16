import json

from nautilus_fyers.constants import MODE_FULL, MODE_QUOTE
from nautilus_fyers.ws import (
    EventDeduplicator,
    FyersSubscriptionState,
    order_socket_subscribe_message,
)


def test_subscription_message_is_restorable_and_stable():
    state = FyersSubscriptionState()
    state.add(["NSE:SBIN-EQ", "NSE:RELIANCE-EQ"])
    assert json.loads(state.message()) == {"T": "SUB_L2", "L2LIST": ["NSE:RELIANCE-EQ", "NSE:SBIN-EQ"], "SUB_T": 1}


def test_subscription_state_groups_restore_messages_by_mode():
    state = FyersSubscriptionState()
    state.add(["NSE:SBIN-EQ"], MODE_QUOTE)
    state.add(["NSE:NIFTY25JUL25000CE"], MODE_FULL)
    messages = [json.loads(m) for m in state.messages()]
    assert messages == [
        {"T": "SUB_L2", "L2LIST": ["NSE:SBIN-EQ"], "SUB_T": MODE_QUOTE},
        {"T": "SUB_L2", "L2LIST": ["NSE:NIFTY25JUL25000CE"], "SUB_T": MODE_FULL},
    ]


def test_subscription_mode_upgrades_but_never_downgrades():
    state = FyersSubscriptionState()
    state.add(["NSE:SBIN-EQ"], MODE_FULL)
    state.add(["NSE:SBIN-EQ"], MODE_QUOTE)
    assert state.modes["NSE:SBIN-EQ"] == MODE_FULL


def test_unsubscribe_message_and_state_removal():
    state = FyersSubscriptionState()
    state.add(["NSE:SBIN-EQ", "NSE:RELIANCE-EQ"])
    state.remove(["NSE:SBIN-EQ"])
    assert state.symbols == {"NSE:RELIANCE-EQ"}
    assert "NSE:SBIN-EQ" not in state.modes
    message = json.loads(FyersSubscriptionState.unsubscribe_message(["NSE:SBIN-EQ"]))
    assert message == {"T": "UNSUB_L2", "L2LIST": ["NSE:SBIN-EQ"], "SUB_T": 1}


def test_order_socket_subscribe_message():
    message = json.loads(order_socket_subscribe_message())
    assert message == {"T": "SUB_ORD", "SLIST": ["OnOrders", "OnTrades", "OnPositions"], "SUB_T": 1}


def test_event_deduplicator():
    dedupe = EventDeduplicator()
    assert dedupe.accept("trade-1")
    assert not dedupe.accept("trade-1")


def test_event_deduplicator_is_bounded():
    dedupe = EventDeduplicator(max_size=2)
    assert dedupe.accept("a")
    assert dedupe.accept("b")
    assert dedupe.accept("c")  # evicts "a"
    assert dedupe.accept("a")  # accepted again after eviction
    assert not dedupe.accept("c")
