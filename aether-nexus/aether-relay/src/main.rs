//! Aether Relay — Public relay node
//!
//! Relay nodes are always-on, publicly accessible transceivers
//! that bridge different carriers and extend wave propagation.

use aether_node::{config::NodeConfig, node::AetherNode};
use std::path::PathBuf;
use tracing::info;

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt::init();

    let config_path = std::env::args()
        .nth(1)
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("relay-config.yaml"));

    let config = if config_path.exists() {
        let content = tokio::fs::read_to_string(&config_path).await?;
        serde_yaml::from_str(&content)?
    } else {
        let default = NodeConfig {
            relay_mode: true,
            ..NodeConfig::default()
        };
        let yaml = serde_yaml::to_string(&default)?;
        tokio::fs::write(&config_path, yaml).await?;
        default
    };

    info!("Starting Aether Relay");
    info!("Config: {}", config_path.display());

    let mut node = AetherNode::new(config).await?;
    node.start().await?;

    // Keep running
    tokio::signal::ctrl_c().await?;
    info!("Relay shutting down");

    Ok(())
}
