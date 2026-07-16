//! Classification and parsing of raw data-socket frames.

use serde_json::Value;

use crate::common::models::MarketDepth;
use crate::websocket::messages::MarketData;

#[derive(Clone, Debug)]
pub enum FyersWsMessage {
    Quote(MarketData),
    Trade(MarketData),
    Depth(MarketDepth),
    Control(Value),
    Skip,
}

pub fn parse_frame(value: Value) -> FyersWsMessage {
    let Some(object) = value.as_object() else {
        return FyersWsMessage::Skip;
    };
    let message_type = object
        .get("T")
        .or_else(|| object.get("type"))
        .and_then(Value::as_str)
        .unwrap_or("")
        .to_lowercase();
    if matches!(message_type.as_str(), "cn" | "connect" | "sub_ack" | "ful" | "sub") {
        return FyersWsMessage::Control(value);
    }
    if object.get("symbol").and_then(Value::as_str).is_none() {
        return FyersWsMessage::Skip;
    }
    if object.get("bids").is_some() || object.get("ask").map(Value::is_array) == Some(true) {
        return match serde_json::from_value(value) {
            Ok(depth) => FyersWsMessage::Depth(depth),
            Err(_) => FyersWsMessage::Skip,
        };
    }
    match serde_json::from_value::<MarketData>(value) {
        Ok(data) if data.last_traded_qty.is_some() => FyersWsMessage::Trade(data),
        Ok(data) => FyersWsMessage::Quote(data),
        Err(_) => FyersWsMessage::Skip,
    }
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
    fn classifies_ltp_update_as_quote() {
        match parse_frame(fixture("ws_ltp_update.json")) {
            FyersWsMessage::Quote(data) => {
                assert_eq!(data.symbol.as_deref(), Some("NSE:SBIN-EQ"));
                assert_eq!(data.ltp, Some(800.5));
                assert_eq!(data.bid_price, Some(800.4));
            }
            other => panic!("expected quote, got {other:?}"),
        }
    }

    #[test]
    fn classifies_trade_update() {
        match parse_frame(fixture("ws_trade_update.json")) {
            FyersWsMessage::Trade(data) => {
                assert_eq!(data.last_traded_qty, Some(25.0));
                assert_eq!(data.ltp, Some(800.5));
            }
            other => panic!("expected trade, got {other:?}"),
        }
    }

    #[test]
    fn classifies_depth_update() {
        match parse_frame(fixture("ws_depth_update.json")) {
            FyersWsMessage::Depth(depth) => {
                assert_eq!(depth.bids.len(), 2);
                assert_eq!(depth.ask.len(), 2);
                assert_eq!(depth.bids[0].price, 800.4);
            }
            other => panic!("expected depth, got {other:?}"),
        }
    }

    #[test]
    fn control_frames_and_garbage_are_not_market_data() {
        assert!(matches!(
            parse_frame(serde_json::json!({"T": "cn", "code": 200})),
            FyersWsMessage::Control(_)
        ));
        assert!(matches!(
            parse_frame(serde_json::json!({"no_symbol": true})),
            FyersWsMessage::Skip
        ));
        assert!(matches!(parse_frame(serde_json::json!([1, 2, 3])), FyersWsMessage::Skip));
    }
}
