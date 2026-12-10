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

    def enqueue_reboot(self, job_id: str) -> None: ...

    def enqueue_snapshot(self, snapshot_id: str) -> None: ...

    def fetch_container_logs(self, container_id: str, tail: int = 100) -> str: ...

    def enqueue_rds_launch(self, db_id: str, password: str) -> None: ...

    def enqueue_rds_terminate(self, container_id: str | None) -> None: ...

    def invoke_lambda_sync(
        self, invocation_id: str, payload_json: str, timeout_sec: int = 15
    ) -> None: ...

    def enqueue_ecs_launch(self, service_id: str) -> None: ...

    def enqueue_ecs_terminate(self, container_ids: list[str]) -> None: ...

    def run_ssm_command(self, command_id: str) -> None: ...


@lru_cache
def _celery_client() -> Celery:
    settings = get_settings()
    app = Celery(
        "minicloud_api",
        broker=settings.celery_broker_url,
        backend=settings.celery_broker_url,
    )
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

    def enqueue_reboot(self, job_id: str) -> None:
        self._send("minicloud.provision_reboot", job_id)

    def enqueue_snapshot(self, snapshot_id: str) -> None:
        self._send("minicloud.provision_snapshot", snapshot_id)

    def fetch_container_logs(self, container_id: str, tail: int = 100) -> str:
        res = _celery_client().send_task(
            "minicloud.fetch_container_logs",
            args=[container_id, tail],
            queue=self._settings.celery_queue_name,
        )
        return str(res.get(timeout=8))

    def enqueue_rds_launch(self, db_id: str, password: str) -> None:
        _celery_client().send_task(
            "minicloud.provision_rds_launch",
            args=[db_id, password],
            queue=self._settings.celery_queue_name,
        )

    def enqueue_rds_terminate(self, container_id: str | None) -> None:
        _celery_client().send_task(
            "minicloud.provision_rds_terminate",
            args=[container_id],
            queue=self._settings.celery_queue_name,
        )

    def invoke_lambda_sync(
        self, invocation_id: str, payload_json: str, timeout_sec: int = 15
    ) -> None:
        res = _celery_client().send_task(
            "minicloud.invoke_lambda",
            args=[invocation_id, payload_json],
            queue=self._settings.celery_queue_name,
        )
        res.get(timeout=max(5, timeout_sec + 5))

    def enqueue_ecs_launch(self, service_id: str) -> None:
        self._send("minicloud.provision_ecs_service", service_id)

    def enqueue_ecs_terminate(self, container_ids: list[str]) -> None:
        _celery_client().send_task(
            "minicloud.terminate_ecs_service",
            args=[container_ids],
            queue=self._settings.celery_queue_name,
        )

    def run_ssm_command(self, command_id: str) -> None:
        res = _celery_client().send_task(
            "minicloud.ssm_run_command",
            args=[command_id],
            queue=self._settings.celery_queue_name,
        )
        res.get(timeout=12)


def get_job_queue() -> JobQueueBackend:
    """FastAPI dependency returning the Celery job queue producer."""
    return CeleryJobQueue()
