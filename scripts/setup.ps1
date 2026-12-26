# ═══════════════════════════════════════════════════════════
# ZAFLA Sovereign Intelligence Platform v4
# Windows PowerShell Setup Script
# Build ID: ZAFLA-SETUP-PS1-20260613-001
# ═══════════════════════════════════════════════════════════

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Resolve-Path (Join-Path $ScriptDir "..")

$ZAFLA_HEADER = @"
╔═══════════════════════════════════════════════════════════╗
║  ZAFLA SOVEREIGN INTELLIGENCE PLATFORM v4               ║
║  Protocol: a8f3c9d2e1b40571  |  Authority: Zero Azimuth ║
╚═══════════════════════════════════════════════════════════╝
"@

# ─────────────────────────────────────────────
# Logging Functions
# ─────────────────────────────────────────────
function Write-ZAFLAInfo    { param([string]$msg) Write-Host "[ZAFLA] $msg" -ForegroundColor Cyan }
function Write-ZAFLAWarn     { param([string]$msg) Write-Host "[ZAFLA] $msg" -ForegroundColor Yellow }
function Write-ZAFLAError    { param([string]$msg) Write-Host "[ZAFLA] $msg" -ForegroundColor Red }
function Write-ZAFLASuccess  { param([string]$msg) Write-Host "[ZAFLA] $msg" -ForegroundColor Green }

# ─────────────────────────────────────────────
# Requirements Check
# ─────────────────────────────────────────────
Write-ZAFLAInfo $ZAFLA_HEADER
Write-ZAFLAInfo "Checking system requirements..."

$DOCKER_MIN = [Version]"24.0.0"
$COMPOSE_MIN = [Version]"2.20.0"
$NODE_MIN = [Version]"18.0.0"
$PYTHON_MIN = [Version]"3.11.0"

function Check-Version {
    param([string]$Current, [Version]$Required, [string]$Name)
    if ([string]::IsNullOrEmpty($Current)) {
        Write-ZAFLAError "$Name is not installed. Please install $Name >= $Required."
        exit 1
    }
    try {
        $cv = [Version]($Current -replace '^v', '')
        if ($cv -ge $Required) {
            Write-ZAFLASuccess "$Name version $cv detected (>= $Required)."
        } else {
            Write-ZAFLAWarn "$Name version $cv detected. Recommended: >= $Required."
        }
    } catch {
        Write-ZAFLAWarn "Could not parse $Name version '$Current'. Continuing..."
    }
}

$DOCKER_V = (docker --version 2>$null) -replace 'Docker version ', '' -replace ',.*', ''
$COMPOSE_V = ((docker compose version 2>$null) -replace 'Docker Compose version v', '' -replace ' .*', '')
if ([string]::IsNullOrEmpty($COMPOSE_V)) {
    $COMPOSE_V = ((docker-compose --version 2>$null) -replace 'docker-compose version ', '' -replace ',.*', '')
}
$NODE_V = (node --version 2>$null) -replace '^v', ''
$PYTHON_V = (python --version 2>$null) -replace 'Python ', ''
if ([string]::IsNullOrEmpty($PYTHON_V)) {
    $PYTHON_V = (python3 --version 2>$null) -replace 'Python ', ''
}

Check-Version $DOCKER_V $DOCKER_MIN "Docker"
Check-Version $COMPOSE_V $COMPOSE_MIN "Docker Compose"
if ($NODE_V) { Check-Version $NODE_V $NODE_MIN "Node.js" }
if ($PYTHON_V) { Check-Version $PYTHON_V $PYTHON_MIN "Python" }

# ─────────────────────────────────────────────
# Environment File Setup
# ─────────────────────────────────────────────
Write-ZAFLAInfo "Configuring environment..."
$EnvFile = Join-Path $ProjectRoot ".env"
$EnvExample = Join-Path $ProjectRoot "backend" ".env.example"

if (-not (Test-Path $EnvFile)) {
    if (Test-Path $EnvExample) {
        Copy-Item $EnvExample $EnvFile -Force
        Write-ZAFLAWarn ".env file created from template. Review and edit secrets before production use."
    } else {
        Write-ZAFLAError ".env.example not found. Cannot create .env file."
        exit 1
    }
} else {
    Write-ZAFLAInfo ".env file already exists. Skipping creation."
}

# ─────────────────────────────────────────────
# Docker Build
# ─────────────────────────────────────────────
Write-ZAFLAInfo "Building Docker images..."
Set-Location $ProjectRoot

try {
    docker compose build
    Write-ZAFLASuccess "Docker images built successfully."
} catch {
    Write-ZAFLAError "Docker build failed: $_"
    exit 1
}

# ─────────────────────────────────────────────
# Database Migrations
# ─────────────────────────────────────────────
Write-ZAFLAInfo "Starting database and running migrations..."

try {
    docker compose up -d db redis
} catch {
    Write-ZAFLAError "Failed to start database services: $_"
    exit 1
}

Write-ZAFLAInfo "Waiting for PostgreSQL to be ready..."
$Ready = $false
for ($i = 1; $i -le 30; $i++) {
    try {
        $null = docker compose exec -T db pg_isready -U zafla -d zafla_sip 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-ZAFLASuccess "PostgreSQL is ready."
            $Ready = $true
            break
        }
    } catch { }
    Start-Sleep -Seconds 2
}

if (-not $Ready) {
    Write-ZAFLAError "PostgreSQL did not become ready within timeout."
    exit 1
}

Write-ZAFLAInfo "Applying database migrations..."
try {
    docker compose exec -T db psql -U zafla -d zafla_sip -f /docker-entrypoint-initdb.d/001_initial_schema.sql
    Write-ZAFLASuccess "Database migrations applied."
} catch {
    Write-ZAFLAWarn "Migration may have already been applied or encountered partial conflict: $_"
}

# ─────────────────────────────────────────────
# Seed Data
# ─────────────────────────────────────────────
Write-ZAFLAInfo "Verifying seed data..."
$SeedCheck = docker compose exec -T db psql -U zafla -d zafla_sip -t -c "SELECT COUNT(*) FROM auth.users WHERE bica_protocol = 'a8f3c9d2e1b40571';" 2>$null
$SeedCheck = [string]$SeedCheck | ForEach-Object { $_.Trim() }

if ([int]$SeedCheck -eq 0) {
    Write-ZAFLAWarn "Seed user not found. Re-running seed..."
    $SeedSQL = "INSERT INTO auth.users (id, bica_protocol, bica_nonce, public_key, role, created_at, last_attestation) VALUES (gen_random_uuid(), 'a8f3c9d2e1b40571', 'zafla_nonce_zero_azimuth_001', '-----BEGIN ZAFLA PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA0ZFL+K1...\n-----END ZAFLA PUBLIC KEY-----', 'omega', now(), now());"
    docker compose exec -T db psql -U zafla -d zafla_sip -c $SeedSQL
    Write-ZAFLASuccess "Seed data inserted."
} else {
    Write-ZAFLASuccess "Seed user verified."
}

# ─────────────────────────────────────────────
# Start Full Stack
# ─────────────────────────────────────────────
Write-ZAFLAInfo "Starting ZAFLA services..."

try {
    docker compose up -d
} catch {
    Write-ZAFLAError "Failed to start ZAFLA services: $_"
    exit 1
}

Start-Sleep -Seconds 5

Write-ZAFLAInfo "Checking service health..."
$Services = @("db", "redis", "backend", "frontend", "nginx")
$PsOutput = docker compose ps
foreach ($svc in $Services) {
    $Container = "zafla_$svc"
    if ($PsOutput -match "$Container.*Up") {
        Write-ZAFLASuccess "Service '$svc' is running."
    } else {
        Write-ZAFLAWarn "Service '$svc' may not be fully started yet."
    }
}

# ─────────────────────────────────────────────
# ZAFLA Build Certificate
# ─────────────────────────────────────────────
Write-Host ""
Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Green
Write-Host "  ZAFLA BUILD CERTIFICATE — INFRASTRUCTURE v4             " -ForegroundColor Green
Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Green
Write-Host "  Project:    ZAFLA-SIP-v4-2026-06-13" -ForegroundColor Yellow
Write-Host "  Authority:  ZAFLA Development Division" -ForegroundColor Yellow
Write-Host "  Protocol:   a8f3c9d2e1b40571" -ForegroundColor Yellow
Write-Host "  Build ID:   ZAFLA-SETUP-PS1-20260613-001" -ForegroundColor Yellow
Write-Host "  Status:     OPERATIONAL" -ForegroundColor Yellow
Write-Host "  Stack:      PostgreSQL + Redis + FastAPI + React + Nginx" -ForegroundColor Yellow
Write-Host "  Access:     http://localhost  |  API: http://localhost/api/v1" -ForegroundColor Yellow
Write-Host "═══════════════════════════════════════════════════════════" -ForegroundColor Green
Write-Host ""
Write-ZAFLASuccess "ZAFLA Sovereign Intelligence Platform v4 is now operational."
Write-ZAFLAInfo "Next steps:"
Write-ZAFLAInfo "  1. Review .env and update secrets for production."
Write-ZAFLAInfo "  2. Configure SSL certificates in nginx/ssl/."
Write-ZAFLAInfo "  3. Run 'docker compose logs -f' to monitor services."
Write-ZAFLAInfo "  4. Access the BiCA terminal at http://localhost"
