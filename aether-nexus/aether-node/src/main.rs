//! Aether Node — Standalone transceiver binary

use aether_node::{config::NodeConfig, node::AetherNode};
use std::path::PathBuf;
use tracing::info;

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt::init();

    let config_path = std::env::args()
        .nth(1)
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("node-config.yaml"));

    let config = if config_path.exists() {
        let content = tokio::fs::read_to_string(&config_path).await?;
        serde_yaml::from_str(&content)?
    } else {
        let default = NodeConfig::default();
        let yaml = serde_yaml::to_string(&default)?;
        tokio::fs::write(&config_path, yaml).await?;
        default
    };

    info!("Starting Aether Node");
    info!("Config: {}", config_path.display());

    let mut node = AetherNode::new(config).await?;
    node.start().await?;

    // Keep running
    tokio::signal::ctrl_c().await?;
    info!("Node shutting down");

    Ok(())
}
