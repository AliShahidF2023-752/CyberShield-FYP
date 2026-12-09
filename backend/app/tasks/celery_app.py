"""Celery application (M8) — Redis broker, delivery + beat tasks."""

from __future__ import annotations

import os

from celery import Celery

# Broker/backend from Redis (spec §3: Redis for queue)
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "cybershield",
    broker=REDIS_URL,
    backend=REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Karachi",
    enable_utc=True,
    task_track_started=True,
    # Eager mode for tests (worker executed inline)
    task_always_eager=os.environ.get("CELERY_EAGER", "").lower() == "true",
    task_eager_propagates=True,
    # Beat schedule scaffold (filled in M11/M15)
    beat_schedule={},
)

# Register tasks
celery_app.autodiscover_tasks(["app.tasks"])
