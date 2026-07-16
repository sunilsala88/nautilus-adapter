//! Order-socket wire messages.

use serde::{Deserialize, Serialize};

use crate::common::models::{OrderUpdate, PositionUpdate};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SubscribeOrders {
    #[serde(rename = "T")]
    pub message_type: String,
    #[serde(rename = "SLIST")]
    pub topics: Vec<String>,
    #[serde(rename = "SUB_T")]
    pub mode: u8,
}

impl SubscribeOrders {
    pub fn all() -> Self {
        Self {
            message_type: "SUB_ORD".into(),
            topics: vec!["OnOrders".into(), "OnTrades".into(), "OnPositions".into()],
            mode: 1,
        }
    }
}

/// A frame from the order socket: exactly one of the payload fields is set.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct OrderSocketFrame {
    #[serde(default)]
    pub s: Option<String>,
    #[serde(default)]
    pub orders: Option<OrderUpdate>,
    #[serde(default)]
    pub trades: Option<OrderUpdate>,
    #[serde(default)]
    pub positions: Option<PositionUpdate>,
}
