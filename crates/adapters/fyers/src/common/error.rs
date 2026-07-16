use thiserror::Error;

#[derive(Debug, Error)]
pub enum FyersError {
    #[error("authentication failed: {0}")] Auth(String),
    #[error("HTTP {status}: {message}")] Http { status: u16, message: String },
    #[error("invalid response: {0}")] Parse(#[from] serde_json::Error),
    #[error("transport error: {0}")] Transport(String),
}

