web: cd backend && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
worker: cd backend && .venv/bin/celery -A app.tasks.celery_app worker --loglevel=info
beat: cd backend && .venv/bin/celery -A app.tasks.celery_app beat --loglevel=info
frontend: cd frontend && npm run dev