"""Celery application (M8) — Redis broker, delivery + beat tasks."""

from __future__ import annotations

import os

from celery import Celery

# Broker/backend from Redis (spec §3: Redis for queue).
# Read CELERY_EAGER / REDIS_URL from Settings (.env) with an os.environ fallback,
# because uvicorn does not export .env into the process environment (same pattern
# as app.core.crypto). Without this, eager mode is silently disabled and delivery
# tasks try to hit the Redis broker, crashing on the redis-py version check.
from app.core.config import get_settings

_settings = get_settings()
REDIS_URL = _settings.redis_url or os.environ.get("REDIS_URL", "redis://localhost:6379/0")
_CELERY_EAGER = _settings.celery_eager or os.environ.get("CELERY_EAGER", "").lower() == "true"

# NOTE: Celery only autodiscovers `app.tasks.tasks` by default, so every task
# module must be listed explicitly — otherwise the worker starts with an empty
# registry and rejects queued tasks with KeyError (delivery, reports, risk).
celery_app = Celery(
    "cybershield",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=[
        "app.tasks.delivery",
        "app.tasks.reports",
        "app.tasks.risk",
        "app.tasks.retention",
        "app.tasks.rag",
        "app.tasks.training",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Karachi",
    enable_utc=True,
    task_track_started=True,
    # Eager mode for the native no-Docker install (no worker; tasks run inline)
    task_always_eager=_CELERY_EAGER,
    task_eager_propagates=True,
    # Beat schedule: periodic tasks (require a running celery beat worker).
    beat_schedule={
        "training-reminders-daily": {
            "task": "app.tasks.training.send_training_reminders",
            "schedule": 86400.0,  # daily
        },
        "retention-daily": {
            "task": "app.tasks.retention.retention_job",
            "schedule": 86400.0,  # daily
        },
        "rag-reingest-weekly": {
            "task": "app.tasks.rag.reingest_all_companies",
            "schedule": 604800.0,  # weekly
        },
    },
)

# Register tasks
celery_app.autodiscover_tasks(["app.tasks"])
