FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    g++ make python3 python3-cryptography sqlite3 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/titan
COPY . /opt/titan

RUN make compile && make test

ENTRYPOINT ["python3", "/opt/titan/core/hol_deontic_merkle_engine.py"]
