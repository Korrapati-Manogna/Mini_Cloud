# Project: Mini Cloud

Self-service cloud platform (FastAPI, Celery, PostgreSQL/PgBouncer, Redis, MinIO, Nginx, Prometheus/Grafana, K8s/Terraform).

## Commands
- Lint: `ruff check api workers`
- Tests: `pytest -v` (requires deps from `api/requirements.txt`, `workers/requirements.txt`, `api/requirements-dev.txt`)
- Compose validation: `docker compose config --quiet`
- Full local stack: `docker compose up --build`
- Kubernetes manifests: `kubectl kustomize deploy/k8s`

## Architecture & Security Boundaries
- **Stateless API (`api/`)**: Never store session state in API memory and never mount `/var/run/docker.sock` or import `docker` in `api/`.
- **Worker-only Docker (`workers/`)**: Only Celery workers touch Docker Engine; user containers must run with `privileged=False`, `cap_drop=["ALL"]`, `no-new-privileges:true`, and CPU/RAM limits.
- **Read/Write DB split**: Route writes to primary (`get_db`) and reads/dashboards to the read replica (`get_read_db`). Detach auth user (`db.expunge(user); db.close()`) before downstream Redis/MinIO calls.
- **Secrets**: Never commit `.env` or real credentials.

## Verification & Reporting Rules
- Never fabricate or extrapolate load-test numbers or claim live Docker/K8s/Terraform checks passed unless executed against a running daemon/cluster.
- Run `ruff check api workers` and `pytest -v` after Python changes.
