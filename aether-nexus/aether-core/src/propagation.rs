//! Wave Propagation Engine
//!
//! Propagatio Undae — the rules by which waves travel through the Aether.
//!
//! Principles (Leges Propagationis):
//! 1. Nocere Nemo — a wave does not modify the relay system
//! 2. Volvere Undam — each node decrements TTL (attenuation)
//! 3. Meminisse — nodes remember wave_ids to prevent duplicate propagation
//! 4. Audire Omnes — all nodes on the path see the wave (not just subscribers)
//! 5. Respondere Libere — recipients may respond freely, but are not compelled

use crate::crypto::{verify, HorsMerklePublicKey};
use crate::wave::{Wave, WaveError};
use dashmap::DashSet;
use std::sync::Arc;
use tokio::sync::{broadcast, RwLock};
use tracing::{debug, info, warn};

/// Propagation engine — the "medium" through which waves travel
pub struct PropagationEngine {
    /// Seen wave IDs (cache to prevent loops)
    seen_waves: Arc<DashSet<[u8; 32]>>,
    /// Known public keys for verification (key registry)
    known_keys: Arc<RwLock<Vec<HorsMerklePublicKey>>>,
    /// Broadcast channel — waves to be retransmitted to all carriers
    outbound: broadcast::Sender<Wave>,
    /// Inbound channel — waves received from carriers
    inbound: broadcast::Receiver<Wave>,
    /// Callbacks for tuned frequencies
    tuners: Arc<RwLock<Vec<Box<dyn Tuner + Send + Sync>>>>,
    /// Maximum seen waves cache size
    max_seen: usize,
    /// Statistics
    stats: Arc<RwLock<PropagationStats>>,
}

/// Tuner interface — something that "listens" to specific frequencies
#[async_trait::async_trait]
pub trait Tuner: Send + Sync {
    /// The frequency this tuner is tuned to
    fn frequency(&self) -> [u8; 32];
    /// Called when a matching wave is received
    async fn receive(&self, wave: &Wave);
    /// Bandwidth tolerance (0 = exact match only)
    fn bandwidth(&self) -> f64;
}

/// Propagation statistics
#[derive(Debug, Default, Clone)]
pub struct PropagationStats {
    pub waves_received: u64,
    pub waves_relayed: u64,
    pub waves_dropped_expired: u64,
    pub waves_dropped_duplicate: u64,
    pub waves_dropped_invalid: u64,
    pub waves_delivered: u64,
}

impl PropagationEngine {
    pub fn new(
        outbound: broadcast::Sender<Wave>,
        inbound: broadcast::Receiver<Wave>,
    ) -> Self {
        Self {
            seen_waves: Arc::new(DashSet::new()),
            known_keys: Arc::new(RwLock::new(Vec::new())),
            outbound,
            inbound,
            tuners: Arc::new(RwLock::new(Vec::new())),
            max_seen: 100_000,
            stats: Arc::new(RwLock::new(PropagationStats::default())),
        }
    }

    /// Register a public key for signature verification
    pub async fn register_key(&self, key: HorsMerklePublicKey) {
        self.known_keys.write().await.push(key);
    }

    /// Add a tuner
    pub async fn add_tuner(&self, tuner: Box<dyn Tuner>) {
        self.tuners.write().await.push(tuner);
    }

    /// Process a received wave
    pub async fn process_wave(&self, wave: Wave) -> Result<bool, WaveError> {
        let mut stats = self.stats.write().await;
        stats.waves_received += 1;
        drop(stats);

        // 1. Check version
        if wave.version != crate::wave::WAVE_VERSION {
            warn!("Wave version mismatch: {}", wave.version);
            return Ok(false);
        }

        // 2. Check expiry (5 minute window)
        if wave.is_expired() {
            let mut stats = self.stats.write().await;
            stats.waves_dropped_expired += 1;
            return Ok(false);
        }

        // 3. Check payload integrity
        if !wave.verify_payload() {
            warn!("Wave payload integrity check failed: {}", hex::encode(wave.wave_id));
            let mut stats = self.stats.write().await;
            stats.waves_dropped_invalid += 1;
            return Ok(false);
        }

        // 4. Check for duplicates (Meminisse)
        if self.seen_waves.contains(&wave.wave_id) {
            let mut stats = self.stats.write().await;
            stats.waves_dropped_duplicate += 1;
            return Ok(false);
        }
        self.seen_waves.insert(wave.wave_id);

        // Prune seen waves if too many
        if self.seen_waves.len() > self.max_seen {
            // DashSet doesn't support easy pruning, so we clear oldest periodically
            // In production, use an LRU cache
        }

        // 5. Verify signature (if we know the key)
        let keys = self.known_keys.read().await;
        let mut verified = false;
        for key in keys.iter() {
            if let Ok(true) = verify(key, &wave.canonical_bytes()?, &wave.signature) {
                verified = true;
                break;
            }
        }
        drop(keys);

        // Allow unverified waves (like public radio — anyone can transmit)
        // But log it
        if !verified && !self.known_keys.read().await.is_empty() {
            debug!("Wave from unknown key: {}", hex::encode(wave.public_key));
        }

        // 6. Deliver to tuned receivers (Audire Omnes + Tonus Determinat)
        let tuners = self.tuners.read().await;
        for tuner in tuners.iter() {
            if Self::frequency_match(tuner.frequency(), wave.frequency, tuner.bandwidth()) {
                tuner.receive(&wave).await;
                let mut stats = self.stats.write().await;
                stats.waves_delivered += 1;
            }
        }
        drop(tuners);

        // 7. Attenuate and relay (Volvere Undam)
        let mut wave = wave;
        if wave.attenuate() {
            let _ = self.outbound.send(wave);
            let mut stats = self.stats.write().await;
            stats.waves_relayed += 1;
            Ok(true)
        } else {
            // Wave fully attenuated
            Ok(false)
        }
    }

    /// Check if frequencies match (with bandwidth tolerance)
    fn frequency_match(tuned: [u8; 32], incoming: [u8; 32], bandwidth: f64) -> bool {
        if bandwidth == 0.0 {
            return tuned == incoming;
        }

        // Calculate Hamming distance as "frequency difference"
        let mut diff = 0u32;
        for i in 0..32 {
            diff += (tuned[i] ^ incoming[i]).count_ones();
        }

        let max_bits = 256.0;
        let normalized_diff = diff as f64 / max_bits;
        normalized_diff <= bandwidth
    }

    /// Run the propagation loop
    pub async fn run(mut self) {
        info!("Propagation engine started — Aether Nexus v{}", crate::wave::WAVE_VERSION);

        while let Ok(wave) = self.inbound.recv().await {
            if let Err(e) = self.process_wave(wave).await {
                warn!("Wave processing error: {}", e);
            }
        }
    }

    /// Get current statistics
    pub async fn stats(&self) -> PropagationStats {
        self.stats.read().await.clone()
    }
}
