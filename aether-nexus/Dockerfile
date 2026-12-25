# Multi-stage build for Aether Nexus
# Stage 1: Builder
FROM rust:1.82-bookworm AS builder
WORKDIR /build
COPY . .
RUN cargo build --release

# Stage 2: Runtime
FROM debian:bookworm-slim AS runtime
RUN apt-get update && apt-get install -y ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=builder /build/target/release/aether-relay /app/aether-relay
COPY --from=builder /build/target/release/aether /app/aether
COPY --from=builder /build/config.example.yaml /app/config.yaml
EXPOSE 8080 8081 9090 4001 4001/udp
CMD ["./aether-relay", "config.yaml"]
