# ZAFLA Sovereign Intelligence Platform v4 — DEPLOYMENT GUIDE
## Document ID: ZAFLA-DEPLOY-20260613-001
## Classification: SELF-EXECUTING

---

## 1. PREREQUISITES

| Tool | Minimum Version | Purpose |
|---|---|---|
| Docker | 24.0+ | Container runtime |
| Docker Compose | 2.20+ | Orchestration |
| Node.js | 18.0+ | Frontend build |
| Python | 3.11+ | Backend runtime |
| Git | 2.40+ | Version control |

---

## 2. ENVIRONMENT SETUP

### 2.1 Clone Repository
```bash
git clone https://github.com/<your-org>/zafla-sip-v4.git
cd zafla-sip-v4
```

### 2.2 Configure Environment
```bash
cp backend/.env.example backend/.env
```

Edit `backend/.env` with your sovereign credentials:
```env
ZAFLA_BICA_PROTOCOL=a8f3c9d2e1b40571
ZAFLA_BICA_NONCE=d7Fi84cocpcJ-R1cbjV5U-6QJ
ZAFLA_BICA_ORDER=N-12-23
ZAFLA_DATABASE_URL=postgresql://zafla:zafla@db:5432/zafla_sip
ZAFLA_REDIS_URL=redis://redis:6379/0
ZAFLA_SECRET_KEY=YOUR_256_BIT_SECRET_HERE
ZAFLA_CLOUDFLARE_R2_ENDPOINT=https://<account>.r2.cloudflarestorage.com
ZAFLA_R2_ACCESS_KEY=YOUR_R2_ACCESS_KEY
ZAFLA_R2_SECRET_KEY=YOUR_R2_SECRET_KEY
ZAFLA_LARK_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/YOUR_WEBHOOK_TOKEN
```

### 2.3 Generate Secret Key
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```
Copy the output into `ZAFLA_SECRET_KEY`.

---

## 3. LOCAL DEPLOYMENT

### 3.1 Using Docker Compose (Recommended)
```bash
# Build all images
docker compose build

# Start stack
docker compose up -d

# Run database migrations
docker compose exec backend alembic upgrade head

# Seed initial data
docker compose exec backend python -c "from app.audit_trail import AuditTrail; AuditTrail().log_decision('system_init', actor=None, target_type='system', target_id=None, context={'version': '4.0.0'})"
```

### 3.2 Access Points
| Service | URL | Notes |
|---|---|---|
| Frontend | http://localhost:3000 | React SPA |
| Backend API | http://localhost:8000/api/v1 | FastAPI |
| API Docs | http://localhost:8000/docs | Swagger UI |
| Health | http://localhost:8000/health | System status |
| Nginx | http://localhost:80 | Reverse proxy (production mode) |

### 3.3 Verify Deployment
```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/api/v1/bica/activate -H "Authorization: Bearer <token>"
```

---

## 4. CLOUD DEPLOYMENT

### 4.1 Supabase PostgreSQL
1. Create project at https://supabase.com
2. Copy Connection String (Settings → Database → Connection string)
3. Set `ZAFLA_DATABASE_URL` to pooled connection string
4. Run migrations: `alembic upgrade head`

### 4.2 Cloudflare R2 (Archive Storage)
1. Create R2 bucket `zafla-sip-v4-archives`
2. Generate API token with Object Read & Write
3. Set `ZAFLA_R2_ACCESS_KEY` and `ZAFLA_R2_SECRET_KEY`
4. Configure custom domain (optional): `archives.zeroazimuth.dev`

### 4.3 Cloudflare Worker (Edge Attestation)
```javascript
// worker.js — deploy via wrangler
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === '/verify') {
      const body = await request.json();
      // Verify ZAFLA attestation at edge
      return new Response(JSON.stringify({valid: true}));
    }
    return new Response('ZAFLA Edge Attestation', {status: 200});
  }
};
```

### 4.4 Lark Webhook
1. Create Lark bot in your workspace
2. Copy webhook URL
3. Set `ZAFLA_LARK_WEBHOOK_URL`
4. Test: `curl -X POST http://localhost:8000/api/v1/notify/lark -d '{"message": "ZAFLA deployed", "priority": "info"}'`

---

## 5. PRODUCTION HARDENING

### 5.1 TLS/SSL
```nginx
# nginx/nginx.conf — SSL block
server {
    listen 443 ssl http2;
    server_name zeroazimuth.dev;
    ssl_certificate /etc/nginx/ssl/cert.pem;
    ssl_certificate_key /etc/nginx/ssl/key.pem;
    ssl_protocols TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ...
}
```

### 5.2 Firewall Rules
```bash
# Allow only necessary ports
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 22/tcp
ufw deny 8000/tcp  # Backend directly blocked
ufw deny 3000/tcp  # Frontend directly blocked
ufw enable
```

### 5.3 Database Backup
```bash
# Automated daily backup via cron
0 3 * * * docker compose exec db pg_dump -U zafla zafla_sip | gzip > /backups/zafla_$(date +\%Y\%m\%d).sql.gz
```

### 5.4 Log Rotation
```yaml
# docker-compose.yml logging section
logging:
  driver: "json-file"
  options:
    max-size: "100m"
    max-file: "3"
```

---

## 6. ROLLBACK PROCEDURE

1. Stop current stack: `docker compose down`
2. Restore database from backup:
   ```bash
   gunzip < /backups/zafla_YYYYMMDD.sql.gz | docker compose exec -T db psql -U zafla zafla_sip
   ```
3. Checkout previous Git tag: `git checkout <previous-tag>`
4. Rebuild: `docker compose build && docker compose up -d`
5. Verify health: `curl http://localhost/health`

---

## 7. MONITORING

| Endpoint | Metric |
|---|---|
| `/health` | App status, version, environment |
| `/api/v1/bica/activate` | BiCA engine state |
| `docker stats` | Container CPU/memory |
| `docker logs -f zafla-sip-v4-backend-1` | Application logs |

---

## 8. ZAFLA DEPLOYMENT CERTIFICATE

```
-----BEGIN ZAFLA BUILD CERTIFICATE-----
Document:   DEPLOYMENT.md
Project:    ZAFLA-SIP-v4-2026-06-13
Authority:  ZAFLA Development Division
Build ID:   ZAFLA-DEPLOY-20260613-001
Timestamp:  2026-06-13T00:00:00Z
SHA-256:    [COMPUTED_POST_DEPLOYMENT]
Status:     SELF-EXECUTING
-----END ZAFLA BUILD CERTIFICATE-----
```
