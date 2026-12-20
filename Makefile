.PHONY: up down logs test api frontend worker beat

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api worker beat frontend

test:
	cd backend && .venv/bin/pytest -q

api:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev

worker:
	cd backend && .venv/bin/celery -A app.workers.celery_app.celery_app worker --loglevel=info

beat:
	cd backend && .venv/bin/celery -A app.workers.celery_app.celery_app beat --loglevel=info
