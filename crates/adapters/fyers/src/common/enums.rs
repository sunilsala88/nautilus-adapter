//! Fyers-specific enums with conversions from the wire codes.

use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "UPPERCASE")]
pub enum OrderStatus {
    Cancelled,
    Traded,
    Transit,
    Rejected,
    Pending,
    Unknown,
}

impl OrderStatus {
    pub fn from_code(code: i64) -> Self {
        match code {
            1 => Self::Cancelled,
            2 => Self::Traded,
            4 => Self::Transit,
            5 => Self::Rejected,
            6 => Self::Pending,
            _ => Self::Unknown,
        }
    }
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "UPPERCASE")]
pub enum Side {
    Buy,
    Sell,
}

impl Side {
    pub fn from_code(code: i64) -> Option<Self> {
        match code {
            1 => Some(Self::Buy),
            -1 => Some(Self::Sell),
            _ => None,
        }
    }

    pub fn code(self) -> i64 {
        match self {
            Self::Buy => 1,
            Self::Sell => -1,
        }
    }
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum OrderType {
    Limit,
    Market,
    Stop,
    StopLimit,
}

impl OrderType {
    pub fn from_code(code: i64) -> Option<Self> {
        match code {
            1 => Some(Self::Limit),
            2 => Some(Self::Market),
            3 => Some(Self::Stop),
            4 => Some(Self::StopLimit),
            _ => None,
        }
    }

    pub fn code(self) -> i64 {
        match self {
            Self::Limit => 1,
            Self::Market => 2,
            Self::Stop => 3,
            Self::StopLimit => 4,
        }
    }
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "UPPERCASE")]
pub enum ProductType {
    Intraday,
    Cnc,
    Margin,
    Co,
    Bo,
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum SubscriptionMode {
    Lite = 1,
    Quote = 2,
    Full = 3,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn order_status_codes_round_trip() {
        assert_eq!(OrderStatus::from_code(1), OrderStatus::Cancelled);
        assert_eq!(OrderStatus::from_code(2), OrderStatus::Traded);
        assert_eq!(OrderStatus::from_code(5), OrderStatus::Rejected);
        assert_eq!(OrderStatus::from_code(6), OrderStatus::Pending);
        assert_eq!(OrderStatus::from_code(99), OrderStatus::Unknown);
    }

    #[test]
    fn side_codes() {
        assert_eq!(Side::from_code(1), Some(Side::Buy));
        assert_eq!(Side::from_code(-1), Some(Side::Sell));
        assert_eq!(Side::Buy.code(), 1);
        assert_eq!(Side::from_code(0), None);
    }

    #[test]
    fn order_type_codes() {
        assert_eq!(OrderType::from_code(1), Some(OrderType::Limit));
        assert_eq!(OrderType::from_code(4), Some(OrderType::StopLimit));
        assert_eq!(OrderType::Market.code(), 2);
    }
}
