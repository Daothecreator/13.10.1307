# AETHER-NEXUS v0.7.0

## Digital Radio for the Internet

> *Non via, sed unda. Non notificatio, sed signum.*
> *Non coactio, sed libertas. Non nocere, sed propagare.*

AETHER-NEXUS is a decentralized signaling protocol that emulates electromagnetic radio waves in digital networks. Unlike traditional routing (point-to-point), AETHER propagates signals as ambient waves through an overlay mesh — visible to all, but intelligible only to tuned receivers.

### Core Principles

1. **Principium Non-Nocere** — Waves do not modify, hack, or force anything upon relay systems
2. **Propagatio Per Omnia** — Propagation through everything, not point-to-point routing
3. **Visibilitas Universalis** — All nodes see the wave, but only tuned ones demodulate
4. **Tonus Determinat Receptio** — Frequency (hash) determines reception
5. **Libertas Responsi** — Freedom to respond or remain silent
6. **Cryptographia Post-Quantica** — HORS-Merkle post-quantum signatures

### Architecture

```
┌─────────────────────────────────────────┐
│           AETHER NEXUS v0.7.0           │
├─────────────────────────────────────────┤
│  Carrier Layer (Ferens)                 │
│  ├── libp2p gossipsub (P2P mesh)        │
│  ├── HTTP/HTTPS (CDN fallback)          │
│  ├── WebSocket (real-time)              │
│  └── DNS TXT (universal reflection)     │
├─────────────────────────────────────────┤
│  Propagation Engine (Propagatio)        │
│  ├── Gossip rules (TTL attenuation)     │
│  ├── Deduplication (Meminisse)          │
│  ├── Signature verification             │
│  └── Broadcast relay                    │
├─────────────────────────────────────────┤
│  Tuner / Spectrum (Tonus Recognitio)    │
│  ├── Frequency matching                 │
│  ├── SDR-style analyzer                 │
│  └── Demodulation                       │
├─────────────────────────────────────────┤
│  Crypto (Securitas)                     │
│  └── HORS-Merkle post-quantum           │
└─────────────────────────────────────────┘
```

### Quick Start

```bash
# Build
cargo build --release

# Generate keypair
./target/release/aether keygen --output ./keys

# Start relay node
./target/release/aether-relay relay-config.yaml

# Transmit a wave
./target/release/aether transmit \
  --frequency "nova-genesis-v7" \
  --payload '{"status":"active"}' \
  --node http://localhost:8080

# Receive on frequency
./target/release/aether receive \
  --frequency "nova-genesis-v7" \
  --node http://localhost:8080

# View spectrum
./target/release/aether spectrum --node http://localhost:8080
```

### Docker

```bash
docker-compose up -d
```

### Protocol Specification

**Wave Structure:**
- `version`: Protocol version (1)
- `wave_id`: SHA3-256(UUIDv7 + content) — unique ID
- `parent_wave`: For harmonic responses (echo)
- `frequency`: SHA3-256(tuning_params) — "carrier frequency"
- `ttl`: Hops remaining (attenuation)
- `timestamp`: Unix nanoseconds (5-minute expiry)
- `payload_hash`: SHA3-256(payload)
- `payload`: Signal parameters (max 1MB)
- `signature`: HORS-Merkle post-quantum signature
- `public_key`: Transmitter identity
- `metadata`: Modulation, priority, tags

**Propagation Rules:**
1. Verify version, expiry, payload integrity
2. Check for duplicates (wave_id cache)
3. Verify signature (if key known)
4. Deliver to tuned receivers
5. Decrement TTL, relay if > 0

### License

MIT — Zero Azimuth
