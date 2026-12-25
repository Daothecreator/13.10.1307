//! HTTP/HTTPS Carrier
//!
//! Fallback carrier using HTTP POST for wave transmission
//! and SSE (Server-Sent Events) or long-polling for reception.
//! Compatible with CDN edge nodes.

use crate::carrier::Carrier;
use crate::wave::Wave;
use async_trait::async_trait;
use axum::{
    routing::{post, get},
    extract::State,
    response::IntoResponse,
    Json, Router,
};
use std::sync::Arc;
use tokio::sync::{broadcast, RwLock};
use tower_http::cors::CorsLayer;
use tracing::{debug, error, info, warn};
use serde_json::json;

#[derive(Clone)]
pub struct HttpCarrierState {
    inbound: broadcast::Sender<Wave>,
    peers: Arc<RwLock<Vec<String>>>,
    listen_addr: String,
}

pub struct HttpCarrier {
    state: HttpCarrierState,
}

impl HttpCarrier {
    pub fn new(
        inbound: broadcast::Sender<Wave>,
        listen_addr: String,
    ) -> Self {
        Self {
            state: HttpCarrierState {
                inbound,
                peers: Arc::new(RwLock::new(Vec::new())),
                listen_addr,
            },
        }
    }

    pub async fn add_peer(&self, url: String) {
        self.state.peers.write().await.push(url);
    }
}

#[async_trait]
impl Carrier for HttpCarrier {
    fn name(&self) -> &'static str {
        "http-https"
    }

    async fn start(&self) -> anyhow::Result<()> {
        let state = self.state.clone();

        let app = Router::new()
            .route("/aether/v1/wave", post(receive_wave))
            .route("/aether/v1/health", get(health_check))
            .route("/aether/v1/spectrum", get(spectrum_handler))
            .layer(CorsLayer::permissive())
            .with_state(state.clone());

        let listener = tokio::net::TcpListener::bind(&state.listen_addr).await?;
        info!("HTTP carrier listening on {}", state.listen_addr);

        tokio::spawn(async move {
            if let Err(e) = axum::serve(listener, app).await {
                error!("HTTP server error: {}", e);
            }
        });

        Ok(())
    }

    async fn transmit(&self, wave: Wave) -> anyhow::Result<()> {
        let peers = self.state.peers.read().await.clone();
        let json = wave.to_json()?;

        let client = reqwest::Client::new();
        for peer in peers {
            let res = client
                .post(&format!("{}/aether/v1/wave", peer))
                .header("Content-Type", "application/json")
                .body(json.clone())
                .send()
                .await;

            match res {
                Ok(r) => debug!("Wave transmitted to {}: status {}", peer, r.status()),
                Err(e) => warn!("Failed to transmit to {}: {}", peer, e),
            }
        }

        Ok(())
    }

    async fn stop(&self) -> anyhow::Result<()> {
        Ok(())
    }
}

async fn receive_wave(
    State(state): State<HttpCarrierState>,
    Json(wave): Json<Wave>,
) -> impl IntoResponse {
    debug!("Received wave via HTTP: {}", hex::encode(&wave.wave_id[..8]));
    match state.inbound.send(wave) {
        Ok(_) => axum::Json(json!({"status": "received"})),
        Err(e) => {
            error!("Failed to broadcast wave: {}", e);
            axum::Json(json!({"status": "error", "message": e.to_string()}))
        }
    }
}

async fn health_check() -> impl IntoResponse {
    axum::Json(json!({"status": "ok", "carrier": "http-https"}))
}

async fn spectrum_handler() -> impl IntoResponse {
    axum::Json(json!({"status": "ok", "note": "Spectrum data available via node API"}))
}
