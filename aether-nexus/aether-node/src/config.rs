//! Node Configuration

use aether_core::tuner::TuningConfig;
use serde::{Deserialize, Serialize};
use std::path::PathBuf;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct NodeConfig {
    /// Node identity (optional, generates new if absent)
    pub identity: Option<PathBuf>,
    /// Listen addresses for carriers
    pub listen: ListenConfig,
    /// Bootstrap peers
    pub bootstrap: Vec<String>,
    /// Tuning configurations
    pub tunings: Vec<TuningConfig>,
    /// Relay mode (publicly accessible)
    pub relay_mode: bool,
    /// Metrics endpoint
    pub metrics: Option<String>,
    /// Log level
    pub log_level: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ListenConfig {
    /// libp2p listen address
    pub libp2p: Vec<String>,
    /// HTTP listen address
    pub http: String,
    /// WebSocket listen address
    pub websocket: String,
}

impl Default for NodeConfig {
    fn default() -> Self {
        Self {
            identity: None,
            listen: ListenConfig {
                libp2p: vec![
                    "/ip4/0.0.0.0/tcp/0".to_string(),
                    "/ip4/0.0.0.0/udp/0/quic-v1".to_string(),
                ],
                http: "0.0.0.0:8080".to_string(),
                websocket: "0.0.0.0:8081".to_string(),
            },
            bootstrap: vec![],
            tunings: vec![],
            relay_mode: false,
            metrics: Some("0.0.0.0:9090".to_string()),
            log_level: "info".to_string(),
        }
    }
}
