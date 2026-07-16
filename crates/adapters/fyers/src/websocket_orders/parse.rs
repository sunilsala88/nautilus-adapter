//! Classification of raw order-socket frames into execution events.

use serde_json::Value;

use crate::common::enums::OrderStatus;
use crate::common::models::{OrderUpdate, PositionUpdate};
use crate::websocket_orders::messages::OrderSocketFrame;

#[derive(Clone, Debug)]
pub enum ExecutionEvent {
    Order(OrderUpdate),
    Trade(OrderUpdate),
    Position(PositionUpdate),
    Skip,
}

impl ExecutionEvent {
    pub fn status(&self) -> Option<OrderStatus> {
        match self {
            Self::Order(update) | Self::Trade(update) => Some(OrderStatus::from_code(update.status)),
            _ => None,
        }
    }
}

pub fn parse_frame(value: Value) -> ExecutionEvent {
    let Ok(frame) = serde_json::from_value::<OrderSocketFrame>(value.clone()) else {
        return ExecutionEvent::Skip;
    };
    if let Some(order) = frame.orders {
        return ExecutionEvent::Order(order);
    }
    if let Some(trade) = frame.trades {
        return ExecutionEvent::Trade(trade);
    }
    if let Some(position) = frame.positions {
        return ExecutionEvent::Position(position);
    }
    // Bare order payloads (no wrapper) also occur in order-book snapshots.
    if value.get("id").is_some() && value.get("status").is_some() {
        return match serde_json::from_value(value) {
            Ok(order) => ExecutionEvent::Order(order),
            Err(_) => ExecutionEvent::Skip,
        };
    }
    ExecutionEvent::Skip
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture(name: &str) -> Value {
        let root = concat!(env!("CARGO_MANIFEST_DIR"), "/../../../test_data/");
        let text = std::fs::read_to_string(format!("{root}{name}")).unwrap();
        serde_json::from_str(&text).unwrap()
    }

    #[test]
    fn parses_order_filled_fixture() {
        match parse_frame(fixture("ws_order_filled.json")) {
            ExecutionEvent::Order(order) => {
                assert_eq!(order.id, "808058117761");
                assert_eq!(OrderStatus::from_code(order.status), OrderStatus::Traded);
                assert_eq!(order.filled_qty, Some(10.0));
                assert_eq!(order.traded_price, Some(800.05));
            }
            other => panic!("expected order, got {other:?}"),
        }
    }

    #[test]
    fn parses_position_update_fixture() {
        match parse_frame(fixture("ws_position_update.json")) {
            ExecutionEvent::Position(position) => {
                assert_eq!(position.symbol, "NSE:SBIN-EQ");
                assert_eq!(position.net_qty, 10.0);
            }
            other => panic!("expected position, got {other:?}"),
        }
    }

    #[test]
    fn dedupe_key_distinguishes_lifecycle_transitions() {
        let base = fixture("ws_order_filled.json")["orders"].clone();
        let mut pending = base.clone();
        pending["status"] = serde_json::json!(6);
        pending["filledQty"] = serde_json::json!(0);
        let filled: OrderUpdate = serde_json::from_value(base).unwrap();
        let pending: OrderUpdate = serde_json::from_value(pending).unwrap();
        assert_ne!(filled.dedupe_key(), pending.dedupe_key());
    }

    #[test]
    fn unknown_frames_are_skipped() {
        assert!(matches!(
            parse_frame(serde_json::json!({"s": "ok", "code": 200})),
            ExecutionEvent::Skip
        ));
    }
}
