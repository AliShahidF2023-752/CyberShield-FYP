#!/usr/bin/env bash
# CyberShield quality gate — runs ruff, mypy, bandit, pytest
# Used by CI and local development (spec §11, §14)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT/backend"

echo "=== CyberShield Quality Gate ==="
echo ""

# Ruff linting
echo "Running ruff check..."
.venv/bin/ruff check app tests
echo "✓ ruff check passed"
echo ""

# Ruff formatting
echo "Running ruff format check..."
.venv/bin/ruff format --check app tests
echo "✓ ruff format passed"
echo ""

# Mypy type checking
echo "Running mypy..."
.venv/bin/mypy app
echo "✓ mypy passed"
echo ""

# Bandit security scan
echo "Running bandit..."
.venv/bin/bandit -q -r app
echo "✓ bandit passed"
echo ""

# Pytest
echo "Running pytest..."
.venv/bin/python -m pytest tests/ -v
echo "✓ pytest passed"
echo ""

echo "=== All quality checks passed ==="