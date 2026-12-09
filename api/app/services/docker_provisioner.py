"""Docker Engine provisioning service with per-user network isolation and proxy routing.

Why a dedicated service class:
- Isolates all Docker SDK calls behind a clean interface so unit tests can mock
  it easily.
- Each user gets an isolated Docker bridge network so containers owned by
  different users cannot route packets to or ping one another.
- Only the Nginx reverse proxy is attached to user networks as needed so each
  running container is reachable at `instance-<id>.localhost`.
- In Phase 3, provisioning moves into Celery workers so the API process never
  touches the Docker socket directly.
"""

from dataclasses import dataclass
from typing import Protocol

import docker
from docker.errors import APIError, DockerException, ImageNotFound, NotFound

from app.config import get_settings
from app.services.proxy_config import (
    instance_url,
    remove_instance_route,
    write_instance_route,
)


class ProvisioningError(Exception):
    """Raised when Docker fails to launch, start, stop, or remove a container."""


@dataclass(frozen=True)
class ContainerResult:
    """Result returned by container lifecycle actions."""

    container_id: str
    status: str
    network_name: str | None = None
    url: str | None = None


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

    def stop(self, container_id: str, instance_id: str | None = None) -> str: ...

    def start(
        self,
        container_id: str,
        instance_id: str | None = None,
        user_id: str | None = None,
    ) -> str: ...

    def terminate(self, container_id: str, instance_id: str | None = None) -> None: ...

    def inspect_status(self, container_id: str) -> str | None: ...


class DockerProvisioner:
    """Manages isolated user containers and per-user bridge networks via Docker Engine API."""

    def __init__(self) -> None:
        self._settings = get_settings()

    def _client(self) -> docker.DockerClient:
        try:
            return docker.from_env()
        except DockerException as exc:
            raise ProvisioningError(f"Docker engine unavailable: {exc}") from exc

    def _container_name(self, instance_id: str) -> str:
        return f"{self._settings.docker_container_prefix}-{instance_id[:8]}"

    def _user_network_name(self, user_id: str) -> str:
        return f"{self._settings.docker_network_prefix}-{user_id}"

    def _ensure_user_network(self, client: docker.DockerClient, user_id: str) -> str:
        """Create an isolated bridge network for the user and attach Nginx proxy if present."""
        network_name = self._user_network_name(user_id)
        existing = client.networks.list(names=[network_name])
        network = existing[0] if existing else client.networks.create(network_name, driver="bridge")

        # Attach ONLY the reverse proxy container (never other users' containers)
        # so Nginx can route `instance-<id>.localhost` while tenant containers
        # remain strictly isolated across separate Docker bridge networks.
        try:
            proxy = client.containers.get(self._settings.proxy_container_name)
            network.reload()
            connected_ids = set(network.attrs.get("Containers", {}).keys())
            if proxy.id not in connected_ids:
                network.connect(proxy)
        except (NotFound, APIError):
            # Proxy container may not exist during bare API unit/dev runs.
            pass

        return network_name

    def _reload_proxy(self, client: docker.DockerClient) -> None:
        """Send SIGHUP to Nginx so new or removed instance routes apply immediately."""
        try:
            proxy = client.containers.get(self._settings.proxy_container_name)
            if proxy.status == "running":
                proxy.kill(signal="HUP")
        except (NotFound, APIError):
            pass

    def launch(
        self,
        instance_id: str,
        user_id: str,
        name: str,
        image: str,
        cpu_limit: float,
        memory_limit_mb: int,
    ) -> ContainerResult:
        """Create and start a resource-limited, network-isolated container."""
        client = self._client()
        container_name = self._container_name(instance_id)

        # Convert fractional vCPUs to nano_cpus (1 CPU = 1_000_000_000 nanocpus)
        # so Docker enforces strict CPU quota per container.
        nano_cpus = int(cpu_limit * 1_000_000_000)
        mem_limit = f"{memory_limit_mb}m"
        command = "sleep infinity" if image.startswith("alpine") else None

        try:
            network_name = self._ensure_user_network(client, user_id)
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to prepare isolated user network: {exc}") from exc

        run_kwargs = {
            "image": image,
            "name": container_name,
            "detach": True,
            "command": command,
            "network": network_name,
            "nano_cpus": nano_cpus,
            "mem_limit": mem_limit,
            "memswap_limit": mem_limit,
            # Security hardening (Spec Section 9): no privileged mode, drop all
            # Linux capabilities, prevent privilege escalation, never mount docker.sock.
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

            write_instance_route(
                conf_dir=self._settings.proxy_conf_dir,
                instance_id=instance_id,
                container_name=container_name,
                domain_suffix=self._settings.instance_domain_suffix,
            )
            self._reload_proxy(client)

            return ContainerResult(
                container_id=container.id,
                status=container.status,
                network_name=network_name,
                url=instance_url(instance_id, self._settings.instance_domain_suffix),
            )
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to launch container: {exc}") from exc

    def stop(self, container_id: str, instance_id: str | None = None) -> str:
        """Gracefully stop a running container and remove its proxy route."""
        client = self._client()
        try:
            container = client.containers.get(container_id)
            container.stop(timeout=5)
            container.reload()
            if instance_id:
                remove_instance_route(self._settings.proxy_conf_dir, instance_id)
                self._reload_proxy(client)
            return "stopped" if container.status in ("exited", "created") else container.status
        except NotFound as exc:
            raise ProvisioningError("Underlying container not found") from exc
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to stop container: {exc}") from exc

    def start(
        self,
        container_id: str,
        instance_id: str | None = None,
        user_id: str | None = None,
    ) -> str:
        """Start an existing stopped container and restore its proxy route."""
        client = self._client()
        try:
            if user_id:
                self._ensure_user_network(client, user_id)
            container = client.containers.get(container_id)
            container.start()
            container.reload()
            if instance_id:
                write_instance_route(
                    conf_dir=self._settings.proxy_conf_dir,
                    instance_id=instance_id,
                    container_name=self._container_name(instance_id),
                    domain_suffix=self._settings.instance_domain_suffix,
                )
                self._reload_proxy(client)
            return container.status
        except NotFound as exc:
            raise ProvisioningError("Underlying container not found") from exc
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to start container: {exc}") from exc

    def terminate(self, container_id: str, instance_id: str | None = None) -> None:
        """Force-remove a container and delete its proxy route."""
        client = self._client()
        if instance_id:
            remove_instance_route(self._settings.proxy_conf_dir, instance_id)
            self._reload_proxy(client)
        try:
            container = client.containers.get(container_id)
            container.remove(force=True)
        except NotFound:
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
