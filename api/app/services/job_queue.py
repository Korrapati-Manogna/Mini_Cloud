"""Celery task queue client used by the stateless API to enqueue async jobs.

Why a queue between API and workers:
- Container launch/pull/stop/remove are slow I/O-bound Docker operations.
- Returning 202 Accepted with a job ID keeps API p95 latency sub-second under
  load and lets workers scale and retry independently without mounting the
  Docker socket inside user-facing API containers.
"""

from functools import lru_cache
from typing import Protocol

from celery import Celery

from app.config import get_settings


class JobQueueBackend(Protocol):
    """Protocol implemented by CeleryJobQueue and test fakes."""

    def enqueue_launch(self, job_id: str) -> None: ...

    def enqueue_stop(self, job_id: str) -> None: ...

    def enqueue_start(self, job_id: str) -> None: ...

    def enqueue_terminate(self, job_id: str) -> None: ...


@lru_cache
def _celery_client() -> Celery:
    settings = get_settings()
    app = Celery("minicloud_api", broker=settings.celery_broker_url)
    app.conf.task_default_queue = settings.celery_queue_name
    app.conf.broker_pool_limit = 10
    return app


def warm_up_job_queue() -> None:
    """Pre-connect Kombu broker pool at startup so the first 202 POST is sub-second."""
    with _celery_client().connection_for_write() as conn:
        conn.ensure_connection(max_retries=1)


class CeleryJobQueue:
    """Publishes provisioning tasks onto the Redis-backed Celery queue."""

    def __init__(self) -> None:
        self._settings = get_settings()

    def _send(self, task_name: str, job_id: str) -> None:
        _celery_client().send_task(
            task_name,
            args=[job_id],
            queue=self._settings.celery_queue_name,
        )

    def enqueue_launch(self, job_id: str) -> None:
        self._send("minicloud.provision_launch", job_id)

    def enqueue_stop(self, job_id: str) -> None:
        self._send("minicloud.provision_stop", job_id)

    def enqueue_start(self, job_id: str) -> None:
        self._send("minicloud.provision_start", job_id)

    def enqueue_terminate(self, job_id: str) -> None:
        self._send("minicloud.provision_terminate", job_id)


def get_job_queue() -> JobQueueBackend:
    """FastAPI dependency returning the Celery job queue producer."""
    return CeleryJobQueue()
