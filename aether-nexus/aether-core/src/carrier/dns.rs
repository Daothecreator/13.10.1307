//! DNS TXT Carrier
//!
//! "Ionospheric reflection" — waves are announced via DNS TXT records.
//! Slow, high latency, but universally accessible through any DNS resolver.
//! No direct connection needed.

use crate::carrier::Carrier;
use crate::wave::Wave;
use async_trait::async_trait;
use tracing::{debug, info, warn};

const AETHER_DOMAIN: &str = "_aether-nexus";

pub struct DnsCarrier {
    domain: String,
    inbound: broadcast::Sender<Wave>,
}

impl DnsCarrier {
    pub fn new(
        domain: String,
        inbound: broadcast::Sender<Wave>,
    ) -> Self {
        Self { domain, inbound }
    }
}

#[async_trait]
impl Carrier for DnsCarrier {
    fn name(&self) -> &'static str {
        "dns-txt"
    }

    async fn start(&self) -> anyhow::Result<()> {
        info!("DNS carrier initialized for domain: {}", self.domain);
        // In production: periodically poll TXT records, resolve wave IDs,
        // fetch full waves via HTTP fallback
        Ok(())
    }

    async fn transmit(&self, wave: Wave) -> anyhow::Result<()> {
        debug!("DNS transmit for wave {}", hex::encode(&wave.wave_id[..8]));
        // In production: update DNS TXT record with wave_id
        // This requires DNS API access (Cloudflare, Route53, etc.)
        Ok(())
    }

    async fn stop(&self) -> anyhow::Result<()> {
        Ok(())
    }
}
