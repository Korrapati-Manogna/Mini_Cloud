"""Celery application configured from environment variables with Prometheus exporter."""

import logging
import os

from celery import Celery
from celery.signals import worker_ready
from prometheus_client import start_http_server

from app.config import get_settings

logger = logging.getLogger("minicloud.worker")
settings = get_settings()

celery_app = Celery(
    "minicloud_worker",
    broker=settings.celery_broker_url,
    backend=settings.celery_broker_url,
    include=["worker.tasks"],
)

celery_app.conf.update(
    task_default_queue=settings.celery_queue_name,
    # Acknowledge after task completion so a worker crash re-queues the job.
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)


@worker_ready.connect
def start_worker_metrics_server(**_kwargs) -> None:
    """Expose worker Prometheus metrics on port 9100 once the Celery worker is ready."""
    port = int(os.environ.get("WORKER_METRICS_PORT", "9100"))
    try:
        start_http_server(port)
        logger.info("Worker Prometheus metrics server listening on :%s", port)
    except OSError as exc:
        logger.warning("Could not bind worker metrics port %s: %s", port, exc)
