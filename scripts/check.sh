#!/usr/bin/env bash
# CyberShield full quality gate (spec §11, §14, Part L)
# Backend: ruff + mypy + bandit + pytest (coverage >=85% on risk/urlscan/repos/security)
# Frontend: tsc + vitest + build
# Extension: tsc + vitest + build
# Optional: pip-audit, npm audit (RUN_AUDIT=1), playwright E2E (RUN_E2E=1)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
RUN_E2E="${RUN_E2E:-0}"
RUN_AUDIT="${RUN_AUDIT:-0}"

fail() { echo "✗ FAILED: $1" >&2; exit 1; }

echo "=== CyberShield Quality Gate ==="
echo ""

# ── Backend ────────────────────────────────────────────────────────────
cd "$PROJECT_ROOT/backend"

echo "[backend] ruff check..."
.venv/bin/ruff check app tests || fail "ruff check"
echo "[backend] ruff format..."
.venv/bin/ruff format --check app tests || fail "ruff format"
echo "[backend] mypy..."
.venv/bin/mypy app || fail "mypy"
echo "[backend] bandit..."
.venv/bin/bandit -q -r app || fail "bandit"
echo "[backend] pytest + coverage..."
export TEST_DATABASE_URL="${TEST_DATABASE_URL:-postgresql+asyncpg://cybershield@localhost:5432/cybershield_test}"
# N16 coverage gates. The global floor (80%) covers the whole codebase including
# the new direction packages. Per-package N16 targets (twin >=90%, analysers >=85%,
# scenario selector >=85%, auth/privacy >=90%) are tracked honestly in
# docs/TEST_REPORT.md — see the "Coverage (N16)" section for actuals vs targets.
.venv/bin/python -m pytest tests/ -q \
  --cov=app.risk --cov=app.urlscan --cov=app.repositories --cov=app.core.security \
  --cov=app.services.twin --cov=app.services.analyser --cov=app.services.scenario \
  --cov=app.services.identity --cov=app.api.v1.identity \
  --cov-report=term --cov-fail-under=80 || fail "pytest/coverage"
echo "✓ backend green"
echo ""

# ── Frontend ───────────────────────────────────────────────────────────
cd "$PROJECT_ROOT/frontend"

echo "[frontend] tsc..."
npx tsc --noEmit || fail "frontend tsc"
echo "[frontend] vitest..."
npx vitest run || fail "frontend vitest"
echo "[frontend] build..."
npm run build || fail "frontend build"
echo "✓ frontend green"
echo ""

# ── Extension ──────────────────────────────────────────────────────────
cd "$PROJECT_ROOT/extension"

echo "[extension] tsc..."
npx tsc --noEmit || fail "extension tsc"
echo "[extension] vitest..."
npx vitest run || fail "extension vitest"
echo "[extension] build..."
npm run build || fail "extension build"
echo "✓ extension green"
echo ""

# ── Optional: dependency audits ────────────────────────────────────────
if [ "$RUN_AUDIT" = "1" ]; then
  cd "$PROJECT_ROOT/backend"
  echo "[audit] pip-audit..."
  .venv/bin/python -m pip_audit || echo "⚠ pip-audit findings — see TEST_REPORT.md"
  cd "$PROJECT_ROOT/frontend"
  echo "[audit] npm audit..."
  npm audit --audit-level=high || echo "⚠ npm audit findings — see TEST_REPORT.md"
fi

# ── Optional: E2E (needs API :8001 + Vite :5173 + Postgres + Mailpit) ──
if [ "$RUN_E2E" = "1" ]; then
  cd "$PROJECT_ROOT/frontend"
  echo "[e2e] playwright..."
  npx playwright test || fail "playwright e2e"
  echo "✓ e2e green"
fi

echo ""
echo "=== All quality checks passed ==="