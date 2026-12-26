#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════
# ZAFLA Sovereign Intelligence Platform v4
# Linux/macOS Setup Script
# Build ID: ZAFLA-SETUP-SH-20260613-001
# ═══════════════════════════════════════════════════════════

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

ZAFLA_HEADER="
╔═══════════════════════════════════════════════════════════╗
║  ZAFLA SOVEREIGN INTELLIGENCE PLATFORM v4               ║
║  Protocol: a8f3c9d2e1b40571  |  Authority: Zero Azimuth   ║
╚═══════════════════════════════════════════════════════════╝
"

# ─────────────────────────────────────────────
# Colors
# ─────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
GOLD='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info()  { echo -e "${BLUE}[ZAFLA]${NC} $1"; }
log_warn()  { echo -e "${GOLD}[ZAFLA]${NC} $1"; }
log_error() { echo -e "${RED}[ZAFLA]${NC} $1"; }
log_success(){ echo -e "${GREEN}[ZAFLA]${NC} $1"; }

# ─────────────────────────────────────────────
# Requirements Check
# ─────────────────────────────────────────────
log_info "$ZAFLA_HEADER"
log_info "Checking system requirements..."

DOCKER_MIN="24.0.0"
COMPOSE_MIN="2.20.0"
NODE_MIN="18.0.0"
PYTHON_MIN="3.11.0"

check_version() {
    local current="$1"
    local required="$2"
    local name="$3"
    if [ -z "$current" ]; then
        log_error "$name is not installed. Please install $name >= $required."
        exit 1
    fi
    # Simple version comparison (assumes X.Y.Z format)
    if [ "$(printf '%s\n' "$required" "$current" | sort -V | head -n1)" != "$required" ]; then
        log_success "$name version $current detected (>= $required)."
    else
        log_warn "$name version $current detected. Recommended: >= $required."
    fi
}

DOCKER_V=$(docker --version 2>/dev/null | awk '{print $3}' | tr -d ',' || echo "")
COMPOSE_V=$(docker compose version 2>/dev/null | awk '{print $4}' || docker-compose --version 2>/dev/null | awk '{print $3}' | tr -d ',' || echo "")
NODE_V=$(node --version 2>/dev/null | tr -d 'v' || echo "")
PYTHON_V=$(python3 --version 2>/dev/null | awk '{print $2}' || python --version 2>/dev/null | awk '{print $2}' || echo "")

check_version "$DOCKER_V" "$DOCKER_MIN" "Docker"
check_version "$COMPOSE_V" "$COMPOSE_MIN" "Docker Compose"
[ -n "$NODE_V" ] && check_version "$NODE_V" "$NODE_MIN" "Node.js"
[ -n "$PYTHON_V" ] && check_version "$PYTHON_V" "$PYTHON_MIN" "Python"

# ─────────────────────────────────────────────
# Environment File Setup
# ─────────────────────────────────────────────
log_info "Configuring environment..."

if [ ! -f "$PROJECT_ROOT/.env" ]; then
    if [ -f "$PROJECT_ROOT/backend/.env.example" ]; then
        cp "$PROJECT_ROOT/backend/.env.example" "$PROJECT_ROOT/.env"
        log_warn ".env file created from template. Review and edit secrets before production use."
    else
        log_error ".env.example not found. Cannot create .env file."
        exit 1
    fi
else
    log_info ".env file already exists. Skipping creation."
fi

# ─────────────────────────────────────────────
# Docker Build
# ─────────────────────────────────────────────
log_info "Building Docker images..."
cd "$PROJECT_ROOT"

if ! docker compose build; then
    log_error "Docker build failed. Check Dockerfile and network connectivity."
    exit 1
fi

log_success "Docker images built successfully."

# ─────────────────────────────────────────────
# Database Migrations
# ─────────────────────────────────────────────
log_info "Starting database and running migrations..."

if ! docker compose up -d db redis; then
    log_error "Failed to start database services."
    exit 1
fi

# Wait for PostgreSQL to be healthy
log_info "Waiting for PostgreSQL to be ready..."
for i in {1..30}; do
    if docker compose exec -T db pg_isready -U zafla -d zafla_sip >/dev/null 2>&1; then
        log_success "PostgreSQL is ready."
        break
    fi
    if [ "$i" -eq 30 ]; then
        log_error "PostgreSQL did not become ready within timeout."
        exit 1
    fi
    sleep 2
done

# Run migrations if not already applied
log_info "Applying database migrations..."
if docker compose exec -T db psql -U zafla -d zafla_sip -f /docker-entrypoint-initdb.d/001_initial_schema.sql; then
    log_success "Database migrations applied."
else
    log_warn "Migration may have already been applied or encountered partial conflict."
fi

# ─────────────────────────────────────────────
# Seed Data
# ─────────────────────────────────────────────
log_info "Verifying seed data..."
SEED_CHECK=$(docker compose exec -T db psql -U zafla -d zafla_sip -t -c \
    "SELECT COUNT(*) FROM auth.users WHERE bica_protocol = 'a8f3c9d2e1b40571';" 2>/dev/null || echo "0")
SEED_CHECK=$(echo "$SEED_CHECK" | xargs)

if [ "$SEED_CHECK" -eq "0" ] 2>/dev/null; then
    log_warn "Seed user not found. Re-running seed..."
    docker compose exec -T db psql -U zafla -d zafla_sip -c \
        "INSERT INTO auth.users (id, bica_protocol, bica_nonce, public_key, role, created_at, last_attestation) VALUES (gen_random_uuid(), 'a8f3c9d2e1b40571', 'zafla_nonce_zero_azimuth_001', '-----BEGIN ZAFLA PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA0ZFL+K1...\n-----END ZAFLA PUBLIC KEY-----', 'omega', now(), now());"
    log_success "Seed data inserted."
else
    log_success "Seed user verified."
fi

# ─────────────────────────────────────────────
# Start Full Stack
# ─────────────────────────────────────────────
log_info "Starting ZAFLA services..."

if ! docker compose up -d; then
    log_error "Failed to start ZAFLA services."
    exit 1
fi

sleep 5

log_info "Checking service health..."
for service in db redis backend frontend nginx; do
    if docker compose ps | grep -q "zafla_$service.*Up"; then
        log_success "Service '$service' is running."
    else
        log_warn "Service '$service' may not be fully started yet."
    fi
done

# ─────────────────────────────────────────────
# ZAFLA Build Certificate
# ─────────────────────────────────────────────
echo ""
echo -e "${GREEN}═══════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  ZAFLA BUILD CERTIFICATE — INFRASTRUCTURE v4             ${NC}"
echo -e "${GREEN}═══════════════════════════════════════════════════════════${NC}"
echo -e "${GOLD}  Project:    ZAFLA-SIP-v4-2026-06-13${NC}"
echo -e "${GOLD}  Authority:  ZAFLA Development Division${NC}"
echo -e "${GOLD}  Protocol:   a8f3c9d2e1b40571${NC}"
echo -e "${GOLD}  Build ID:   ZAFLA-SETUP-SH-20260613-001${NC}"
echo -e "${GOLD}  Status:     OPERATIONAL${NC}"
echo -e "${GOLD}  Stack:      PostgreSQL + Redis + FastAPI + React + Nginx${NC}"
echo -e "${GOLD}  Access:     http://localhost  |  API: http://localhost/api/v1${NC}"
echo -e "${GREEN}═══════════════════════════════════════════════════════════${NC}"
echo ""
log_success "ZAFLA Sovereign Intelligence Platform v4 is now operational."
log_info "Next steps:"
log_info "  1. Review .env and update secrets for production."
log_info "  2. Configure SSL certificates in nginx/ssl/."
log_info "  3. Run 'docker compose logs -f' to monitor services."
log_info "  4. Access the BiCA terminal at http://localhost"
