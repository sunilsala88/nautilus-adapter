//! Data-socket wire messages.

use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Subscribe {
    #[serde(rename = "T")]
    pub message_type: String,
    #[serde(rename = "L2LIST")]
    pub symbols: Vec<String>,
    #[serde(rename = "SUB_T")]
    pub mode: u8,
}

impl Subscribe {
    pub fn new(symbols: Vec<String>, mode: u8) -> Self {
        Self { message_type: "SUB_L2".into(), symbols, mode }
    }

    pub fn unsubscribe(symbols: Vec<String>, mode: u8) -> Self {
        Self { message_type: "UNSUB_L2".into(), symbols, mode }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Connect {
    #[serde(rename = "T")]
    pub message_type: String,
    #[serde(rename = "TOKEN")]
    pub token: String,
}

impl Connect {
    pub fn new(token: impl Into<String>) -> Self {
        Self { message_type: "CONNECT".into(), token: token.into() }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct MarketData {
    #[serde(default)]
    pub symbol: Option<String>,
    #[serde(default)]
    pub ltp: Option<f64>,
    #[serde(default)]
    pub bid_price: Option<f64>,
    #[serde(default)]
    pub ask_price: Option<f64>,
    #[serde(default)]
    pub last_traded_qty: Option<f64>,
    #[serde(default, alias = "tt", alias = "last_traded_time")]
    pub timestamp: Option<i64>,
    #[serde(default)]
    pub vol_traded_today: Option<i64>,
    #[serde(default)]
    pub open_price: Option<f64>,
    #[serde(default)]
    pub high_price: Option<f64>,
    #[serde(default)]
    pub low_price: Option<f64>,
    #[serde(default)]
    pub prev_close_price: Option<f64>,
}
