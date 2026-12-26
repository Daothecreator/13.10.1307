# syntax=docker/dockerfile:1.7
FROM --platform=linux/amd64 python:3.12.8-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POLICY_ANCHOR=FLA-POL-2026-ZA01 \
    PROTOCOL_ID=a8f3c9d2e1b40571

RUN groupadd -g 5001 scitt && \
    useradd -u 5001 -g 5001 -M -s /usr/sbin/nologin scitt && \
    mkdir -p /opt/scitt-causal-fabric /var/lib/scitt-worm && \
    chown -R 5001:5001 /opt/scitt-causal-fabric /var/lib/scitt-worm

WORKDIR /opt/scitt-causal-fabric

COPY --chown=5001:5001 requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=5001:5001 fabric ./fabric
COPY --chown=5001:5001 streams ./streams
COPY --chown=5001:5001 solver ./solver
COPY --chown=5001:5001 service ./service
COPY --chown=5001:5001 tests ./tests

USER 5001:5001
EXPOSE 8790

ENTRYPOINT ["python3", "service/cli.py"]
CMD ["serve", "--db", "/var/lib/scitt-worm/global_scitt_causal_fabric.sqlite3", "--host", "0.0.0.0", "--port", "8790"]
