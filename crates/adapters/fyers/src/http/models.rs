//! Request/response envelopes for the Fyers REST API.

use serde::{Deserialize, Serialize};

use crate::common::models::{Candle, OrderUpdate, PositionUpdate, TradeUpdate};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ApiEnvelope {
    pub s: String,
    #[serde(default)]
    pub code: Option<i64>,
    #[serde(default)]
    pub message: Option<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct OrderBookResponse {
    #[serde(flatten)]
    pub envelope: ApiEnvelope,
    #[serde(default, rename = "orderBook")]
    pub order_book: Vec<OrderUpdate>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct PositionsResponse {
    #[serde(flatten)]
    pub envelope: ApiEnvelope,
    #[serde(default, rename = "netPositions")]
    pub net_positions: Vec<PositionUpdate>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct TradeBookResponse {
    #[serde(flatten)]
    pub envelope: ApiEnvelope,
    #[serde(default, rename = "tradeBook")]
    pub trade_book: Vec<TradeUpdate>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct HistoryResponse {
    #[serde(flatten)]
    pub envelope: ApiEnvelope,
    #[serde(default)]
    pub candles: Vec<Candle>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct PlaceOrderResponse {
    #[serde(flatten)]
    pub envelope: ApiEnvelope,
    #[serde(default)]
    pub id: Option<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct PlaceOrderRequest {
    pub symbol: String,
    pub qty: f64,
    /// 1=Limit, 2=Market, 3=Stop, 4=StopLimit
    #[serde(rename = "type")]
    pub order_type: i64,
    /// 1=Buy, -1=Sell
    pub side: i64,
    #[serde(rename = "productType")]
    pub product_type: String,
    #[serde(rename = "limitPrice")]
    pub limit_price: f64,
    #[serde(rename = "stopPrice")]
    pub stop_price: f64,
    pub validity: String,
    #[serde(rename = "disclosedQty")]
    pub disclosed_qty: f64,
    #[serde(rename = "offlineOrder")]
    pub offline_order: bool,
    #[serde(default, rename = "orderTag", skip_serializing_if = "Option::is_none")]
    pub order_tag: Option<String>,
}
