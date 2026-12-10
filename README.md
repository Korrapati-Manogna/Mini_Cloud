# Mini Cloud

A self-service cloud platform mimicking core AWS concepts (EC2, S3, IAM, CloudWatch, ELB, Auto Scaling, and Billing), built phase by phase to demonstrate stateless horizontal scaling, async job queues, observability, and Infrastructure as Code.

## Current Status: Phase 5 (Kubernetes, Autoscaling, IaC, CI/CD & Load Testing — Complete)

### Phase 1 (MVP)
- **FastAPI API (`api/`)**: JWT authentication (`POST /auth/signup`, `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me`) and compute instance lifecycle (`POST /instances`, `GET /instances`, `GET /instances/{id}`, `POST /instances/{id}/stop`, `POST /instances/{id}/start`, `DELETE /instances/{id}`).
- **PostgreSQL + Alembic (`api/alembic/`)**: Schema for `users`, `quotas`, `instances`, and `jobs`.
- **Docker Provisioner (`workers/worker/docker_provisioner.py`)**: Launches isolated containers (`small`, `medium`, `large`) with strict CPU (`nano_cpus`) and memory (`mem_limit`, `memswap_limit`) limits, `cap_drop=["ALL"]`, `privileged=False`, and `no-new-privileges`.
- **Minimal Dashboard (`dashboard/`)**: Plain HTML/CSS/JS console served at `/` for signing up, logging in, launching instances, and managing running containers.

### Phase 2 (Storage & Networking)
- **MinIO Object Storage (`api/app/routers/storage.py`)**: Per-user buckets (`minicloud-<user_id>`) with `POST /storage/bucket`, `GET /storage/objects`, `POST /storage/objects`, `GET /storage/objects/{key}`, and `DELETE /storage/objects/{key}`.
- **Per-User Network Isolation**: Each user's containers run exclusively on an isolated Docker bridge network (`minicloud-net-<user_id>`) so containers owned by different users cannot reach one another.
- **Nginx Reverse Proxy (`deploy/compose/nginx/nginx.conf`)**: Routes `http://localhost/` to the API load balancer and `http://instance-<id>.localhost/` to each running container.
- **Quota Enforcement (`api/app/services/quotas.py`)**: Enforces `max_instances` (`403`) on launch and `max_storage_mb` (`413`) on object uploads, plus `GET /auth/quota` and admin `PATCH /auth/users/{user_id}/quota`.

### Phase 3 (Scalable API)
- **Stateless API Replicas (`deploy/compose/docker-compose.yml`)**: Runs 3 stateless FastAPI replicas behind Nginx (`proxy_next_upstream` failover + `/healthz` and `/readyz` probes + `X-Request-ID` logging). API containers never mount `/var/run/docker.sock`.
- **Async Job Queue & Workers (`workers/`)**: Celery workers with Redis broker execute `launch`, `stop`, `start`, and `terminate` Docker tasks. `POST /instances` (and lifecycle actions) return `202 Accepted` with a job ID; clients poll `GET /jobs/{id}`.
- **Redis Cache & Rate Limiting (`api/app/services/`)**: Caches per-user instance lists and quotas with write invalidation, and enforces per-user/per-IP fixed-window rate limits returning `429` with `Retry-After`.
- **Database Scaling**: PgBouncer (`edoburu/pgbouncer`) transaction pooling in front of PostgreSQL 16 primary (`pgbouncer`) and streaming read replica (`pgbouncer-ro`), plus Alembic indexes (`0003_phase3_indexes.py`).

### Phase 4 (Monitoring & Metering)
- **Prometheus Instrumentation (`api/app/services/metrics.py`, `workers/worker/celery_app.py`)**: API exposes `/metrics` (request count, latency histogram, 4xx/5xx error rate, Celery queue length, active instances by user/type) and workers expose port `9100` (task counts, provisioning latency, active containers).
- **Grafana Dashboards (`monitoring/grafana/`)**: Provisioned Prometheus datasource and exported JSON dashboards (`platform-overview.json`, `per-user-usage.json`) tracking RPS, p50/p95/p99 latency, error rate, API replica count, and per-user instances.
- **Metering & Billing (`api/app/services/billing.py`, `api/app/routers/billing.py`)**: Tracks instance `[started_at, ended_at]` intervals in `usage_records` (`0004_phase4_usage_records.py`) and computes monthly cost (`small` $0.02/hr, `medium` $0.05/hr, `large` $0.10/hr) via `GET /billing/usage` and `GET /billing/report` (JSON/CSV).

### Phase 5 (Kubernetes, Autoscaling, IaC, CI/CD & Load Testing)
- **Kubernetes & HPA (`deploy/k8s/`)**: Kustomize manifests (`00-namespace-config.yaml` through `60-ingress.yaml`) defining a stateless `api` `Deployment` with `HorizontalPodAutoscaler` (`minReplicas: 2`, `maxReplicas: 10` at 60% CPU utilization), dedicated `worker` `Deployment`, PostgreSQL `StatefulSet`, Redis, MinIO, Prometheus, Grafana, and `Ingress`/`LoadBalancer` routing. Validated with `kubectl kustomize deploy/k8s` (569 lines).
- **Terraform IaC (`deploy/terraform/`)**: AWS EC2 (`t3.medium`, Ubuntu 24.04) provisioning, security group rules (`80`, `3000`, `9090`, `22`), and automated cloud-init bootstrap (`user_data.sh`) running `docker compose up -d --build`.
- **CI/CD Pipeline (`.github/workflows/ci-cd.yml`)**: Runs `ruff check api workers`, `pytest -v`, `docker compose config --quiet`, and `kubectl kustomize deploy/k8s`, builds/pushes `minicloud-api` and `minicloud-worker` images to GHCR on `main`, and supports SSH deployment (`vars.DEPLOY_ENABLED`).
- **Architecture & Load Testing (`docs/architecture.md`, `loadtests/`, `docs/load-tests/results.md`)**: Mermaid system diagram, Locust & k6 suites, and measured comparative benchmarks across 1 vs 3 API replicas and 100–200 concurrent simulated users.

## Architecture & Load Testing

- **System Architecture**: See [docs/architecture.md](docs/architecture.md) for the Mermaid architecture diagram and design decisions (stateless replicas, async Celery dispatch, tenant isolation, primary/replica DB split).
- **Measured Benchmark Report**: See [docs/load-tests/results.md](docs/load-tests/results.md) for hardware specs, Locust CSV exports, bottleneck analysis, and reproduction steps:
  - **1 API replica, uncached (100 users, 35s)**: `468` requests, `15.99 req/s`, p50 `2800 ms`, p95 `3900 ms`, `0.21%` errors
  - **3 API replicas + Redis cache (100 users, 35s)**: `376` requests, `11.73 req/s`, p50 `3400 ms`, p95 `12000 ms`, `0.27%` errors (colocated 6-core WSL2 host)
  - **3 API replicas + Redis cache (200 users, 35s)**: `585` requests, `19.42 req/s`, p50 `5900 ms`, p95 `11000 ms`, `0.17%` errors, `0` unhealthy replicas

```bash
# Run headless Locust benchmark
locust -f loadtests/locustfile.py --headless -u 100 -r 25 -t 35s --host http://127.0.0.1:80

# Alternative k6 script
k6 run loadtests/k6_loadtest.js

# Render & validate Kubernetes Kustomize manifests
kubectl kustomize deploy/k8s
```

## Quick Start (One Command)

1. Copy `.env.example` to `.env` (optional for local dev; defaults are wired in Compose):
   ```bash
   cp .env.example .env
   ```
2. Start the full multi-replica platform (API replicas automatically serialize Alembic migrations on startup using a PostgreSQL advisory lock):
   ```bash
   docker compose up --build
   ```
3. Open:
   - Dashboard (load-balanced via Nginx): http://localhost/
   - Interactive API Docs: http://localhost/docs
   - Grafana Dashboards: http://localhost:3000/
   - Prometheus: http://localhost:9090/
   - MinIO Console: http://localhost:9001/

## Running Tests & Linter Locally

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r api/requirements.txt -r workers/requirements.txt -r api/requirements-dev.txt
ruff check api workers
pytest
```

## Technology Decisions

- **Argon2 (`argon2-cffi`) + PyJWT**: Used instead of `passlib`/`python-jose` for clean Python 3.12+ compatibility and memory-hard password hashing.
- **Unprivileged Default Container Image (`nginxinc/nginx-unprivileged:alpine`)**: Chosen over root `nginx:alpine` so user-launched containers run as non-root with `cap_drop=["ALL"]` and `no-new-privileges:true` without requiring root `chown`/port-80 capabilities.
- **Chainguard MinIO Image (`cgr.dev/chainguard/minio:latest`)**: Used instead of `minio/minio:latest` because official `minio/minio` community images were removed from Docker Hub/Quay anonymous access.
- **MinIO Python SDK (`minio`)**: Chosen over `boto3` to keep the API container image lean while targeting the S3-compatible MinIO endpoint.
- **Root `docker-compose.yml` `include`**: Keeps the Compose stack organized under `deploy/compose/` while preserving single-command `docker compose up` from the repository root.

## Resume Highlights

- Architected and built **Mini Cloud**, a multi-tenant self-service IaaS platform (FastAPI, PostgreSQL 16 streaming primary/replica, PgBouncer, Redis, MinIO, Celery, Nginx) supporting isolated per-user bridge networks, S3 object buckets, resource quotas, and usage-based billing (`$0.02–$0.10/hr`).
- Decoupled blocking Docker container provisioning behind a Celery + Redis `202 Accepted` async job queue and scaled stateless FastAPI replicas behind Nginx failover (`proxy_next_upstream`), sustaining `0/9` dropped requests during mid-flight replica termination.
- Implemented Prometheus + Grafana observability (`/metrics`, worker `:9100`, exported dashboards) and resolved PgBouncer connection/transaction exhaustion under concurrency, scaling to `585` requests (`19.42 req/s`, `0.17%` error rate) at 200 concurrent simulated users in Locust load tests.
- Authored Kubernetes Kustomize manifests with CPU Horizontal Pod Autoscaling (`2–10` replicas), Terraform AWS EC2 provisioning (`Ubuntu 24.04` + Docker Compose bootstrap), and a GitHub Actions CI/CD workflow for automated linting, pytest verification, manifest validation, and GHCR builds.
