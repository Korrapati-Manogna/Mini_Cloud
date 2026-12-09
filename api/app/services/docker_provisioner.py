"""Docker Engine provisioning service for compute instances.

Why a dedicated service class:
- Isolates all Docker SDK calls behind a clean interface so unit tests can mock
  it easily.
- In Phase 1 (MVP), the API calls this synchronously. In Phase 3, this exact
  provisioning logic moves into Celery workers so the API process never touches
  the Docker socket directly.
"""

from dataclasses import dataclass
from typing import Protocol

import docker
from docker.errors import APIError, DockerException, ImageNotFound, NotFound

from app.config import get_settings


class ProvisioningError(Exception):
    """Raised when Docker fails to launch, start, stop, or remove a container."""


@dataclass(frozen=True)
class ContainerResult:
    """Result returned by container lifecycle actions."""

    container_id: str
    status: str


class Provisioner(Protocol):
    """Protocol implemented by DockerProvisioner and test fakes."""

    def launch(
        self,
        instance_id: str,
        user_id: str,
        name: str,
        image: str,
        cpu_limit: float,
        memory_limit_mb: int,
    ) -> ContainerResult: ...

    def stop(self, container_id: str) -> str: ...

    def start(self, container_id: str) -> str: ...

    def terminate(self, container_id: str) -> None: ...

    def inspect_status(self, container_id: str) -> str | None: ...


class DockerProvisioner:
    """Manages isolated user containers via the Docker Engine API."""

    def __init__(self) -> None:
        self._settings = get_settings()

    def _client(self) -> docker.DockerClient:
        try:
            return docker.from_env()
        except DockerException as exc:
            raise ProvisioningError(f"Docker engine unavailable: {exc}") from exc

    def launch(
        self,
        instance_id: str,
        user_id: str,
        name: str,
        image: str,
        cpu_limit: float,
        memory_limit_mb: int,
    ) -> ContainerResult:
        """Create and start a resource-limited, unprivileged container."""
        client = self._client()
        container_name = f"{self._settings.docker_container_prefix}-{instance_id[:8]}"

        # Convert fractional vCPUs to nano_cpus (1 CPU = 1_000_000_000 nanocpus)
        # so Docker enforces strict CPU quota per container.
        nano_cpus = int(cpu_limit * 1_000_000_000)
        mem_limit = f"{memory_limit_mb}m"

        # Bare alpine exits immediately without a foreground process.
        command = "sleep infinity" if image.startswith("alpine") else None

        run_kwargs = {
            "image": image,
            "name": container_name,
            "detach": True,
            "command": command,
            "nano_cpus": nano_cpus,
            "mem_limit": mem_limit,
            # Disable swap burst so memory_limit_mb is a hard ceiling.
            "memswap_limit": mem_limit,
            # Security hardening (Spec Section 9): no privileged mode, drop all
            # Linux capabilities, and prevent privilege escalation. Never mount
            # the Docker socket into user containers.
            "privileged": False,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "labels": {
                "minicloud.managed": "true",
                "minicloud.instance_id": instance_id,
                "minicloud.user_id": user_id,
                "minicloud.instance_name": name,
            },
        }

        try:
            try:
                container = client.containers.run(**run_kwargs)
            except ImageNotFound:
                client.images.pull(image)
                container = client.containers.run(**run_kwargs)
            container.reload()
            return ContainerResult(container_id=container.id, status=container.status)
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to launch container: {exc}") from exc

    def stop(self, container_id: str) -> str:
        """Gracefully stop a running container."""
        client = self._client()
        try:
            container = client.containers.get(container_id)
            container.stop(timeout=5)
            container.reload()
            return "stopped" if container.status in ("exited", "created") else container.status
        except NotFound as exc:
            raise ProvisioningError("Underlying container not found") from exc
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to stop container: {exc}") from exc

    def start(self, container_id: str) -> str:
        """Start an existing stopped container."""
        client = self._client()
        try:
            container = client.containers.get(container_id)
            container.start()
            container.reload()
            return container.status
        except NotFound as exc:
            raise ProvisioningError("Underlying container not found") from exc
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to start container: {exc}") from exc

    def terminate(self, container_id: str) -> None:
        """Force-remove a container during instance termination."""
        client = self._client()
        try:
            container = client.containers.get(container_id)
            container.remove(force=True)
        except NotFound:
            # Idempotent terminate: if container is already gone, DB cleanup can still proceed.
            return
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to remove container: {exc}") from exc

    def inspect_status(self, container_id: str) -> str | None:
        """Fetch live container status from Docker, returning None if unreachable."""
        try:
            client = self._client()
            container = client.containers.get(container_id)
            return "stopped" if container.status == "exited" else container.status
        except (NotFound, ProvisioningError, DockerException):
            return None


def get_provisioner() -> Provisioner:
    """FastAPI dependency returning the default Docker provisioner."""
    return DockerProvisioner()
