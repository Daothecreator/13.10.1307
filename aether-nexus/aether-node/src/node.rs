//! Aether Node — Full transceiver implementation

use aether_core::{
    carrier::{Carrier, http::HttpCarrier, websocket::WebSocketCarrier, libp2p::Libp2pCarrier},
    propagation::{PropagationEngine, Tuner},
    spectrum::SpectrumAnalyzer,
    wave::Wave,
};
use std::sync::Arc;
use std::time::Duration;
use tokio::sync::broadcast;
use tracing::{info, warn};

pub struct AetherNode {
    config: crate::config::NodeConfig,
    propagation: Arc<PropagationEngine>,
    spectrum: Arc<SpectrumAnalyzer>,
    carriers: Vec<Box<dyn Carrier>>,
    outbound_tx: broadcast::Sender<Wave>,
}

impl AetherNode {
    pub async fn new(config: crate::config::NodeConfig) -> anyhow::Result<Self> {
        let (outbound_tx, _) = broadcast::channel(1000);
        let (inbound_tx, inbound_rx) = broadcast::channel(1000);

        let propagation = Arc::new(PropagationEngine::new(outbound_tx.clone(), inbound_rx));
        let spectrum = Arc::new(SpectrumAnalyzer::new(Duration::from_secs(300)));

        // Register tunings
        for tuning in &config.tunings {
            let tuner = aether_core::tuner::FrequencyTuner::new(tuning.clone());
            propagation.add_tuner(Box::new(tuner)).await;
        }

        // Build carriers
        let mut carriers: Vec<Box<dyn Carrier>> = Vec::new();

        // HTTP carrier
        let http = HttpCarrier::new(
            inbound_tx.clone(),
            config.listen.http.clone(),
        );
        carriers.push(Box::new(http));

        // WebSocket carrier
        let ws = WebSocketCarrier::new(
            inbound_tx.clone(),
            config.listen.websocket.clone(),
        );
        carriers.push(Box::new(ws));

        // libp2p carrier
        let p2p = Libp2pCarrier::new(inbound_tx.clone()).await?;
        carriers.push(Box::new(p2p));

        Ok(Self {
            config,
            propagation,
            spectrum,
            carriers,
            outbound_tx,
        })
    }

    pub async fn start(&mut self) -> anyhow::Result<()> {
        info!("Starting Aether Node v0.7.0");
        info!("Relay mode: {}", self.config.relay_mode);

        // Start carriers
        for carrier in &self.carriers {
            carrier.start().await?;
            info!("Carrier {} started", carrier.name());
        }

        // Subscribe each carrier to outbound waves
        let mut handles = vec![];
        for carrier in &self.carriers {
            let mut rx = self.outbound_tx.subscribe();
            let carrier_ref = unsafe {
                // This is safe because carriers live as long as the node
                std::mem::transmute::<&dyn Carrier, &'static dyn Carrier>(carrier.as_ref())
            };
            let handle = tokio::spawn(async move {
                while let Ok(wave) = rx.recv().await {
                    if let Err(e) = carrier_ref.transmit(wave).await {
                        warn!("Carrier transmit error: {}", e);
                    }
                }
            });
            handles.push(handle);
        }

        // Start propagation engine
        let prop = self.propagation.clone();
        tokio::spawn(async move {
            prop.run().await;
        });

        // Start spectrum cleanup
        let spec = self.spectrum.clone();
        tokio::spawn(async move {
            spec.run_cleanup().await;
        });

        info!("Aether Node operational");
        Ok(())
    }

    pub async fn transmit(&self, wave: Wave) -> anyhow::Result<()> {
        self.outbound_tx.send(wave)?;
        Ok(())
    }

    pub fn spectrum(&self) -> Arc<SpectrumAnalyzer> {
        self.spectrum.clone()
    }

    pub fn propagation(&self) -> Arc<PropagationEngine> {
        self.propagation.clone()
    }
}
