# Mini Cloud Architecture

```mermaid
flowchart TB
    Users["Users / Dashboard / API Clients"] --> LB["Nginx Load Balancer &amp; Reverse Proxy (:80)<br/>Routes / -&gt; API pool &amp; instance-&lt;id&gt;.localhost -&gt; User VMs"]

    subgraph API_Cluster["Stateless FastAPI Layer (3x Replicas / K8s HPA 2-10 Pods)"]
        API1["API Replica 1<br/>JWT Auth, Quotas, /metrics"]
        API2["API Replica 2<br/>JWT Auth, Quotas, /metrics"]
        API3["API Replica 3<br/>JWT Auth, Quotas, /metrics"]
    end

    LB --> API1
    LB --> API2
    LB --> API3

    API1 & API2 & API3 --> Redis[("Redis (:6379)<br/>Read Cache, Rate Limiter, Celery Broker")]
    Redis --> Workers["Celery Workers (workers/)<br/>Only service with /var/run/docker.sock"]

    Workers --> Docker["Docker Engine API<br/>Per-User Isolated Networks &amp; CPU/RAM Limits"]
    Docker --> VMs["User Compute Containers<br/>(unprivileged, cap_drop=ALL)"]

    API1 & API2 & API3 --> PgBouncerW["PgBouncer Write Pool (:6432)"]
    API1 & API2 & API3 --> PgBouncerR["PgBouncer Read Pool (:6432)"]
    Workers --> PgBouncerW

    PgBouncerW --> PGPrimary[("PostgreSQL Primary (:5432)<br/>users, quotas, instances, jobs, usage_records")]
    PGPrimary -- "WAL Streaming Replication" --> PGReplica[("PostgreSQL Read Replica (:5432)")]
    PgBouncerR --> PGReplica

    API1 & API2 & API3 --> MinIO[("MinIO S3 Storage (:9000)<br/>Per-User Buckets")]

    Prom["Prometheus (:9090)<br/>Scrapes API DNS &amp; Worker :9100"] --> API1 & API2 & API3 & Workers
    Graf["Grafana (:3000)<br/>Platform Overview &amp; Per-User Dashboards"] --> Prom
```

## Key Design Decisions

1. **Stateless API Replicas**: No in-memory sessions or Docker socket mounts exist inside API containers, enabling horizontal scaling behind Nginx and Kubernetes HPA.
2. **Async Provisioning Queue**: `POST /instances`, `stop`, `start`, and `terminate` return `202 Accepted` immediately with a job ID; Celery workers handle Docker provisioning and `usage_records` metering out-of-band.
3. **Tenant Network & Storage Isolation**: Each user gets a dedicated Docker bridge network (`minicloud-net-<user_id>`) and dedicated MinIO S3 bucket (`minicloud-<user_id>`).
4. **Read/Write Database Split**: Write operations go through `pgbouncer` to the PostgreSQL primary, while dashboard reads, instance listings, and billing queries route through `pgbouncer-ro` to the streaming read replica.
