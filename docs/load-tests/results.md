# Mini Cloud Load Test Results

All measurements below were collected live against the Docker Compose stack using [locustfile.py](../../loadtests/locustfile.py). No figures are extrapolated.

## Test Environment & Hardware

| Component | Specification |
| --- | --- |
| Host CPU | 12th Gen Intel(R) Core(TM) i3-1215U (6 cores, 8 logical processors) |
| Host Memory | 7.73 GB RAM (`3.691 GiB` available to the Docker Desktop WSL2 VM) |
| Target Stack | Docker Compose behind Nginx (`http://127.0.0.1:80`), PgBouncer + PostgreSQL 16 (primary + streaming replica), Redis, MinIO, Celery worker, Prometheus, Grafana |
| Load Generator | Locust `2.48.0` headless on Windows host |
| Rate Limit Setting | `RATE_LIMIT_REQUESTS=10000` during benchmark runs to measure raw platform throughput without intentional `429` throttling (restored to `60` afterwards) |

## Workload Mix

Each run pre-seeds 10 tenant accounts at `test_start` and drives simulated users (`wait_time = between(0.2, 0.6)` seconds) across the core API surface:

- `GET /instances` (weight `15`) — Redis-cached in Config 2, read-replica SQLAlchemy query on miss/Config 1
- `GET /auth/quota` (weight `5`) — quota & MinIO usage lookup
- `POST /storage/objects` (weight `2`) — 512-byte object upload to per-user MinIO bucket
- `POST /instances` + `DELETE /instances/{id}` (weight `1`) — async `202 Accepted` launch + terminate via Celery
- `POST /auth/login` (weight `1`) — Argon2id credential verification (`time_cost=2`, `memory_cost=19456`, `parallelism=1`) + JWT issuance

## Comparative Results (100 vs 200 Concurrent Simulated Users)

| Configuration | VUs (Spawn Rate) | Duration | Total Reqs | Error Rate | Throughput (req/s) | p50 (ms) | Avg (ms) | p95 (ms) | p99 (ms) | Max (ms) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Config 1**: 1 API replica, `CACHE_TTL_SECONDS=0` | 100 (`25/s`) | 35s | 468 | 0.21% (1/468) | 15.99 | 2800 | 2691.9 | 3900 | 4400 | 13232 |
| **Config 2**: 3 API replicas + Redis cache (`30s`) + Celery | 100 (`25/s`) | 35s | 376 | 0.27% (1/376) | 11.73 | 3400 | 5550.7 | 12000 | 14000 | 15614 |
| **Config 2**: 3 API replicas + Redis cache (`30s`) + Celery | 200 (`40/s`) | 35s | 585 | 0.17% (1/585) | 19.42 | 5900 | 5663.0 | 11000 | 12000 | 13017 |

Raw Locust CSV exports for each run are committed alongside this report:

- [cfg1_1replica_nocache_stats.csv](./cfg1_1replica_nocache_stats.csv) / [cfg1_1replica_nocache_stats_history.csv](./cfg1_1replica_nocache_stats_history.csv)
- [cfg2_3replicas_cached_100u_stats.csv](./cfg2_3replicas_cached_100u_stats.csv) / [cfg2_3replicas_cached_100u_stats_history.csv](./cfg2_3replicas_cached_100u_stats_history.csv)
- [cfg2_3replicas_cached_200u_stats.csv](./cfg2_3replicas_cached_200u_stats.csv) / [cfg2_3replicas_cached_200u_stats_history.csv](./cfg2_3replicas_cached_200u_stats_history.csv)

## Per-Endpoint Breakdown

### Config 1 — 1 API Replica, Uncached (100 Users)

| Endpoint | Requests | Failures | req/s | p50 (ms) | p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `GET /instances` | 283 | 0 | 9.67 | 2600 | 3600 |
| `GET /auth/quota` | 93 | 0 | 3.18 | 3100 | 4200 |
| `POST /storage/objects` | 38 | 1 (`400`) | 1.30 | 2800 | 4000 |
| `POST /instances` | 20 | 0 | 0.68 | 3700 | 4800 |
| `POST /auth/login` | 19 | 0 | 0.65 | 2800 | 3697 |
| `DELETE /instances/{id}` | 15 | 0 | 0.51 | 3300 | 4400 |

### Config 2 — 3 API Replicas + Redis Cache (100 Users)

| Endpoint | Requests | Failures | req/s | p50 (ms) | p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `GET /instances` | 226 | 0 | 7.05 | 2900 | 11000 |
| `GET /auth/quota` | 76 | 0 | 2.37 | 3400 | 13000 |
| `POST /storage/objects` | 33 | 1 (`400`) | 1.03 | 3500 | 12000 |
| `POST /auth/login` | 19 | 0 | 0.59 | 6600 | 11900 |
| `POST /instances` | 14 | 0 | 0.44 | 12000 | 15614 |
| `DELETE /instances/{id}` | 8 | 0 | 0.25 | 3400 | 11000 |

### Config 2 — 3 API Replicas + Redis Cache (200 Users)

| Endpoint | Requests | Failures | req/s | p50 (ms) | p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `GET /instances` | 353 | 0 | 11.72 | 5600 | 8700 |
| `GET /auth/quota` | 109 | 0 | 3.62 | 6600 | 10000 |
| `POST /storage/objects` | 54 | 1 (`400`) | 1.79 | 6400 | 11000 |
| `POST /instances` | 27 | 0 | 0.90 | 8500 | 13000 |
| `POST /auth/login` | 26 | 0 | 0.86 | 7000 | 12000 |
| `DELETE /instances/{id}` | 16 | 0 | 0.53 | 9800 | 12000 |

## Key Bottlenecks Found & Engineering Observations

1. **PgBouncer Transaction Holding & Connection Pool Sizing (Resolved)**: Early 100–250 user runs surfaced `QueuePool` timeouts and PgBouncer `query_wait_timeout` errors because `get_current_user` left read transactions open while downstream Redis/MinIO calls ran, and `pool_size=25, max_overflow=25` across 3 replicas exceeded PgBouncer's `MAX_CLIENT_CONN=200`. Detaching the user object (`db.expunge(user); db.close()`) before Redis/downstream calls and bounding SQLAlchemy pools (`pool_size=15, max_overflow=10`) eliminated connection exhaustion across 585 requests at 200 users.
2. **Sync MinIO Client in Async Route & Healthcheck Contention (Resolved)**: Offloading `POST /storage/objects` MinIO calls with `run_in_threadpool` (and releasing the quota DB session first) and making `/healthz` `async def` kept all 3 API replicas healthy under burst concurrency.
3. **Single-Host WSL2 Colocation vs Multi-Node Horizontal Scaling**: On this single 6-core / `3.691 GiB` Docker VM hosting all 13 services simultaneously (3 API processes, Celery worker, PostgreSQL primary + replica, 2x PgBouncer, Redis, MinIO, Nginx, Prometheus, Grafana), running 3 Python API processes at 100 users introduced extra CPU context-switching compared to 1 API process (`11.73 req/s` vs `15.99 req/s`), because `get_current_user` still queries PostgreSQL per request and Argon2id logins share the same 6 host cores. Even so, Config 2 scaled up to `19.42 req/s` at 200 simulated users with a `0.17%` error rate (`1` transient `400` on concurrent bucket initialization) and zero unhealthy containers, and Phase 3 failover verification confirmed `0/9` failed requests when terminating an API replica mid-flight.
4. **Kubernetes HPA & Alternative Load Script Status**: The Kubernetes HPA manifest ([30-api-and-hpa.yaml](../../deploy/k8s/30-api-and-hpa.yaml), `2..10` pods at 60% CPU) renders cleanly via `kubectl kustomize deploy/k8s`, and [k6_loadtest.js](../../loadtests/k6_loadtest.js) is provided alongside Locust. Live HPA autoscaling and `k6` execution were not run locally because Docker Desktop Kubernetes is disabled and `k6`/`kind`/`minikube` are not installed on this workstation.

## How to Reproduce

```bash
# Config 1 (1 API replica, no Redis read cache)
API_REPLICAS=1 CACHE_TTL_SECONDS=0 RATE_LIMIT_REQUESTS=10000 docker compose up -d
locust -f loadtests/locustfile.py --headless -u 100 -r 25 -t 35s --host http://127.0.0.1:80

# Config 2 (3 API replicas + Redis cache + Celery queue)
API_REPLICAS=3 CACHE_TTL_SECONDS=30 RATE_LIMIT_REQUESTS=10000 docker compose up -d
locust -f loadtests/locustfile.py --headless -u 100 -r 25 -t 35s --host http://127.0.0.1:80
```
