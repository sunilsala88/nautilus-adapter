use std::env;

#[derive(Clone, Debug)]
pub struct Credentials {
    pub client_id: String,
    pub access_token: String,
}

impl Credentials {
    pub fn new(client_id: impl Into<String>, access_token: impl Into<String>) -> Self {
        Self { client_id: client_id.into(), access_token: access_token.into() }
    }

    pub fn from_env() -> Result<Self, String> {
        Ok(Self {
            client_id: env::var("FYERS_CLIENT_ID").unwrap_or_default(),
            access_token: env::var("FYERS_ACCESS_TOKEN")
                .map_err(|_| "FYERS_ACCESS_TOKEN is required".to_string())?,
        })
    }

    /// Fyers expects `Authorization: <client_id>:<access_token>`.
    pub fn authorization(&self) -> String {
        if self.client_id.is_empty() {
            self.access_token.clone()
        } else {
            format!("{}:{}", self.client_id, self.access_token)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn authorization_joins_client_id_and_token() {
        let creds = Credentials::new("ABCD1234-100", "tok");
        assert_eq!(creds.authorization(), "ABCD1234-100:tok");
    }

    #[test]
    fn authorization_without_client_id_is_bare_token() {
        let creds = Credentials::new("", "tok");
        assert_eq!(creds.authorization(), "tok");
    }
}
