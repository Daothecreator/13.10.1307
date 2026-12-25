//! Aether Wave — Digital Radio Signal
//!
//! Radio in mundo digitali: non via, sed unda.
//! Non notificatio, sed signum. Non coactio, sed libertas.
//!
//! A Wave is the fundamental unit of the Aether protocol.
//! It propagates through the network like an electromagnetic wave:
//! - It does not target specific recipients (no routing table)
//! - It is visible to all nodes on its path (ambient spectrum)
//! - Only tuned receivers demodulate its payload
//! - It attenuates with TTL (time-to-live hops)
//! - It carries a signature for authenticity (HORS-Merkle, post-quantum)

use crate::crypto::HorsMerkleSignature;
use serde::{Deserialize, Serialize};
use sha3::{Digest, Sha3_256};
use chrono::Utc;
use uuid::Uuid;

/// Maximum payload size (1MB — like physical radio bandwidth limit)
pub const MAX_PAYLOAD_SIZE: usize = 1_048_576;

/// Default TTL (hops before attenuation to zero)
pub const DEFAULT_TTL: u8 = 64;

/// Wave protocol version
pub const WAVE_VERSION: u8 = 1;

/// A digital radio wave propagating through the Aether network.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, Hash)]
pub struct Wave {
    /// Protocol version
    pub version: u8,
    /// Unique wave identifier (UUIDv7 → SHA3-256)
    /// Prevents replay attacks and duplicate propagation
    pub wave_id: [u8; 32],
    /// Parent wave ID for harmonic responses (echo/reply waves)
    /// None for original transmissions
    pub parent_wave: Option<[u8; 32]>,
    /// Frequency hash — tuning parameter
    /// SHA3-256(tuning_params) — "the channel" or "carrier frequency"
    pub frequency: [u8; 32],
    /// Time-to-live (hops remaining, like attenuation in physical media)
    pub ttl: u8,
    /// Timestamp (unix nanoseconds) — prevents stale wave propagation
    pub timestamp: u64,
    /// SHA3-256 of payload — integrity check
    pub payload_hash: [u8; 32],
    /// The signal parameters / data (the "modulated" content)
    pub payload: Vec<u8>,
    /// HORS-Merkle signature (post-quantum, from memory 29)
    pub signature: HorsMerkleSignature,
    /// Public key of transmitter (Ed25519 or PQ pubkey hash)
    pub public_key: [u8; 32],
    /// Wave metadata
    pub metadata: WaveMetadata,
}

/// Metadata attached to each wave
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, Hash, Default)]
pub struct WaveMetadata {
    /// Modulation scheme used for payload
    pub modulation: Modulation,
    /// Priority level (like QOS in radio)
    pub priority: Priority,
    /// Geographic hint (optional, for regional filtering)
    pub geo_hint: Option<String>,
    /// Application-specific tags
    pub tags: Vec<String>,
}

/// Modulation schemes (how payload is encoded)
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, Hash, Default)]
pub enum Modulation {
    /// Raw binary payload
    #[default]
    Raw,
    /// JSON-encoded parameters
    Json,
    /// CBOR-encoded (compact binary)
    Cbor,
    /// Encrypted payload (requires pre-shared key)
    Encrypted,
}

/// Priority levels (like QOS)
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, Hash, Default)]
pub enum Priority {
    /// Background chatter
    Background,
    /// Normal traffic
    #[default]
    Normal,
    /// Important signal
    High,
    /// Critical / emergency
    Critical,
}

impl Wave {
    /// Create a new wave (transmission)
    pub fn new(
        frequency: [u8; 32],
        payload: Vec<u8>,
        public_key: [u8; 32],
        signature: HorsMerkleSignature,
    ) -> Result<Self, WaveError> {
        if payload.len() > MAX_PAYLOAD_SIZE {
            return Err(WaveError::PayloadTooLarge(payload.len()));
        }

        let timestamp = Utc::now().timestamp_nanos_opt().unwrap_or(0) as u64;
        let wave_id = Self::generate_wave_id(&frequency, &payload, timestamp);
        let payload_hash = Self::hash_payload(&payload);

        Ok(Wave {
            version: WAVE_VERSION,
            wave_id,
            parent_wave: None,
            frequency,
            ttl: DEFAULT_TTL,
            timestamp,
            payload_hash,
            payload,
            signature,
            public_key,
            metadata: WaveMetadata::default(),
        })
    }

    /// Generate unique wave ID from content and time
    /// Uses UUIDv7 for time-ordering + SHA3-256 for uniqueness
    fn generate_wave_id(frequency: &[u8; 32], payload: &[u8], timestamp: u64) -> [u8; 32] {
        let uuid = Uuid::new_v7(uuid::NoContext);
        let mut hasher = Sha3_256::new();
        hasher.update(uuid.as_bytes());
        hasher.update(frequency);
        hasher.update(&timestamp.to_be_bytes());
        hasher.update(payload);
        hasher.finalize().into()
    }

    /// Hash payload for integrity
    fn hash_payload(payload: &[u8]) -> [u8; 32] {
        let mut hasher = Sha3_256::new();
        hasher.update(payload);
        hasher.finalize().into()
    }

    /// Verify payload integrity
    pub fn verify_payload(&self) -> bool {
        self.payload_hash == Self::hash_payload(&self.payload)
    }

    /// Check if wave is expired (older than 5 minutes)
    pub fn is_expired(&self) -> bool {
        let now = Utc::now().timestamp_nanos_opt().unwrap_or(0) as u64;
        let five_minutes_ns = 5 * 60 * 1_000_000_000u64;
        now.saturating_sub(self.timestamp) > five_minutes_ns
    }

    /// Attenuate the wave (decrement TTL)
    /// Returns false if wave has fully attenuated
    pub fn attenuate(&mut self) -> bool {
        if self.ttl == 0 {
            false
        } else {
            self.ttl -= 1;
            true
        }
    }

    /// Create a harmonic response wave (reply)
    pub fn harmonic_response(
        &self,
        response_payload: Vec<u8>,
        public_key: [u8; 32],
        signature: HorsMerkleSignature,
    ) -> Result<Self, WaveError> {
        let mut wave = Self::new(self.frequency, response_payload, public_key, signature)?;
        wave.parent_wave = Some(self.wave_id);
        Ok(wave)
    }

    /// Serialize to bytes (CBOR for compactness)
    pub fn to_bytes(&self) -> Result<Vec<u8>, WaveError> {
        serde_cbor::to_vec(self).map_err(|e| WaveError::Serialization(e.to_string()))
    }

    /// Deserialize from bytes
    pub fn from_bytes(bytes: &[u8]) -> Result<Self, WaveError> {
        serde_cbor::from_slice(bytes).map_err(|e| WaveError::Serialization(e.to_string()))
    }

    /// Serialize to JSON (for HTTP carrier)
    pub fn to_json(&self) -> Result<String, WaveError> {
        serde_json::to_string(self).map_err(|e| WaveError::Serialization(e.to_string()))
    }

    /// Deserialize from JSON
    pub fn from_json(json: &str) -> Result<Self, WaveError> {
        serde_json::from_str(json).map_err(|e| WaveError::Serialization(e.to_string()))
    }

    /// Serialize for signing/verification (excludes signature field)
    pub fn canonical_bytes(&self) -> Result<Vec<u8>, WaveError> {
        let mut clone = self.clone();
        clone.signature = HorsMerkleSignature::default();
        serde_cbor::to_vec(&clone).map_err(|e| WaveError::Serialization(e.to_string()))
    }
}

/// Errors during wave operations
#[derive(Debug, thiserror::Error)]
pub enum WaveError {
    #[error("Payload too large: {0} bytes (max {1})", .0, MAX_PAYLOAD_SIZE)]
    PayloadTooLarge(usize),
    #[error("Serialization error: {0}")]
    Serialization(String),
    #[error("Invalid wave format: {0}")]
    InvalidFormat(String),
    #[error("Wave expired")]
    Expired,
    #[error("Signature verification failed")]
    InvalidSignature,
}
