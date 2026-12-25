//! Spectrum Analyzer — SDR-like analysis of the Aether
//!
//! Like a software-defined radio waterfall display, the Spectrum
//! shows all frequencies currently active in the network.

use crate::wave::Wave;
use dashmap::DashMap;
use std::sync::Arc;
use std::time::{Duration, Instant};
use tokio::time::interval;
use tracing::info;

/// Spectrum entry — what we know about a frequency
#[derive(Clone, Debug, Default)]
pub struct SpectrumEntry {
    /// Number of waves seen on this frequency
    pub wave_count: u64,
    /// Total bytes transmitted
    pub total_bytes: u64,
    /// Last seen timestamp
    pub last_seen: Option<Instant>,
    /// Unique transmitters
    pub transmitters: DashMap<[u8; 32], u64>,
    /// Average TTL at reception
    pub avg_ttl: f64,
}

/// Spectrum analyzer — the "SDR" of the digital aether
pub struct SpectrumAnalyzer {
    /// Frequency map
    spectrum: Arc<DashMap<[u8; 32], SpectrumEntry>>,
    /// Retention time for entries
    retention: Duration,
}

impl SpectrumAnalyzer {
    pub fn new(retention: Duration) -> Self {
        Self {
            spectrum: Arc::new(DashMap::new()),
            retention,
        }
    }

    /// Record a wave in the spectrum
    pub fn record(&self, wave: &Wave) {
        let mut entry = self.spectrum.entry(wave.frequency).or_default();
        entry.wave_count += 1;
        entry.total_bytes += wave.payload.len() as u64;
        entry.last_seen = Some(Instant::now());
        *entry.transmitters.entry(wave.public_key).or_default() += 1;

        // Update rolling average TTL
        let n = entry.wave_count as f64;
        entry.avg_ttl = (entry.avg_ttl * (n - 1.0) + wave.ttl as f64) / n;
    }

    /// Get spectrum entry for a frequency
    pub fn get(&self, frequency: &[u8; 32]) -> Option<SpectrumEntry> {
        self.spectrum.get(frequency).map(|e| e.clone())
    }

    /// Get all active frequencies
    pub fn active_frequencies(&self) -> Vec<([u8; 32], SpectrumEntry)> {
        self.spectrum.iter().map(|e| (*e.key(), e.clone())).collect()
    }

    /// Display waterfall (text-based)
    pub fn waterfall(&self) -> String {
        let mut lines = vec![
            "╔══════════════════════════════════════════════════════════════╗".to_string(),
            "║           AETHER SPECTRUM ANALYZER v0.7.0                   ║".to_string(),
            "╠══════════════════════════════════════════════════════════════╣".to_string(),
            "║ Frequency (first 8 bytes) │ Waves │ Bytes │ AvgTTL │ Txtrs ║".to_string(),
            "╠══════════════════════════════════════════════════════════════╣".to_string(),
        ];

        for (freq, entry) in self.active_frequencies() {
            let line = format!(
                "║ {:24} │ {:5} │ {:5} │ {:6.1} │ {:5} ║",
                hex::encode(&freq[..8]),
                entry.wave_count,
                entry.total_bytes,
                entry.avg_ttl,
                entry.transmitters.len()
            );
            lines.push(line);
        }

        lines.push("╚══════════════════════════════════════════════════════════════╝".to_string());
        lines.join("\n")
    }

    /// Clean old entries
    pub fn clean(&self) {
        let now = Instant::now();
        self.spectrum.retain(|_, entry| {
            match entry.last_seen {
                Some(t) => now.duration_since(t) < self.retention,
                None => false,
            }
        });
    }

    /// Run periodic cleanup
    pub async fn run_cleanup(self: Arc<Self>) {
        let mut ticker = interval(Duration::from_secs(60));
        loop {
            ticker.tick().await;
            self.clean();
        }
    }
}
