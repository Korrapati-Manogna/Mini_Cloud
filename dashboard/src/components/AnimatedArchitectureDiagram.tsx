import { useState } from "react";
import { PlatformCatalog } from "../api/client";
import { AwsServiceIcon, AwsServiceKey } from "./AwsIcons";

interface ArchitectureNode {
  id: string;
  label: string;
  sublabel: string;
  service: AwsServiceKey;
  detail: string;
}

export function AnimatedArchitectureDiagram({ catalog }: { catalog: PlatformCatalog | null }) {
  const [selectedId, setSelectedId] = useState<string>("elb");
  const defaults = catalog?.defaults;

  const nodes: ArchitectureNode[] = [
    {
      id: "elb",
      label: "Nginx ELB & Proxy",
      sublabel: "proxy_next_upstream",
      service: "elb",
      detail: `Routes platform traffic across stateless API replicas and maps instance-<id>.${
        defaults?.instance_domain_suffix ?? "localhost"
      } directly to isolated containers.`,
    },
    {
      id: "api",
      label: "Stateless FastAPI",
      sublabel: "JWT + Redis Rate Limit",
      service: "iam",
      detail: `Zero in-memory sessions and zero Docker socket mounts. Enforces ${
        defaults?.rate_limit_requests ?? 60
      } req/${defaults?.rate_limit_window_seconds ?? 60}s per-user rate limits and returns 202 Accepted immediately.`,
    },
    {
      id: "queue",
      label: "Celery + Redis Queue",
      sublabel: "Async Provisioning",
      service: "cloudwatch",
      detail:
        "Decouples slow container pull/start/stop/terminate operations from HTTP threads while caching frequent reads in Redis.",
    },
    {
      id: "ec2",
      label: "Worker Docker Engine",
      sublabel: "cap_drop=ALL Sandbox",
      service: "ec2",
      detail: `Only workers mount /var/run/docker.sock. Launches unprivileged containers on per-user bridge networks (${
        defaults?.docker_network_prefix ?? "minicloud-net"
      }-<uid>).`,
    },
    {
      id: "s3",
      label: "MinIO S3 & Postgres",
      sublabel: "PgBouncer + Replica",
      service: "s3",
      detail: `Writes route through PgBouncer to Primary Postgres; reads use the streaming Read Replica; S3 objects isolate in ${
        defaults?.minio_bucket_prefix ?? "minicloud"
      }-<uid> buckets.`,
    },
  ];

  const activeNode = nodes.find((n) => n.id === selectedId) ?? nodes[0];

  return (
    <div className="aws-arch-box">
      <div className="aws-arch-flow">
        {nodes.map((node, idx) => (
          <div key={node.id} className="aws-arch-step">
            <button
              type="button"
              className={`aws-arch-node ${selectedId === node.id ? "active" : ""}`}
              onClick={() => setSelectedId(node.id)}
            >
              <AwsServiceIcon service={node.service} size={34} />
              <div className="aws-arch-node-text">
                <strong>{node.label}</strong>
                <span>{node.sublabel}</span>
              </div>
            </button>
            {idx < nodes.length - 1 && (
              <div className="aws-arch-connector" aria-hidden="true">
                <svg viewBox="0 0 48 16" width="48" height="16">
                  <line x1="2" y1="8" x2="40" y2="8" stroke="#879596" strokeWidth="2" strokeDasharray="4 4" />
                  <polygon points="39,4 47,8 39,12" fill="#FF9900" />
                  <circle className="aws-arch-packet" cx="6" cy="8" r="3" fill="#FF9900" />
                </svg>
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="aws-arch-detail">
        <AwsServiceIcon service={activeNode.service} size={30} />
        <div>
          <div style={{ fontWeight: 700, fontSize: "0.95rem", color: "#16191f" }}>
            {activeNode.label} — {activeNode.sublabel}
          </div>
          <div style={{ fontSize: "0.88rem", color: "#545b64", marginTop: "0.2rem" }}>
            {activeNode.detail}
          </div>
        </div>
      </div>
    </div>
  );
}
