//! Serde structs mirroring Fyers REST/WebSocket payloads.

use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Quote {
    pub symbol: String,
    #[serde(alias = "lp")]
    pub ltp: f64,
    #[serde(default)]
    pub bid_price: Option<f64>,
    #[serde(default)]
    pub ask_price: Option<f64>,
    #[serde(default, alias = "volume")]
    pub vol_traded_today: Option<i64>,
    #[serde(default, alias = "tt", alias = "last_traded_time")]
    pub timestamp: Option<i64>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct OrderUpdate {
    pub id: String,
    /// Numeric Fyers status code (1=Cancelled, 2=Traded, 4=Transit, 5=Rejected, 6=Pending).
    pub status: i64,
    #[serde(default)]
    pub symbol: Option<String>,
    #[serde(default)]
    pub side: Option<i64>,
    #[serde(default, rename = "type")]
    pub order_type: Option<i64>,
    #[serde(default)]
    pub qty: Option<f64>,
    #[serde(default, rename = "filledQty")]
    pub filled_qty: Option<f64>,
    #[serde(default, rename = "limitPrice")]
    pub limit_price: Option<f64>,
    #[serde(default, rename = "stopPrice")]
    pub stop_price: Option<f64>,
    #[serde(default, rename = "tradedPrice", alias = "avgPrice")]
    pub traded_price: Option<f64>,
    #[serde(default, rename = "productType")]
    pub product_type: Option<String>,
    #[serde(default, rename = "orderTag")]
    pub order_tag: Option<String>,
    #[serde(default)]
    pub message: Option<String>,
}

impl OrderUpdate {
    /// Key identifying a unique lifecycle transition, used to suppress
    /// duplicates replayed by Fyers after a reconnect.
    pub fn dedupe_key(&self) -> String {
        format!(
            "{}:{}:{}",
            self.id,
            self.status,
            self.filled_qty.unwrap_or(0.0)
        )
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct PositionUpdate {
    pub symbol: String,
    #[serde(rename = "netQty")]
    pub net_qty: f64,
    #[serde(default, rename = "netAvg")]
    pub net_avg: Option<f64>,
    #[serde(default)]
    pub realized_profit: Option<f64>,
    #[serde(default)]
    pub unrealized_profit: Option<f64>,
    #[serde(default, rename = "productType")]
    pub product_type: Option<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct TradeUpdate {
    pub id: String,
    #[serde(rename = "orderNumber")]
    pub order_number: String,
    pub symbol: String,
    #[serde(rename = "tradedQty")]
    pub traded_qty: f64,
    #[serde(rename = "tradePrice")]
    pub trade_price: f64,
    #[serde(default)]
    pub side: Option<i64>,
}

/// Fyers history candles arrive as positional arrays:
/// `[epoch, open, high, low, close, volume]`.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Candle(pub i64, pub f64, pub f64, pub f64, pub f64, pub f64);

impl Candle {
    pub fn timestamp(&self) -> i64 { self.0 }
    pub fn open(&self) -> f64 { self.1 }
    pub fn high(&self) -> f64 { self.2 }
    pub fn low(&self) -> f64 { self.3 }
    pub fn close(&self) -> f64 { self.4 }
    pub fn volume(&self) -> f64 { self.5 }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct DepthLevel {
    pub price: f64,
    #[serde(alias = "qty")]
    pub volume: f64,
    #[serde(default)]
    pub ord: Option<i64>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct MarketDepth {
    #[serde(default)]
    pub symbol: Option<String>,
    #[serde(default)]
    pub bids: Vec<DepthLevel>,
    #[serde(default, alias = "asks")]
    pub ask: Vec<DepthLevel>,
    #[serde(default, alias = "tt")]
    pub timestamp: Option<i64>,
}
