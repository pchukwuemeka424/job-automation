# CareerOS Autopilot

Production-oriented SaaS platform that autonomously discovers UK vacancies through the Adzuna Job Search API, evaluates fit against a verified candidate profile, generates tailored application documents, and submits applications where authorised.

Autopilot runs in the cloud via Celery workers — users do not need to keep a browser open.

## Screenshots

### Overview dashboard

![Overview dashboard](docs/screenshots/overview.png)

### Agent pipeline

![Agent pipeline](docs/screenshots/pipeline.png)

## Architecture

Modular monolith:

- **Frontend** — Next.js App Router, TypeScript, Tailwind
- **API** — FastAPI + Beanie/Motor (MongoDB)
- **Workers** — Celery + Redis (discovery, matching, submission, email monitoring)
- **AI** — OpenRouter with centralised model config; LangGraph pipeline wrapper
- **Storage** — Cloudflare R2 for CVs and generated PDFs/DOCX (local fallback)
- **Discovery** — Adzuna Job Search API (searches the job titles saved in each user's preferences)
- **Automation** — Playwright browser adapter (stops on CAPTCHA/security; otherwise hands off to the user)

```
User → Next.js → FastAPI → MongoDB
                      ↓
              Celery workers ← Redis Beat
                      ↓
         Adzuna / Gmail / OpenRouter / R2
```

## Quick start (Docker Compose)

```bash
# Configure secrets in .env (project root), then:
docker compose up --build
```

- Frontend: http://localhost:3000  
- API docs: http://localhost:8000/docs  
- Health: http://localhost:8000/health  

Configure Adzuna job discovery in `.env` (keys from https://developer.adzuna.com):

```bash
ADZUNA_APP_ID=your_app_id
ADZUNA_APP_KEY=your_app_key
ADZUNA_COUNTRY=gb        # UK
ADZUNA_MAX_PAGES=1       # result pages (50 jobs each) per job title per run
```

Each job title × page is one Adzuna API call. Trigger a one-off search with
`POST /api/v1/jobs/discover/adzuna?q=<job title>`.

## Local development

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export $(grep -v '^#' ../.env | xargs)
uvicorn app.main:app --reload --port 8000
```

Workers (separate terminals):

```bash
celery -A app.workers.celery_app.celery_app worker --loglevel=info
celery -A app.workers.celery_app.celery_app beat --loglevel=info
```

### Frontend

```bash
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

## User journey

1. Open the app (no login — single local workspace)  
2. Upload CV → Profile Agent extracts structured data  
3. Review & correct profile (including verified right-to-work answers)  
4. Configure job preferences  
5. Start Autopilot (Approval / Hybrid / Full)  
6. Jobs discovered from registered boards every ~60 minutes  
7. Matching Agent scores suitability  
8. CV Optimisation Agent generates tailored CV + cover letter  
9. Application Agent submits only with employer confirmation  
10. Gmail monitoring classifies employer responses  

**SUBMITTED is only set after authoritative confirmation from the employer system.**

## Automation modes

| Mode | Behaviour |
|------|-----------|
| Approval | Prepare docs; wait for user approval |
| Hybrid | Auto-submit standard apps; hold sensitive questions |
| Full Autopilot | Submit when credentials + permissions allow |

Sensitive questions (right-to-work, visa, criminal, demographic, legal declarations) are **never guessed**.

## API surface

Versioned under `/api/v1`:

- Auth, profile, preferences, autopilot, jobs, applications, activity, notifications, analytics, integrations

## Security notes

- Argon2id password hashing  
- JWT access tokens  
- Fernet-derived encryption for employer credentials  
- User-scoped queries (tenant isolation)  
- Prompt-injection guards in all agent prompts  
- Private R2 storage with signed URLs  
- No API secrets in frontend code  

## Testing

```bash
cd backend
pytest -q
```

Tests cover security, CV parsing, Adzuna normalisation, eligibility filters, sensitive-question detection, document generation, and OpenRouter cost helpers. Integration tests against live employer APIs require authorised credentials and are not run by default.

## Backups

```bash
chmod +x scripts/backup_mongo.sh
MONGODB_URI=mongodb://localhost:27017 ./scripts/backup_mongo.sh
```

## Production checklist

1. Set strong `SECRET_KEY`, `JWT_SECRET_KEY`, `CREDENTIAL_ENCRYPTION_KEY`  
2. Use MongoDB Atlas URI with network allowlisting  
3. Configure Cloudflare R2  
4. Configure OpenRouter models and spend limits  
5. Place TLS certs in `nginx/certs` and enable HTTPS server block  
6. Register only boards you have permission to automate  
7. Store submission credentials per employer via the registry script  
8. Configure Google OAuth for Gmail monitoring  

## Important limitations

- Job discovery searches Adzuna for the job titles in each user's preferences; Adzuna API call limits apply.  
- Adzuna listings link to the employer's own application page, so most submissions need the browser adapter or human completion.  
- LinkedIn and Indeed are intentionally not integrated.  
- Unsupported portals are marked for external completion or human intervention.  
- Never bypass CAPTCHA or site security controls.  

## License

Proprietary — all rights reserved.
