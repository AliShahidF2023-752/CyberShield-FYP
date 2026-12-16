#!/usr/bin/env bash
# CyberShield native setup script (macOS/Linux, no Docker)
# Installs PostgreSQL 16 + pgvector + Mailpit, creates venv, installs deps,
# creates databases, runs migrations (no-op until M2), installs frontend.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

echo "=== CyberShield Native Setup ==="
echo "Project root: $PROJECT_ROOT"

# Detect Homebrew prefix (prefer /opt/homebrew for Apple Silicon, fallback /usr/local)
BREW_PREFIX=""
if [[ -x /opt/homebrew/bin/brew ]]; then
  BREW_PREFIX="/opt/homebrew"
elif [[ -x /usr/local/bin/brew ]]; then
  BREW_PREFIX="/usr/local"
else
  echo "ERROR: Homebrew not found. Install from https://brew.sh"
  exit 1
fi
echo "Homebrew prefix: $BREW_PREFIX"

# Install PostgreSQL 16 + pgvector + Mailpit if missing
echo ""
echo "=== Installing system dependencies ==="
if ! "$BREW_PREFIX/bin/brew" list postgresql@16 &>/dev/null; then
  echo "Installing postgresql@16..."
  "$BREW_PREFIX/bin/brew" install postgresql@16
else
  echo "postgresql@16 already installed"
fi

if ! "$BREW_PREFIX/bin/brew" list pgvector &>/dev/null; then
  echo "Installing pgvector..."
  "$BREW_PREFIX/bin/brew" install pgvector
else
  echo "pgvector already installed"
fi

# Ensure pgvector is built for PostgreSQL 16 (brew bottle may only cover 17/18)
PG16_EXT_DIR="$BREW_PREFIX/opt/postgresql@16/share/postgresql@16/extension"
if [[ ! -f "$PG16_EXT_DIR/vector.control" ]]; then
  echo "pgvector not built for postgresql@16 — building from source..."
  PGVECTOR_SRC="/tmp/pgvector-build-$$"
  git clone --branch v0.8.0 --depth 1 https://github.com/pgvector/pgvector.git "$PGVECTOR_SRC"
  cd "$PGVECTOR_SRC"
  export LC_ALL=en_US.UTF-8
  make PG_CONFIG="$BREW_PREFIX/opt/postgresql@16/bin/pg_config"
  make install PG_CONFIG="$BREW_PREFIX/opt/postgresql@16/bin/pg_config"
  cd "$PROJECT_ROOT"
  rm -rf "$PGVECTOR_SRC"
  echo "pgvector built and installed for postgresql@16"
fi

if ! "$BREW_PREFIX/bin/brew" list mailpit &>/dev/null; then
  echo "Installing mailpit..."
  "$BREW_PREFIX/bin/brew" install mailpit
else
  echo "mailpit already installed"
fi

# Export PostgreSQL 16 to PATH
PG_BIN="$BREW_PREFIX/opt/postgresql@16/bin"
if [[ ! -d "$PG_BIN" ]]; then
  echo "ERROR: PostgreSQL 16 binaries not found at $PG_BIN"
  exit 1
fi
export PATH="$PG_BIN:$PATH"
echo "PostgreSQL 16 PATH: $PG_BIN"

# Initialize project-local data directory if missing
PGDATA="$PROJECT_ROOT/.pgdata"
if [[ ! -d "$PGDATA" ]]; then
  echo ""
  echo "=== Initializing PostgreSQL data directory ==="
  echo "Location: $PGDATA"
  export LC_ALL=en_US.UTF-8
  initdb -D "$PGDATA" --auth-local=trust --auth-host=trust -U cybershield
else
  echo "PostgreSQL data directory already exists: $PGDATA"
fi

# Start PostgreSQL (background, for setup only — dev.sh starts it properly)
echo ""
echo "=== Starting PostgreSQL temporarily for database creation ==="
export LC_ALL=en_US.UTF-8
pg_ctl -D "$PGDATA" -l "$PGDATA/logfile" start || true
sleep 2

# Create databases if they don't exist (connect as the cybershield superuser created by initdb)
echo ""
echo "=== Creating databases ==="
export PGUSER=cybershield
for db in cybershield cybershield_test; do
  if psql -d postgres -lqt | cut -d \| -f 1 | grep -qw "$db"; then
    echo "Database $db already exists"
  else
    echo "Creating database $db..."
    createdb "$db"
  fi
done

# Enable pgvector extension
echo ""
echo "=== Enabling pgvector extension ==="
for db in cybershield cybershield_test; do
  psql -d "$db" -c "CREATE EXTENSION IF NOT EXISTS vector;" || true
done

# Copy .env.example to .env if missing
if [[ ! -f .env ]]; then
  echo ""
  echo "=== Creating .env from .env.example ==="
  cp .env.example .env
  echo "IMPORTANT: Edit .env and set SECRET_KEY ***"
fi

# Create Python venv and install dependencies
echo ""
echo "=== Setting up Python virtual environment ==="
if [[ ! -d backend/.venv ]]; then
  cd backend
  uv venv .venv --python 3.12
  uv pip install -r requirements.txt --python .venv/bin/python
  cd ..
else
  echo "Virtual environment already exists: backend/.venv"
fi

# Install frontend dependencies
echo ""
echo "=== Frontend setup ==="
if [[ -d frontend ]]; then
  cd frontend
  if command -v npm &>/dev/null; then
    npm ci || npm install
  else
    echo "WARNING: npm not found; skipping frontend install"
  fi
  cd ..
fi

# Run migrations + seed demo data while PostgreSQL is running
echo ""
echo "=== Running database migrations & seeding demo data ==="
cd backend
.venv/bin/alembic upgrade head
PYTHONPATH=. .venv/bin/python scripts/seed_all.py
cd ..

# Stop PostgreSQL (dev.sh will start it properly)
pg_ctl -D "$PGDATA" stop -m fast || true

echo ""
echo "=== Setup complete ==="
echo ""
echo "Next steps:"
echo "  1. Edit .env if needed (especially SECRET_KEY)"
echo "  2. Run: ./scripts/dev.sh"
echo "  3. Check: curl http://localhost:8001/api/v1/health"
echo ""
echo "Mailpit UI: http://localhost:8025"
echo "API docs: http://localhost:8001/docs (when DEBUG=true)"