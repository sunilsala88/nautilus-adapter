//! Response validation and parsing helpers.

use serde::de::DeserializeOwned;
use serde_json::Value;

use crate::common::error::FyersError;

/// Reject Fyers `{"s": "error", ...}` payloads, then deserialize.
pub fn parse_response<T: DeserializeOwned>(value: Value) -> Result<T, FyersError> {
    if value.get("s").and_then(Value::as_str) == Some("error") {
        return Err(FyersError::Http {
            status: 200,
            message: value
                .get("message")
                .and_then(Value::as_str)
                .unwrap_or("API error")
                .into(),
        });
    }
    Ok(serde_json::from_value(value)?)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::http::models::{
        HistoryResponse, OrderBookResponse, PlaceOrderResponse, PositionsResponse,
        TradeBookResponse,
    };

    fn fixture(name: &str) -> Value {
        let root = concat!(env!("CARGO_MANIFEST_DIR"), "/../../../test_data/");
        let text = std::fs::read_to_string(format!("{root}{name}")).unwrap();
        serde_json::from_str(&text).unwrap()
    }

    #[test]
    fn parses_order_book_fixture() {
        let response: OrderBookResponse = parse_response(fixture("http_get_orders.json")).unwrap();
        assert_eq!(response.order_book.len(), 2);
        let filled = &response.order_book[0];
        assert_eq!(filled.id, "808058117761");
        assert_eq!(filled.status, 2);
        assert_eq!(filled.filled_qty, Some(10.0));
        assert_eq!(filled.traded_price, Some(800.05));
        assert_eq!(filled.order_tag.as_deref(), Some("NAUTILUS-001"));
    }

    #[test]
    fn parses_positions_fixture() {
        let response: PositionsResponse =
            parse_response(fixture("http_get_positions.json")).unwrap();
        assert_eq!(response.net_positions.len(), 1);
        assert_eq!(response.net_positions[0].symbol, "NSE:SBIN-EQ");
        assert_eq!(response.net_positions[0].net_qty, 10.0);
    }

    #[test]
    fn parses_tradebook_fixture() {
        let response: TradeBookResponse =
            parse_response(fixture("http_get_tradebook.json")).unwrap();
        assert_eq!(response.trade_book.len(), 1);
        assert_eq!(response.trade_book[0].order_number, "808058117761");
        assert_eq!(response.trade_book[0].trade_price, 800.05);
    }

    #[test]
    fn parses_history_fixture() {
        let response: HistoryResponse = parse_response(fixture("http_get_history.json")).unwrap();
        assert_eq!(response.candles.len(), 2);
        assert_eq!(response.candles[0].timestamp(), 1721016000);
        assert_eq!(response.candles[0].open(), 796.9);
        assert_eq!(response.candles[1].close(), 804.3);
    }

    #[test]
    fn parses_place_order_fixture() {
        let response: PlaceOrderResponse =
            parse_response(fixture("http_place_order.json")).unwrap();
        assert_eq!(response.id.as_deref(), Some("808058117761"));
    }

    #[test]
    fn error_payload_is_rejected() {
        let value = serde_json::json!({"s": "error", "code": -15, "message": "Invalid token"});
        let result: Result<PlaceOrderResponse, _> = parse_response(value);
        assert!(matches!(result, Err(FyersError::Http { .. })));
    }
}
