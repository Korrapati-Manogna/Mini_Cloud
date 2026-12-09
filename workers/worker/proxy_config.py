"""Per-instance Nginx reverse proxy configuration writer.

Why write one .conf file per instance:
- Allows adding or removing `instance-<id>.localhost` virtual hosts atomically
  without rewriting the main Nginx config.
- Using Docker's embedded DNS (`127.0.0.11`) with a `set $upstream` variable
  prevents Nginx from failing startup/reload if a single container is stopped.
"""

from pathlib import Path


def instance_short_id(instance_id: str) -> str:
    """Return the first 8 hex characters of an instance UUID for readable URLs."""
    return instance_id.replace("-", "")[:8]


def instance_url(instance_id: str, domain_suffix: str) -> str:
    """Build the canonical reverse-proxy URL for an instance."""
    return f"http://instance-{instance_short_id(instance_id)}.{domain_suffix}"


def render_instance_vhost(
    instance_id: str,
    container_name: str,
    domain_suffix: str,
    upstream_port: int = 8080,
) -> str:
    """Render an Nginx server block mapping instance-<id>.localhost to container:port."""
    short_id = instance_short_id(instance_id)
    hosts = (
        f"instance-{short_id}.{domain_suffix} "
        f"instance-{instance_id}.{domain_suffix} "
        f"{instance_id}.{domain_suffix}"
    )
    return (
        f"server {{\n"
        f"    listen 80;\n"
        f"    server_name {hosts};\n"
        f"\n"
        f"    location / {{\n"
        f"        resolver 127.0.0.11 valid=10s ipv6=off;\n"
        f"        set $upstream http://{container_name}:{upstream_port};\n"
        f"        proxy_pass $upstream;\n"
        f"        proxy_set_header Host $host;\n"
        f"        proxy_set_header X-Real-IP $remote_addr;\n"
        f"        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n"
        f"    }}\n"
        f"}}\n"
    )


def write_instance_route(
    conf_dir: str,
    instance_id: str,
    container_name: str,
    domain_suffix: str,
) -> None:
    """Write or overwrite an instance's Nginx route file if conf_dir is mounted."""
    directory = Path(conf_dir)
    if not directory.exists():
        directory.mkdir(parents=True, exist_ok=True)
    conf_path = directory / f"{instance_id}.conf"
    conf_path.write_text(
        render_instance_vhost(instance_id, container_name, domain_suffix),
        encoding="utf-8",
    )


def remove_instance_route(conf_dir: str, instance_id: str) -> None:
    """Remove an instance's Nginx route file if present."""
    conf_path = Path(conf_dir) / f"{instance_id}.conf"
    if conf_path.exists():
        conf_path.unlink()
