//! libp2p GossipSub Carrier
//!
//! Primary P2P mesh carrier. Uses gossipsub for epidemic propagation.
//! All waves are published to a single topic: "aether-nexus/v1"

use crate::carrier::Carrier;
use crate::wave::Wave;
use async_trait::async_trait;
use libp2p::{
    gossipsub::{self, IdentTopic, MessageAuthenticity, ValidationMode},
    identity, noise, tcp, yamux, PeerId, SwarmBuilder,
};
use libp2p::swarm::{Swarm, SwarmEvent};
use sha3::{Sha3_256, Digest};
use std::sync::Arc;
use tokio::sync::{broadcast, mpsc};
use tracing::{debug, error, info, warn};
use futures::StreamExt;

const AETHER_TOPIC: &str = "aether-nexus/v1";

pub struct Libp2pCarrier {
    local_key: identity::Keypair,
    swarm: Arc<tokio::sync::Mutex<Swarm<gossipsub::Behaviour>>>,
    inbound: broadcast::Sender<Wave>,
}

impl Libp2pCarrier {
    pub async fn new(
        inbound: broadcast::Sender<Wave>,
    ) -> anyhow::Result<Self> {
        let local_key = identity::Keypair::generate_ed25519();
        let local_peer_id = PeerId::from(local_key.public());

        info!("libp2p local peer id: {}", local_peer_id);

        // Create gossipsub config
        let gossipsub_config = gossipsub::ConfigBuilder::default()
            .heartbeat_interval(std::time::Duration::from_secs(10))
            .validation_mode(ValidationMode::Strict)
            .message_id_fn(|msg| {
                // Use first 32 bytes as message ID for deduplication
                let data = &msg.data;
                if data.len() >= 32 {
                    gossipsub::MessageId::from(&data[..32])
                } else {
                    gossipsub::MessageId::from(Sha3_256::digest(&msg.data).as_slice())
                }
            })
            .build()
            .map_err(|e| anyhow::anyhow!("Gossipsub config error: {}", e))?;

        let mut gossipsub = gossipsub::Behaviour::new(
            MessageAuthenticity::Signed(local_key.clone()),
            gossipsub_config,
        )?;

        let topic = IdentTopic::new(AETHER_TOPIC);
        gossipsub.subscribe(&topic)?;

        // Build transport
        let transport = tcp::tokio::Transport::new(tcp::Config::default())
            .upgrade(libp2p::core::upgrade::Version::V1)
            .authenticate(noise::Config::new(&local_key)?)
            .multiplex(yamux::Config::default())
            .boxed();

        // Build swarm using stable API
        let mut swarm = Swarm::new(
            transport,
            gossipsub,
            local_peer_id,
            libp2p::swarm::Config::with_tokio_executor(),
        );

        Ok(Self {
            local_key,
            swarm: Arc::new(tokio::sync::Mutex::new(swarm)),
            inbound,
        })
    }

    pub async fn dial(&self, addr: libp2p::Multiaddr) -> anyhow::Result<()> {
        let mut swarm = self.swarm.lock().await;
        swarm.dial(addr)?;
        Ok(())
    }

    pub async fn listen(&self, addr: libp2p::Multiaddr) -> anyhow::Result<()> {
        let mut swarm = self.swarm.lock().await;
        swarm.listen_on(addr)?;
        Ok(())
    }
}

#[async_trait]
impl Carrier for Libp2pCarrier {
    fn name(&self) -> &'static str {
        "libp2p-gossipsub"
    }

    async fn start(&self) -> anyhow::Result<()> {
        // Listen on default addresses
        self.listen("/ip4/0.0.0.0/tcp/0".parse()?).await?;
        self.listen("/ip4/0.0.0.0/udp/0/quic-v1".parse()?).await?;

        let swarm_arc = self.swarm.clone();
        let inbound = self.inbound.clone();

        tokio::spawn(async move {
            let mut swarm = swarm_arc.lock().await;
            loop {
                match swarm.select_next_some().await {
                    SwarmEvent::Behaviour(gossipsub::Event::Message {
                        propagation_source,
                        message_id,
                        message,
                    }) => {
                        debug!("Received message from {}: {}", propagation_source, message_id);
                        match Wave::from_bytes(&message.data) {
                            Ok(wave) => {
                                if let Err(e) = inbound.send(wave) {
                                    error!("Failed to forward wave to inbound: {}", e);
                                }
                            }
                            Err(e) => {
                                warn!("Failed to deserialize wave: {}", e);
                            }
                        }
                    }
                    SwarmEvent::NewListenAddr { address, .. } => {
                        info!("libp2p listening on {}", address);
                    }
                    _ => {}
                }
            }
        });

        Ok(())
    }

    async fn transmit(&self, wave: Wave) -> anyhow::Result<()> {
        let topic = IdentTopic::new(AETHER_TOPIC);
        let data = wave.to_bytes()?;
        let mut swarm = self.swarm.lock().await;
        swarm.behaviour_mut().publish(topic, data)?;
        Ok(())
    }

    async fn stop(&self) -> anyhow::Result<()> {
        // Graceful shutdown would go here
        Ok(())
    }
}
