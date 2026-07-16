//! HTTP client scaffolding: endpoint construction, auth headers, request
//! bodies and response validation.  The crate deliberately stays free of an
//! async runtime dependency; the I/O layer is provided by the host (the
//! Python adapter today, `reqwest`/nautilus-network when vendored into the
//! NautilusTrader workspace).

use serde_json::Value;

use crate::common::{credential::Credentials, error::FyersError, urls::REST_BASE};
use crate::http::models::PlaceOrderRequest;
use crate::http::parse::parse_response;

#[derive(Clone, Debug)]
pub struct FyersHttpClient {
    pub credentials: Credentials,
    pub base_url: String,
}

impl FyersHttpClient {
    pub fn new(credentials: Credentials) -> Self {
        Self { credentials, base_url: REST_BASE.into() }
    }

    pub fn endpoint(&self, path: &str) -> String {
        format!("{}{}", self.base_url.trim_end_matches('/'), path)
    }

    pub fn auth_header(&self) -> String {
        self.credentials.authorization()
    }

    pub fn validate_response(value: Value) -> Result<Value, FyersError> {
        parse_response(value)
    }

    #[allow(clippy::too_many_arguments)]
    pub fn order_body(
        symbol: &str,
        qty: f64,
        side: i64,
        order_type: i64,
        product_type: &str,
        limit_price: f64,
        stop_price: f64,
        order_tag: Option<String>,
    ) -> PlaceOrderRequest {
        PlaceOrderRequest {
            symbol: symbol.to_string(),
            qty,
            order_type,
            side,
            product_type: product_type.to_string(),
            limit_price,
            stop_price,
            validity: "DAY".to_string(),
            disclosed_qty: 0.0,
            offline_order: false,
            order_tag,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn endpoint_joins_base_and_path() {
        let client = FyersHttpClient::new(Credentials::new("ID-100", "tok"));
        assert_eq!(
            client.endpoint("/api/v3/orders"),
            "https://api-t1.fyers.in/api/v3/orders"
        );
        assert_eq!(client.auth_header(), "ID-100:tok");
    }

    #[test]
    fn order_body_serializes_with_fyers_field_names() {
        let body = FyersHttpClient::order_body(
            "NSE:SBIN-EQ", 10.0, 1, 1, "INTRADAY", 795.0, 0.0, Some("TAG-1".into()),
        );
        let value = serde_json::to_value(&body).unwrap();
        assert_eq!(value["symbol"], "NSE:SBIN-EQ");
        assert_eq!(value["side"], 1);
        assert_eq!(value["type"], 1);
        assert_eq!(value["productType"], "INTRADAY");
        assert_eq!(value["limitPrice"], 795.0);
        assert_eq!(value["orderTag"], "TAG-1");
    }
}
