//! Order-socket client state: connect/subscribe messages plus replay
//! deduplication (`WsDispatchState` in the adapter plan).

use std::collections::{HashSet, VecDeque};

use crate::common::{credential::Credentials, urls::ORDER_WS};
use crate::websocket::messages::Connect;
use crate::websocket_orders::messages::SubscribeOrders;

#[derive(Clone, Debug)]
pub struct FyersOrderWsClient {
    pub credentials: Credentials,
    pub url: String,
    seen: HashSet<String>,
    order: VecDeque<String>,
    max_seen: usize,
}

impl FyersOrderWsClient {
    pub fn new(credentials: Credentials) -> Self {
        Self {
            credentials,
            url: ORDER_WS.into(),
            seen: HashSet::new(),
            order: VecDeque::new(),
            max_seen: 100_000,
        }
    }

    pub fn connect_message(&self) -> Connect {
        Connect::new(self.credentials.authorization())
    }

    pub fn subscribe_message(&self) -> SubscribeOrders {
        SubscribeOrders::all()
    }

    /// Returns true the first time an event key is seen; false for replays.
    pub fn accept_once(&mut self, event_key: &str) -> bool {
        if !self.seen.insert(event_key.to_string()) {
            return false;
        }
        self.order.push_back(event_key.to_string());
        if self.order.len() > self.max_seen {
            if let Some(oldest) = self.order.pop_front() {
                self.seen.remove(&oldest);
            }
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accept_once_suppresses_replays() {
        let mut client = FyersOrderWsClient::new(Credentials::new("ID-100", "tok"));
        assert!(client.accept_once("order-1:2:10"));
        assert!(!client.accept_once("order-1:2:10"));
        assert!(client.accept_once("order-1:2:20"));
    }

    #[test]
    fn subscribe_message_covers_all_topics() {
        let client = FyersOrderWsClient::new(Credentials::new("ID-100", "tok"));
        let value = serde_json::to_value(client.subscribe_message()).unwrap();
        assert_eq!(value["T"], "SUB_ORD");
        assert_eq!(value["SLIST"].as_array().unwrap().len(), 3);
    }
}
