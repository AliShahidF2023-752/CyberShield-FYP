"""Celery task registry regression tests.

The worker only knows tasks from modules listed in ``include`` (Celery does not
autodiscover arbitrary modules). When the registry was empty, queued delivery,
report and risk tasks failed with ``KeyError`` in the worker.
"""

from __future__ import annotations


def test_celery_registers_all_task_modules() -> None:
    from app.tasks.celery_app import celery_app

    celery_app.loader.import_default_modules()

    expected = {
        "app.tasks.delivery.send_campaign_emails",
        "app.tasks.reports.generate_report_job",
        "app.tasks.risk.recalculate_risk",
        "app.tasks.retention.retention_job",
        "app.tasks.rag.reingest_all_companies",
        "app.tasks.training.send_training_reminders",
    }
    assert expected <= set(celery_app.tasks)
