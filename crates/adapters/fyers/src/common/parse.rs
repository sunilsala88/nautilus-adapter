//! Conversions from Fyers wire values to normalized domain values.

use super::enums::{OrderStatus, OrderType, Side};

pub const VENUE: &str = "FYERS";

/// Convert a Fyers symbol (e.g. `NSE:RELIANCE-EQ`) into a Nautilus-style
/// instrument id (`NSE:RELIANCE-EQ.FYERS`).
pub fn symbol_to_instrument_id(symbol: &str) -> String {
    format!("{symbol}.{VENUE}")
}

/// Convert an instrument id back to the Fyers symbol.
pub fn instrument_id_to_symbol(instrument_id: &str) -> &str {
    instrument_id
        .strip_suffix(&format!(".{VENUE}"))
        .unwrap_or(instrument_id)
}

pub fn parse_status(value: &serde_json::Value) -> OrderStatus {
    match value {
        serde_json::Value::Number(n) => OrderStatus::from_code(n.as_i64().unwrap_or(-1)),
        serde_json::Value::String(s) => match s.parse::<i64>() {
            Ok(code) => OrderStatus::from_code(code),
            Err(_) => match s.to_uppercase().as_str() {
                "CANCELLED" => OrderStatus::Cancelled,
                "TRADED" | "FILLED" => OrderStatus::Traded,
                "TRANSIT" => OrderStatus::Transit,
                "REJECTED" => OrderStatus::Rejected,
                "PENDING" | "OPEN" => OrderStatus::Pending,
                _ => OrderStatus::Unknown,
            },
        },
        _ => OrderStatus::Unknown,
    }
}

pub fn parse_side(code: i64) -> Option<Side> {
    Side::from_code(code)
}

pub fn parse_order_type(code: i64) -> Option<OrderType> {
    OrderType::from_code(code)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn symbol_round_trip() {
        let id = symbol_to_instrument_id("NSE:RELIANCE-EQ");
        assert_eq!(id, "NSE:RELIANCE-EQ.FYERS");
        assert_eq!(instrument_id_to_symbol(&id), "NSE:RELIANCE-EQ");
    }

    #[test]
    fn status_from_number_string_and_name() {
        assert_eq!(parse_status(&serde_json::json!(2)), OrderStatus::Traded);
        assert_eq!(parse_status(&serde_json::json!("5")), OrderStatus::Rejected);
        assert_eq!(parse_status(&serde_json::json!("Pending")), OrderStatus::Pending);
        assert_eq!(parse_status(&serde_json::json!(null)), OrderStatus::Unknown);
    }
}
