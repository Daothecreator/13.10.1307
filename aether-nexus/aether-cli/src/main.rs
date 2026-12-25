//! Aether CLI — Command Line Transceiver

use aether_core::{
    crypto::{generate_keypair, sign, HorsMerkleParams},
    tuner::FrequencyTuner,
    wave::{Wave, WaveMetadata, Modulation, Priority},
};
use clap::{Parser, Subcommand};
use std::path::PathBuf;
use tracing::{info, error};

#[derive(Parser)]
#[command(name = "aether")]
#[command(about = "Digital Radio for the Internet — Aether Nexus CLI")]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Transmit a wave (broadcast signal)
    Transmit {
        /// Frequency name (e.g., "nova-genesis")
        #[arg(short, long)]
        frequency: String,
        /// Payload message or file
        #[arg(short, long)]
        payload: Option<String>,
        /// Payload from file
        #[arg(short, long)]
        file: Option<PathBuf>,
        /// Modulation type
        #[arg(short, long, default_value = "raw")]
        modulation: String,
        /// Priority
        #[arg(short, long, default_value = "normal")]
        priority: String,
        /// Node endpoint
        #[arg(short, long, default_value = "http://localhost:8080")]
        node: String,
    },
    /// Receive waves on a frequency
    Receive {
        /// Frequency name
        #[arg(short, long)]
        frequency: String,
        /// Bandwidth tolerance
        #[arg(short, long, default_value = "0.0")]
        bandwidth: f64,
        /// Output file
        #[arg(short, long)]
        output: Option<PathBuf>,
        /// Node endpoint
        #[arg(short, long, default_value = "http://localhost:8080")]
        node: String,
    },
    /// Show spectrum analyzer
    Spectrum {
        /// Node endpoint
        #[arg(short, long, default_value = "http://localhost:8080")]
        node: String,
        /// Refresh interval
        #[arg(short, long, default_value = "1")]
        interval: u64,
    },
    /// Generate HORS-Merkle keypair
    Keygen {
        /// Output directory
        #[arg(short, long, default_value = ".")]
        output: PathBuf,
        /// HORS parameter t
        #[arg(long, default_value = "10")]
        t: u8,
        /// HORS parameter k
        #[arg(long, default_value = "32")]
        k: usize,
    },
}

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt::init();
    let cli = Cli::parse();

    match cli.command {
        Commands::Transmit { frequency, payload, file, modulation, priority, node } => {
            let payload_bytes = if let Some(f) = file {
                tokio::fs::read(f).await?
            } else if let Some(p) = payload {
                p.into_bytes()
            } else {
                let mut buf = String::new();
                std::io::stdin().read_line(&mut buf)?;
                buf.into_bytes()
            };

            let freq_hash = FrequencyTuner::hash_frequency(&frequency);

            // Generate ephemeral keypair for demo
            let params = HorsMerkleParams::default();
            let (sk, pk) = generate_keypair(&params)?;

            let metadata = WaveMetadata {
                modulation: parse_modulation(&modulation),
                priority: parse_priority(&priority),
                geo_hint: None,
                tags: vec!["cli-transmit".to_string()],
            };

            let mut wave = Wave::new(freq_hash, payload_bytes, pk.root, HorsMerkleSignature::default())?;
            wave.metadata = metadata;

            // Sign
            let sig = sign(&sk, &wave.canonical_bytes()?)?;
            wave.signature = sig;

            // Send to node
            let client = reqwest::Client::new();
            let res = client
                .post(&format!("{}/aether/v1/wave", node))
                .json(&wave)
                .send()
                .await?;

            info!("Transmit status: {}", res.status());
            info!("Wave ID: {}", hex::encode(&wave.wave_id[..8]));
        }
        Commands::Receive { frequency, bandwidth, output, node } => {
            info!("Tuning to frequency: {} (bandwidth: {})", frequency, bandwidth);
            // In production: establish WebSocket or SSE connection to node
            // and filter by frequency
            loop {
                tokio::time::sleep(tokio::time::Duration::from_secs(1)).await;
            }
        }
        Commands::Spectrum { node, interval } => {
            let client = reqwest::Client::new();
            loop {
                let res = client
                    .get(&format!("{}/aether/v1/spectrum", node))
                    .send()
                    .await?;

                if res.status().is_success() {
                    let text = res.text().await?;
                    print!("\x1B[2J\x1B[1;1H"); // Clear screen
                    println!("{}", text);
                }

                tokio::time::sleep(tokio::time::Duration::from_secs(interval)).await;
            }
        }
        Commands::Keygen { output, t, k } => {
            let params = HorsMerkleParams { t, k };
            let (sk, pk) = generate_keypair(&params)?;

            let sk_path = output.join("aether-secret.key");
            let pk_path = output.join("aether-public.key");

            let sk_bytes = serde_json::to_vec(&sk)?;
            let pk_bytes = serde_json::to_vec(&pk)?;

            tokio::fs::write(&sk_path, sk_bytes).await?;
            tokio::fs::write(&pk_path, pk_bytes).await?;

            info!("Keypair generated:");
            info!("  Secret: {}", sk_path.display());
            info!("  Public: {}", pk_path.display());
            info!("  Root: {}", hex::encode(pk.root));
        }
    }

    Ok(())
}

fn parse_modulation(s: &str) -> Modulation {
    match s.to_lowercase().as_str() {
        "json" => Modulation::Json,
        "cbor" => Modulation::Cbor,
        "encrypted" => Modulation::Encrypted,
        _ => Modulation::Raw,
    }
}

fn parse_priority(s: &str) -> Priority {
    match s.to_lowercase().as_str() {
        "background" => Priority::Background,
        "high" => Priority::High,
        "critical" => Priority::Critical,
        _ => Priority::Normal,
    }
}
