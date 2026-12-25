FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1     PYTHONUNBUFFERED=1     POLICY_ANCHOR=FLA-POL-2026-ZA01     PROTOCOL_ID=a8f3c9d2e1b40571

RUN apt-get update && apt-get install -y --no-install-recommends     build-essential     clang     llvm     libbpf-dev     sqlite3     && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/reality-verification-engine
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8080
CMD ["python3", "reality_terminal.py", "--host", "0.0.0.0", "--port", "8080"]
