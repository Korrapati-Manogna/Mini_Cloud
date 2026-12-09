# Mini Cloud

A self-service cloud platform mimicking core AWS concepts (EC2, S3, IAM, CloudWatch, ELB, Auto Scaling, and Billing), built phase by phase to demonstrate stateless horizontal scaling, async job queues, observability, and Infrastructure as Code.

## Current Status: Phase 1 (MVP)

- **FastAPI API (`api/`)**: JWT authentication (`POST /auth/signup`, `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me`) and compute instance lifecycle (`POST /instances`, `GET /instances`, `GET /instances/{id}`, `POST /instances/{id}/stop`, `POST /instances/{id}/start`, `DELETE /instances/{id}`).
- **PostgreSQL + Alembic (`api/alembic/`)**: Schema for `users`, `quotas`, `instances`, and `jobs`.
- **Docker Provisioner (`api/app/services/docker_provisioner.py`)**: Launches isolated containers (`small`, `medium`, `large`) with strict CPU (`nano_cpus`) and memory (`mem_limit`, `memswap_limit`) limits, `cap_drop=["ALL"]`, `privileged=False`, and `no-new-privileges`.
- **Minimal Dashboard (`dashboard/`)**: Plain HTML/CSS/JS console served at `/` for signing up, logging in, launching instances, and managing running containers.

## Quick Start (One Command)

1. Copy `.env.example` to `.env` (optional for local dev; defaults are wired in Compose):
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL and the FastAPI platform (runs Alembic migrations automatically):
   ```bash
   docker compose up --build
   ```
3. Open:
   - Dashboard: http://localhost:8000/
   - Interactive API Docs: http://localhost:8000/docs

## Running Tests & Linter Locally

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r api/requirements.txt -r api/requirements-dev.txt
ruff check api
pytest
```

## Technology Decisions

- **Argon2 (`argon2-cffi`) + PyJWT**: Used instead of `passlib`/`python-jose` for clean Python 3.12+ compatibility and memory-hard password hashing.
- **Unprivileged Default Container Image (`nginxinc/nginx-unprivileged:alpine`)**: Chosen over root `nginx:alpine` so user-launched containers run as non-root with `cap_drop=["ALL"]` and `no-new-privileges:true` without requiring root `chown`/port-80 capabilities.
- **Root `docker-compose.yml` `include`**: Keeps the Compose stack organized under `deploy/compose/` while preserving single-command `docker compose up` from the repository root.
