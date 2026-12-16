#!/usr/bin/env bash
# CyberShield development runner — starts API, Celery worker, Celery beat, Vite, Mailpit
# Uses honcho (Procfile) or falls back to manual process management
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

# Export PostgreSQL 16 PATH (same detection as setup.sh)
BREW_PREFIX=""
if [[ -x /opt/homebrew/bin/brew ]]; then
  BREW_PREFIX="/opt/homebrew"
elif [[ -x /usr/local/bin/brew ]]; then
  BREW_PREFIX="/usr/local"
fi
if [[ -n "$BREW_PREFIX" && -d "$BREW_PREFIX/opt/postgresql@16/bin" ]]; then
  export PATH="$BREW_PREFIX/opt/postgresql@16/bin:$PATH"
fi

PGDATA="$PROJECT_ROOT/.pgdata"
export PGUSER=cybershield

# Start PostgreSQL if not running
export LC_ALL=en_US.UTF-8
if [[ -d "$PGDATA" ]]; then
  if ! pg_isready -h localhost -p 5432 &>/dev/null; then
    echo "Starting PostgreSQL..."
    pg_ctl -D "$PGDATA" -l "$PGDATA/logfile" start
    sleep 2
  else
    echo "PostgreSQL already running"
  fi
fi

# Start Mailpit if not running
if ! lsof -i :8025 &>/dev/null; then
  echo "Starting Mailpit..."
  mailpit > /tmp/mailpit.log 2>&1 &
  sleep 1
fi

# Use honcho if available, otherwise manual
if command -v honcho &>/dev/null && [[ -f Procfile ]]; then
  echo "Starting processes with honcho..."
  honcho start
else
  echo "Honcho not found or Procfile missing; starting processes manually..."
  echo "This is a fallback — install honcho for proper process management:"
  echo "  uv pip install honcho"
  echo ""
  
  # Start API
  echo "Starting API on :8001..."
  cd backend
  .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload &
  API_PID=$!
  cd ..
  
  # Start Celery worker
  echo "Starting Celery worker..."
  cd backend
  .venv/bin/celery -A app.tasks.celery_app worker --loglevel=info &
  WORKER_PID=$!
  cd ..
  
  # Start Celery beat
  echo "Starting Celery beat..."
  cd backend
  .venv/bin/celery -A app.tasks.celery_app beat --loglevel=info &
  BEAT_PID=$!
  cd ..
  
  # Start Vite
  if [[ -d frontend ]]; then
    echo "Starting Vite on :5173..."
    cd frontend
    npm run dev &
    VITE_PID=$!
    cd ..
  fi
  
  echo ""
  echo "All processes started. PIDs:"
  echo "  API: $API_PID"
  echo "  Worker: $WORKER_PID"
  echo "  Beat: $BEAT_PID"
  [[ -n "${VITE_PID:-}" ]] && echo "  Vite: $VITE_PID"
  echo ""
  echo "Press Ctrl+C to stop all processes"
  
  # Trap Ctrl+C and normal exit to kill all background processes. This uses
  # only Bash 3.2-compatible features because macOS ships that version.
  cleanup() {
    trap - INT TERM EXIT
    kill "$API_PID" "$WORKER_PID" "$BEAT_PID" ${VITE_PID:-} 2>/dev/null || true
  }
  trap cleanup INT TERM EXIT

  # Bash 3.2 has no `wait -n`; poll the child processes instead so the
  # fallback runner stays alive and still notices a crashed service.
  while true; do
    for pid in "$API_PID" "$WORKER_PID" "$BEAT_PID" ${VITE_PID:-}; do
      if ! kill -0 "$pid" 2>/dev/null; then
        echo "A development process exited (PID $pid); stopping the stack."
        exit 1
      fi
    done
    sleep 1
  done
fi
