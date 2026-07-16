//! Data-socket client state: subscriptions with per-symbol modes so they can
//! be restored after a reconnect.  Transport I/O is provided by the host.

use std::collections::BTreeMap;

use super::messages::{Connect, Subscribe};
use crate::common::{credential::Credentials, urls::DATA_WS};

#[derive(Clone, Debug)]
pub struct FyersDataWsClient {
    pub credentials: Credentials,
    pub url: String,
    modes: BTreeMap<String, u8>,
}

impl FyersDataWsClient {
    pub fn new(credentials: Credentials) -> Self {
        Self { credentials, url: DATA_WS.into(), modes: BTreeMap::new() }
    }

    pub fn connect_message(&self) -> Connect {
        Connect::new(self.credentials.authorization())
    }

    /// Register symbols and return the subscribe message to send.
    pub fn subscribe(&mut self, symbols: impl IntoIterator<Item = String>, mode: u8) -> Subscribe {
        let symbols: Vec<String> = symbols.into_iter().collect();
        for symbol in &symbols {
            let entry = self.modes.entry(symbol.clone()).or_insert(mode);
            *entry = (*entry).max(mode); // full depth supersedes lite
        }
        Subscribe::new(symbols, mode)
    }

    /// Deregister symbols and return the unsubscribe message to send.
    pub fn unsubscribe(&mut self, symbols: impl IntoIterator<Item = String>, mode: u8) -> Subscribe {
        let symbols: Vec<String> = symbols.into_iter().collect();
        for symbol in &symbols {
            self.modes.remove(symbol);
        }
        Subscribe::unsubscribe(symbols, mode)
    }

    pub fn subscriptions(&self) -> Vec<String> {
        self.modes.keys().cloned().collect()
    }

    /// Messages to replay after a reconnect, grouped by mode.
    pub fn restore_messages(&self) -> Vec<Subscribe> {
        let mut by_mode: BTreeMap<u8, Vec<String>> = BTreeMap::new();
        for (symbol, mode) in &self.modes {
            by_mode.entry(*mode).or_default().push(symbol.clone());
        }
        by_mode
            .into_iter()
            .map(|(mode, symbols)| Subscribe::new(symbols, mode))
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn subscriptions_are_restorable_by_mode() {
        let mut client = FyersDataWsClient::new(Credentials::new("ID-100", "tok"));
        client.subscribe(vec!["NSE:SBIN-EQ".into()], 2);
        client.subscribe(vec!["NSE:NIFTY25JUL25000CE".into()], 3);
        let restore = client.restore_messages();
        assert_eq!(restore.len(), 2);
        assert_eq!(restore[0].mode, 2);
        assert_eq!(restore[0].symbols, vec!["NSE:SBIN-EQ".to_string()]);
        assert_eq!(restore[1].mode, 3);
    }

    #[test]
    fn mode_upgrades_but_never_downgrades() {
        let mut client = FyersDataWsClient::new(Credentials::new("ID-100", "tok"));
        client.subscribe(vec!["NSE:SBIN-EQ".into()], 3);
        client.subscribe(vec!["NSE:SBIN-EQ".into()], 1);
        assert_eq!(client.restore_messages()[0].mode, 3);
    }

    #[test]
    fn unsubscribe_removes_symbol() {
        let mut client = FyersDataWsClient::new(Credentials::new("ID-100", "tok"));
        client.subscribe(vec!["NSE:SBIN-EQ".into()], 1);
        let message = client.unsubscribe(vec!["NSE:SBIN-EQ".into()], 1);
        assert_eq!(message.message_type, "UNSUB_L2");
        assert!(client.subscriptions().is_empty());
    }

    #[test]
    fn subscribe_message_serializes_to_fyers_wire_format() {
        let mut client = FyersDataWsClient::new(Credentials::new("ID-100", "tok"));
        let message = client.subscribe(vec!["NSE:SBIN-EQ".into()], 1);
        let value = serde_json::to_value(&message).unwrap();
        assert_eq!(value["T"], "SUB_L2");
        assert_eq!(value["L2LIST"][0], "NSE:SBIN-EQ");
        assert_eq!(value["SUB_T"], 1);
    }
}
