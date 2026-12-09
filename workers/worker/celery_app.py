"""Celery application configured from environment variables."""

from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "minicloud_worker",
    broker=settings.celery_broker_url,
    include=["worker.tasks"],
)

celery_app.conf.update(
    task_default_queue=settings.celery_queue_name,
    # Acknowledge after task completion so a worker crash re-queues the job.
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)
