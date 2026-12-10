"""Docker Engine provisioning service running exclusively inside Celery workers.

Why this lives in workers/ instead of api/:
- Security (Spec Section 9): user-facing API containers never mount the Docker
  socket or import the Docker SDK; only the worker service talks to Docker.
- Scalability: slow pulls and container startup execute asynchronously in worker
  processes while the API returns 202 Accepted immediately.
"""

from dataclasses import dataclass
from typing import Protocol

import docker
from docker.errors import APIError, DockerException, ImageNotFound, NotFound

from app.config import get_settings
from worker.proxy_config import instance_url, remove_instance_route, write_instance_route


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
        command: str | None = None,
    ) -> ContainerResult: ...

    def stop(self, container_id: str, instance_id: str | None = None) -> str: ...

    def start(
        self,
        container_id: str,
        instance_id: str | None = None,
        user_id: str | None = None,
    ) -> str: ...

    def terminate(self, container_id: str, instance_id: str | None = None) -> None: ...

    def reboot(self, container_id: str) -> str: ...

    def get_logs(self, container_id: str, tail: int = 100) -> str: ...

    def snapshot(self, container_id: str, repo_tag: str) -> int: ...

    def launch_rds(
        self,
        db_id: str,
        user_id: str,
        name: str,
        engine: str,
        cpu_limit: float,
        memory_limit_mb: int,
        db_name: str,
        username: str,
        password: str,
    ) -> ContainerResult: ...

    def run_lambda(
        self,
        runtime: str,
        code: str,
        payload_json: str,
        memory_mb: int,
        timeout_sec: int,
    ) -> tuple[str, str]: ...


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

        # Attach ONLY the reverse proxy container so Nginx can route
        # `instance-<id>.localhost` while tenant containers remain strictly
        # isolated across separate Docker bridge networks.
        try:
            proxy = client.containers.get(self._settings.proxy_container_name)
            network.reload()
            connected_ids = set(network.attrs.get("Containers", {}).keys())
            if proxy.id not in connected_ids:
                network.connect(proxy)
        except (NotFound, APIError):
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
        command: str | None = None,
    ) -> ContainerResult:
        """Create and start a resource-limited, network-isolated container."""
        client = self._client()
        container_name = self._container_name(instance_id)

        nano_cpus = int(cpu_limit * 1_000_000_000)
        mem_limit = f"{memory_limit_mb}m"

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

    def reboot(self, container_id: str) -> str:
        """Restart an existing user container in-place."""
        client = self._client()
        try:
            container = client.containers.get(container_id)
            container.restart(timeout=5)
            container.reload()
            return container.status
        except NotFound as exc:
            raise ProvisioningError("Underlying container not found") from exc
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to reboot container: {exc}") from exc

    def get_logs(self, container_id: str, tail: int = 100) -> str:
        """Fetch recent stdout/stderr logs from a container."""
        client = self._client()
        try:
            container = client.containers.get(container_id)
            raw = container.logs(tail=tail, timestamps=True)
            return raw.decode("utf-8", errors="replace")
        except NotFound as exc:
            raise ProvisioningError("Underlying container not found") from exc
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to read container logs: {exc}") from exc

    def snapshot(self, container_id: str, repo_tag: str) -> int:
        """Commit a container filesystem snapshot image and return estimated size in MB."""
        client = self._client()
        try:
            container = client.containers.get(container_id)
            repo, _, tag = repo_tag.partition(":")
            img = container.commit(repository=repo, tag=tag or "latest")
            size_bytes = int(img.attrs.get("Size", 0) or 0)
            return max(1, size_bytes // (1024 * 1024))
        except NotFound as exc:
            raise ProvisioningError("Underlying container not found") from exc
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to snapshot container: {exc}") from exc

    def launch_rds(
        self,
        db_id: str,
        user_id: str,
        name: str,
        engine: str,
        cpu_limit: float,
        memory_limit_mb: int,
        db_name: str,
        username: str,
        password: str,
    ) -> ContainerResult:
        """Provision a managed PostgreSQL or Redis container on the user's isolated network."""
        client = self._client()
        network_name = self._ensure_user_network(client, user_id)
        container_name = f"{self._settings.docker_container_prefix}-rds-{db_id[:8]}"
        nano_cpus = int(cpu_limit * 1_000_000_000)
        mem_limit = f"{memory_limit_mb}m"

        if engine == "postgres":
            image = "postgres:16-alpine"
            env = {
                "POSTGRES_DB": db_name,
                "POSTGRES_USER": username,
                "POSTGRES_PASSWORD": password,
            }
            port = 5432
        else:
            image = "redis:7-alpine"
            env = {}
            port = 6379

        run_kwargs = {
            "image": image,
            "name": container_name,
            "detach": True,
            "environment": env,
            "network": network_name,
            "nano_cpus": nano_cpus,
            "mem_limit": mem_limit,
            "memswap_limit": mem_limit,
            "privileged": False,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "labels": {
                "minicloud.managed": "true",
                "minicloud.rds_id": db_id,
                "minicloud.user_id": user_id,
                "minicloud.rds_name": name,
            },
        }
        try:
            try:
                container = client.containers.run(**run_kwargs)
            except ImageNotFound:
                client.images.pull(image)
                container = client.containers.run(**run_kwargs)
            container.reload()
            return ContainerResult(
                container_id=container.id,
                status=container.status,
                network_name=network_name,
                url=f"{container_name}:{port}",
            )
        except (APIError, DockerException) as exc:
            raise ProvisioningError(f"Failed to launch RDS container: {exc}") from exc

    def run_lambda(
        self,
        runtime: str,
        code: str,
        payload_json: str,
        memory_mb: int,
        timeout_sec: int,
    ) -> tuple[str, str]:
        """Execute user Lambda code inside an isolated, network-disabled micro-container."""
        import base64

        client = self._client()
        encoded_code = base64.b64encode(code.encode("utf-8")).decode("ascii")
        encoded_payload = base64.b64encode(payload_json.encode("utf-8")).decode("ascii")

        if runtime.startswith("node"):
            image = "node:22-alpine"
            runner = (
                "const fs=require('fs');"
                f"const code=Buffer.from('{encoded_code}','base64').toString();"
                f"const rawEvt=Buffer.from('{encoded_payload}','base64').toString();"
                "const evt=JSON.parse(rawEvt||'{}');"
                "fs.writeFileSync('/tmp/fn.js',code);"
                "const mod=require('/tmp/fn.js');"
                "Promise.resolve(typeof mod.handler==='function'?mod.handler(evt):mod(evt))"
                ".then(r=>console.log(JSON.stringify(r??null)))"
                ".catch(e=>{console.error(e);process.exit(1);});"
            )
            cmd = ["node", "-e", runner]
        else:
            image = "python:3.12-alpine"
            runner = (
                "import base64,json,types;"
                f"src=base64.b64decode('{encoded_code}').decode();"
                f"evt=json.loads(base64.b64decode('{encoded_payload}').decode() or '{{}}');"
                "ns={};exec(compile(src,'lambda.py','exec'),ns);"
                "fn=ns.get('handler');"
                "res=fn(evt) if callable(fn) else None;"
                "print(json.dumps(res) if res is not None else '')"
            )
            cmd = ["python", "-c", runner]

        mem_limit = f"{max(64, memory_mb)}m"
        container = None
        try:
            try:
                container = client.containers.create(
                    image=image,
                    command=cmd,
                    network_disabled=True,
                    nano_cpus=500_000_000,
                    mem_limit=mem_limit,
                    memswap_limit=mem_limit,
                    privileged=False,
                    cap_drop=["ALL"],
                    security_opt=["no-new-privileges:true"],
                )
            except ImageNotFound:
                client.images.pull(image)
                container = client.containers.create(
                    image=image,
                    command=cmd,
                    network_disabled=True,
                    nano_cpus=500_000_000,
                    mem_limit=mem_limit,
                    memswap_limit=mem_limit,
                    privileged=False,
                    cap_drop=["ALL"],
                    security_opt=["no-new-privileges:true"],
                )
            container.start()
            wait_res = container.wait(timeout=max(2, timeout_sec))
            logs = container.logs(stdout=True, stderr=True).decode("utf-8", errors="replace")
            exit_code = int(wait_res.get("StatusCode", 1))
            if exit_code != 0:
                return "failed", logs
            return "succeeded", logs
        except (APIError, DockerException, Exception) as exc:
            raise ProvisioningError(f"Lambda execution error: {exc}") from exc
        finally:
            if container is not None:
                try:
                    container.remove(force=True)
                except Exception:
                    pass

    def exec_command(self, container_id: str, command: str) -> tuple[int, str]:
        """Run a shell command inside a user's running EC2 container (SSM Run Command)."""
        client = self._get_client()
        try:
            container = client.containers.get(container_id)
            res = container.exec_run(["/bin/sh", "-c", command])
            output = (res.output or b"").decode("utf-8", errors="replace")
            return int(res.exit_code or 0), output
        except (APIError, DockerException, Exception) as exc:
            raise ProvisioningError(f"SSM exec error: {exc}") from exc

    def launch_ecs_service(
        self,
        service_id: str,
        user_id: str,
        service_name: str,
        image_uri: str,
        desired_count: int,
        cpu_limit: float,
        memory_limit_mb: int,
    ) -> list[str]:
        """Launch isolated replica containers for ECS/EKS services on user's VPC."""
        container_ids: list[str] = []
        for idx in range(max(1, min(5, desired_count))):
            res = self.launch(
                instance_id=f"{service_id}-{idx}",
                user_id=user_id,
                name=f"{service_name}-{idx}",
                image=image_uri,
                cpu_limit=cpu_limit,
                memory_limit_mb=memory_limit_mb,
            )
            container_ids.append(res.container_id)
        return container_ids

    def terminate_ecs_service(self, container_ids: list[str]) -> None:
        """Stop and remove all containers created by an ECS/EKS service."""
        for cid in container_ids:
            try:
                self.terminate(cid)
            except ProvisioningError:
                pass
