//! Carrier Layer — Physical Medium Abstraction
//!
//! Ferens — the "bearer" or "carrier" of waves.
//!
//! Different carriers transport waves through different media:
//! - libp2p gossipsub (primary P2P mesh)
//! - HTTP/HTTPS (fallback, CDN-compatible)
//! - WebSocket (persistent real-time)
//! - DNS TXT (ionospheric reflection — slow but universal)

use crate::wave::Wave;
use async_trait::async_trait;

/// A carrier transports waves through a specific medium
#[async_trait]
pub trait Carrier: Send + Sync {
    /// Start the carrier (listen for incoming waves)
    async fn start(&self) -> anyhow::Result<()>;
    /// Transmit a wave through this carrier
    async fn transmit(&self, wave: Wave) -> anyhow::Result<()>;
    /// Stop the carrier
    async fn stop(&self) -> anyhow::Result<()>;
    /// Carrier name
    fn name(&self) -> &'static str;
}

pub mod libp2p;
pub mod http;
pub mod websocket;
pub mod dns;
