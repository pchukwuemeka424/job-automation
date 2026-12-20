#!/usr/bin/env bash
# Start the full CareerOS stack: FastAPI, Celery worker, Celery beat and Next.js.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="$ROOT/logs"
RUN_DIR="$ROOT/.run"
mkdir -p "$LOG_DIR" "$RUN_DIR"

# Stale values exported in the shell would override the project's .env.
unset OPENROUTER_API_KEY CLOUDFLARE_R2_ACCOUNT_ID CLOUDFLARE_R2_ACCESS_KEY_ID \
  CLOUDFLARE_R2_SECRET_ACCESS_KEY CLOUDFLARE_R2_BUCKET

require_port() {
  if ! nc -z localhost "$1" >/dev/null 2>&1; then
    echo "error: $2 is not reachable on localhost:$1" >&2
    exit 1
  fi
}
require_port 27017 "MongoDB"
require_port 6379 "Redis"

is_running() {
  local pidfile="$RUN_DIR/$1.pid"
  [[ -f "$pidfile" ]] && kill -0 "$(cat "$pidfile")" 2>/dev/null
}

start() {
  local name="$1" dir="$2"
  shift 2
  if is_running "$name"; then
    echo "$name already running (pid $(cat "$RUN_DIR/$name.pid"))"
    return
  fi
  # A new session keeps the service alive after the launching terminal closes,
  # and makes its pid the process-group id that stop-all.sh signals.
  (
    cd "$dir" || exit 1
    nohup perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV or die "exec failed: $!"' -- "$@" \
      >"$LOG_DIR/$name.log" 2>&1 </dev/null &
    echo $! >"$RUN_DIR/$name.pid"
  )
  echo "started $name (pid $(cat "$RUN_DIR/$name.pid"), log logs/$name.log)"
}

VENV="$ROOT/backend/.venv/bin"
# The submission agent needs the Chromium build matching the installed Playwright version.
"$VENV/python" -m playwright install chromium >"$LOG_DIR/playwright-install.log" 2>&1 \
  || echo "warning: Playwright Chromium install failed; see logs/playwright-install.log" >&2

start backend "$ROOT/backend" "$VENV/uvicorn" app.main:app --host 0.0.0.0 --port 8001 --reload
start worker "$ROOT/backend" "$VENV/celery" -A app.workers.celery_app.celery_app worker --pool=solo --loglevel=info
start beat "$ROOT/backend" "$VENV/celery" -A app.workers.celery_app.celery_app beat --loglevel=info \
  --schedule "$RUN_DIR/celerybeat-schedule"
start frontend "$ROOT/frontend" npx next dev -p 3001

for _ in $(seq 1 30); do
  if curl -fs http://localhost:8001/health >/dev/null 2>&1; then
    echo "backend healthy at http://localhost:8001"
    break
  fi
  sleep 1
done
echo "frontend: http://localhost:3001"
