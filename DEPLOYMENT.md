# CareerOS Autopilot — Production Deployment Guide

## 1. Prerequisites

- Docker Engine 24+ and Docker Compose v2
- Domain name pointing at your VPS
- MongoDB Atlas cluster (recommended) or self-hosted Mongo 7
- Redis (Compose service or managed)
- Cloudflare R2 bucket
- OpenRouter API key
- Google Cloud OAuth client (Gmail readonly)

## 2. Configure environment

```bash
# Edit project-root .env with production secrets, then:
chmod 600 .env
```

Required production values:

| Variable | Notes |
|----------|--------|
| `SECRET_KEY` | 32+ random bytes |
| `JWT_SECRET_KEY` | Separate from SECRET_KEY |
| `CREDENTIAL_ENCRYPTION_KEY` | Used to encrypt employer API keys |
| `MONGODB_URI` | Atlas SRV URI preferred |
| `REDIS_URL` | `redis://redis:6379/0` in Compose |
| `OPENROUTER_*` | Key + model IDs |
| `CLOUDFLARE_R2_*` | Account, keys, bucket |
| `GOOGLE_CLIENT_*` | OAuth for Gmail |
| `FRONTEND_URL` / `BACKEND_URL` | Public HTTPS URLs |

## 3. TLS

Place Let's Encrypt (or other) certificates in `nginx/certs/`:

- `fullchain.pem`
- `privkey.pem`

Uncomment the HTTPS server block in `nginx/nginx.conf` and set `server_name`.

## 4. Launch

```bash
docker compose up --build -d
docker compose ps
curl -fsS https://your.domain/health
```

## 5. Configure job discovery (Adzuna)

Create an app at https://developer.adzuna.com and add its keys to `.env`:

```bash
ADZUNA_APP_ID=your_app_id
ADZUNA_APP_KEY=your_app_key
ADZUNA_COUNTRY=gb
ADZUNA_MAX_PAGES=1
```

Discovery runs hourly and uses one API call per job title per result page, so size
`ADZUNA_MAX_PAGES` to your Adzuna plan's daily call limit.

## 6. Workers

Compose starts:

- `api` — FastAPI
- `worker` — Celery workers
- `beat` — Celery Beat scheduler
- `frontend` — Next.js
- `nginx` — reverse proxy

Schedules (defaults):

- Job discovery: every 60 minutes  
- User pipelines: every 5 minutes (running Autopilot users only)  
- Email monitoring: every 30 minutes  
- Daily summary: once per day  

## 7. Backups

```bash
./scripts/backup_mongo.sh
# Schedule via cron on the host
```

Retain R2 object versioning for documents.

## 8. Monitoring

- `GET /health` — API liveness  
- `GET /api/v1/integrations/health` — authenticated dependency status  
- Celery worker logs: `docker compose logs -f worker beat`  
- Dead-letter: failed tasks retry with exponential backoff; inspect `agent_tasks` collection  

## 9. Scaling

Scale workers horizontally:

```bash
docker compose up -d --scale worker=3
```

Keep a single Beat instance.

## 10. GDPR / account data

- CVs and generated docs stored in private R2  
- AI usage TTL index: 90 days  
- Users can request deletion; purge `candidate_profiles`, `applications`, `documents`, R2 keys, and OAuth tokens  

## 11. Rollback

```bash
docker compose pull   # if using a registry
docker compose up -d
# Restore Mongo from backups/<timestamp>
```
