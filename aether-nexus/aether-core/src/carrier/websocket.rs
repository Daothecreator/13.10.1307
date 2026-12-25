//! WebSocket Carrier
//!
//! Persistent bidirectional carrier for real-time wave transmission.
//! Used by browser nodes and relay servers.

use crate::carrier::Carrier;
use crate::wave::Wave;
use async_trait::async_trait;
use axum::{
    extract::ws::{WebSocket, WebSocketUpgrade, Message},
    extract::State,
    response::IntoResponse,
    routing::get,
    Router,
};
use futures::{sink::SinkExt, stream::StreamExt};
use std::sync::Arc;
use tokio::sync::{broadcast, RwLock};
use tracing::{debug, error, info, warn};

#[derive(Clone)]
pub struct WsCarrierState {
    inbound: broadcast::Sender<Wave>,
    connections: Arc<RwLock<Vec<broadcast::Sender<Wave>>>>,
    listen_addr: String,
}

pub struct WebSocketCarrier {
    state: WsCarrierState,
}

impl WebSocketCarrier {
    pub fn new(
        inbound: broadcast::Sender<Wave>,
        listen_addr: String,
    ) -> Self {
        Self {
            state: WsCarrierState {
                inbound,
                connections: Arc::new(RwLock::new(Vec::new())),
                listen_addr,
            },
        }
    }
}

#[async_trait]
impl Carrier for WebSocketCarrier {
    fn name(&self) -> &'static str {
        "websocket"
    }

    async fn start(&self) -> anyhow::Result<()> {
        let state = self.state.clone();

        let app = Router::new()
            .route("/aether/v1/ws", get(ws_handler))
            .with_state(state.clone());

        let listener = tokio::net::TcpListener::bind(&state.listen_addr).await?;
        info!("WebSocket carrier listening on {}", state.listen_addr);

        tokio::spawn(async move {
            if let Err(e) = axum::serve(listener, app).await {
                error!("WebSocket server error: {}", e);
            }
        });

        Ok(())
    }

    async fn transmit(&self, wave: Wave) -> anyhow::Result<()> {
        let conns = self.state.connections.read().await.clone();
        for tx in conns {
            let _ = tx.send(wave.clone());
        }
        Ok(())
    }

    async fn stop(&self) -> anyhow::Result<()> {
        Ok(())
    }
}

async fn ws_handler(
    ws: WebSocketUpgrade,
    State(state): State<WsCarrierState>,
) -> impl IntoResponse {
    ws.on_upgrade(|socket| handle_socket(socket, state))
}

async fn handle_socket(mut socket: WebSocket, state: WsCarrierState) {
    let (mut sender, mut receiver) = socket.split();
    let (tx, mut rx) = broadcast::channel(100);

    state.connections.write().await.push(tx.clone());

    // Forward inbound waves from WebSocket to Aether inbound
    let inbound = state.inbound.clone();
    tokio::spawn(async move {
        while let Some(Ok(msg)) = receiver.next().await {
            if let Message::Binary(data) = msg {
                match Wave::from_bytes(&data) {
                    Ok(wave) => {
                        if let Err(e) = inbound.send(wave) {
                            error!("WS inbound broadcast error: {}", e);
                            break;
                        }
                    }
                    Err(e) => {
                        warn!("WS wave deserialize error: {}", e);
                    }
                }
            }
        }
    });

    // Forward outbound waves to WebSocket client
    while let Ok(wave) = rx.recv().await {
        let data = match wave.to_bytes() {
            Ok(d) => d,
            Err(e) => {
                error!("WS serialize error: {}", e);
                continue;
            }
        };
        if let Err(e) = sender.send(Message::Binary(data)).await {
            error!("WS send error: {}", e);
            break;
        }
    }
}
