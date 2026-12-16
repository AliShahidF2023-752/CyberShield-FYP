.PHONY: help setup seed dev check test lint format clean

help:
	@echo "CyberShield Development Commands"
	@echo ""
	@echo "  make setup    - Run initial setup (installs deps, creates venv, databases)"
	@echo "  make seed     - Run Alembic migrations and seed all demo data"
	@echo "  make dev      - Start all development processes (API, worker, beat, frontend)"
	@echo "  make check    - Run all quality checks (ruff, mypy, bandit, pytest)"
	@echo "  make test     - Run pytest only"
	@echo "  make lint     - Run ruff check + format"
	@echo "  make format   - Auto-format code with ruff"
	@echo "  make clean    - Remove __pycache__, .pytest_cache, .mypy_cache, .ruff_cache"

setup:
	./scripts/setup.sh

seed:
	cd backend && .venv/bin/alembic upgrade head && PYTHONPATH=. .venv/bin/python scripts/seed_all.py

dev:
	./scripts/dev.sh

check:
	./scripts/check.sh

test:
	cd backend && .venv/bin/python -m pytest tests/ -v

lint:
	cd backend && .venv/bin/ruff check app tests
	cd backend && .venv/bin/ruff format --check app tests

format:
	cd backend && .venv/bin/ruff format app tests

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true