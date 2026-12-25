//! Tuner — Frequency Matching and Demodulation
//!
//! Tonus Recognitio — the art of "tuning in" to specific frequencies.
//!
//! Like a radio receiver, a Tuner listens to the ambient spectrum
//! and demodulates only the waves matching its tuning parameters.

use crate::propagation::Tuner as TunerTrait;
use crate::wave::{Wave, WaveError, Modulation};
use async_trait::async_trait;
use serde::{Serialize, Deserialize};
use sha3::{Sha3_256, Digest};
use tracing::{debug, info};

/// Tuning configuration — how a receiver is "tuned"
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct TuningConfig {
    /// Human-readable frequency name (e.g., "nova-genesis-v7")
    pub name: String,
    /// The actual frequency hash (or None to derive from name)
    pub frequency: Option<[u8; 32]>,
    /// Bandwidth tolerance (0.0 = exact match, 0.1 = 10% Hamming distance)
    pub bandwidth: f64,
    /// Expected modulation
    pub modulation: Option<Modulation>,
    /// Callback endpoint or handler
    pub handler: TunerHandler,
}

/// Handler type for received waves
#[derive(Clone, Debug, Serialize, Deserialize)]
pub enum TunerHandler {
    /// Log to stdout
    Log,
    /// HTTP POST callback
    HttpPost(String),
    /// WebSocket push
    WebSocket(String),
    /// File append
    File(String),
    /// Custom (in-code)
    Custom,
}

/// Simple frequency tuner
pub struct FrequencyTuner {
    config: TuningConfig,
    frequency: [u8; 32],
}

impl FrequencyTuner {
    pub fn new(config: TuningConfig) -> Self {
        let frequency = config.frequency.unwrap_or_else(|| {
            Self::hash_frequency(&config.name)
        });
        Self { config, frequency }
    }

    /// Derive frequency hash from human-readable name
    pub fn hash_frequency(name: &str) -> [u8; 32] {
        let mut hasher = Sha3_256::new();
        hasher.update(name.as_bytes());
        hasher.finalize().into()
    }

    pub fn config(&self) -> &TuningConfig {
        &self.config
    }
}

#[async_trait]
impl TunerTrait for FrequencyTuner {
    fn frequency(&self) -> [u8; 32] {
        self.frequency
    }

    fn bandwidth(&self) -> f64 {
        self.config.bandwidth
    }

    async fn receive(&self, wave: &Wave) {
        // Check modulation match if specified
        if let Some(expected) = &self.config.modulation {
            if *expected != wave.metadata.modulation {
                return;
            }
        }

        match &self.config.handler {
            TunerHandler::Log => {
                info!(
                    "[TUNER:{}] Received wave {} | TTL:{} | Priority:{:?} | Payload:{} bytes",
                    self.config.name,
                    hex::encode(&wave.wave_id[..8]),
                    wave.ttl,
                    wave.metadata.priority,
                    wave.payload.len()
                );
            }
            TunerHandler::HttpPost(url) => {
                debug!("HTTP POST to {} for wave {}", url, hex::encode(&wave.wave_id[..8]));
            }
            TunerHandler::WebSocket(addr) => {
                debug!("WebSocket push to {} for wave {}", addr, hex::encode(&wave.wave_id[..8]));
            }
            TunerHandler::File(path) => {
                let line = format!(
                    "{} | {} | {} | {}\n",
                    chrono::Utc::now().to_rfc3339(),
                    hex::encode(&wave.wave_id[..8]),
                    hex::encode(&wave.frequency[..8]),
                    base64::encode(&wave.payload)
                );
                if let Err(e) = tokio::fs::OpenOptions::new()
                    .append(true)
                    .create(true)
                    .open(path)
                    .await
                {
                    debug!("File write error: {}", e);
                }
            }
            TunerHandler::Custom => {
                // User-defined handler
            }
        }
    }
}
