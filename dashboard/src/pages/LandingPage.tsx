import { useEffect, useState } from "react";
import heroArtUrl from "../assets/aws-cloud-hero.jpg";
import { AwsServiceItem, PlatformCatalog } from "../api/client";
import { AnimatedArchitectureDiagram } from "../components/AnimatedArchitectureDiagram";
import { AwsCategoryIcon, AwsServiceIcon, AwsServiceKey, MiniCloudBrandLogo } from "../components/AwsIcons";

interface LandingPageProps {
  catalog: PlatformCatalog | null;
  awsServices: AwsServiceItem[];
  onNavigateAuth: (mode: "login" | "signup") => void;
}

type ServiceCategory = "all" | "compute" | "storage" | "security" | "operations";

interface ServiceItem {
  category: Exclude<ServiceCategory, "all">;
  service: AwsServiceKey;
  awsEquivalent: string;
  title: string;
  description: string;
}

const SERVICES: ServiceItem[] = [
  {
    category: "compute",
    service: "ec2",
    awsEquivalent: "Amazon EC2",
    title: "Compute Instances (EC2)",
    description:
      "Provision isolated Docker containers from the live AMI and instance-type catalog with enforced CPU/RAM limits and instant reverse-proxy routing.",
  },
  {
    category: "storage",
    service: "s3",
    awsEquivalent: "Amazon S3",
    title: "Object Storage (S3 / MinIO)",
    description:
      "Dedicated per-user S3 buckets with folder-prefix browsing, multipart uploads, downloads, path traversal protection, and quota caps.",
  },
  {
    category: "security",
    service: "iam",
    awsEquivalent: "AWS IAM",
    title: "Identity, Roles & Quotas (IAM)",
    description:
      "Argon2id password hashing, short-lived JWT access + refresh tokens, role-based access control, and live admin quota & catalog management.",
  },
  {
    category: "operations",
    service: "cloudwatch",
    awsEquivalent: "Amazon CloudWatch",
    title: "Observability & Job Telemetry",
    description:
      "Prometheus metrics, live control-plane health probes, structured X-Request-ID logging, async Celery job tracking, and Grafana dashboards.",
  },
  {
    category: "compute",
    service: "elb",
    awsEquivalent: "ELB & Auto Scaling",
    title: "Stateless Replicas & Async Queue",
    description:
      "Stateless FastAPI replicas behind Nginx failover and Kubernetes HPA, backed by Redis read caching, rate limiting, and PgBouncer pools.",
  },
  {
    category: "operations",
    service: "billing",
    awsEquivalent: "AWS Billing",
    title: "Metering & Cost Management",
    description:
      "Runtime interval metering across stop/start transitions with per-type cost summaries and downloadable CSV billing reports.",
  },
];

const CATEGORY_TABS: { id: ServiceCategory; label: string }[] = [
  { id: "all", label: "All Services" },
  { id: "compute", label: "Compute & Scaling" },
  { id: "storage", label: "Object Storage" },
  { id: "security", label: "Security & IAM" },
  { id: "operations", label: "Observability & Billing" },
];

export function LandingPage({ catalog, awsServices, onNavigateAuth }: LandingPageProps) {
  const [category, setCategory] = useState<ServiceCategory>("all");
  const [activeExplorerCat, setActiveExplorerCat] = useState<string>("");
  const [explorerQuery, setExplorerQuery] = useState("");

  const defaults = catalog?.defaults;
  const appName = defaults?.app_name ?? "Mini Cloud";
  const currency = defaults?.currency ?? "USD";
  const defaultRegion =
    catalog?.regions.find((r) => r.is_default) ?? catalog?.regions[0] ?? null;
  const instanceTypes = catalog?.instance_types ?? [];
  const images = catalog?.images ?? [];
  const awsCategories = Array.from(new Set(awsServices.map((s) => s.category)));

  useEffect(() => {
    if (!activeExplorerCat && awsCategories.length > 0) {
      setActiveExplorerCat(awsCategories[0]);
    }
  }, [activeExplorerCat, awsCategories]);

  const explorerServices = awsServices.filter((s) => {
    const q = explorerQuery.trim().toLowerCase();
    if (q) {
      return (
        s.name.toLowerCase().includes(q) ||
        s.short_name.toLowerCase().includes(q) ||
        s.description.toLowerCase().includes(q)
      );
    }
    return activeExplorerCat ? s.category === activeExplorerCat : true;
  });

  const visibleServices =
    category === "all" ? SERVICES : SERVICES.filter((s) => s.category === category);

  return (
    <div className="aws-public-page">
      <header className="aws-pub-nav">
        <div className="aws-pub-nav-inner">
          <div className="aws-brand" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}>
            <MiniCloudBrandLogo size={32} />
            <div className="aws-brand-mark">
              <span className="aws-brand-text">{appName.toLowerCase()}</span>
              <span className="aws-brand-smile" />
            </div>
          </div>

          <nav className="aws-pub-links" aria-label="Primary">
            <a className="aws-pub-link" href="#services">
              Products
            </a>
            <a className="aws-pub-link" href="#architecture">
              Architecture
            </a>
            <a className="aws-pub-link" href="#pricing">
              Pricing
            </a>
            <a className="aws-pub-link" href="/docs" target="_blank" rel="noreferrer">
              API Docs
            </a>
          </nav>

          <div className="aws-pub-actions">
            <button
              type="button"
              className="aws-btn aws-btn-outline-light"
              onClick={() => onNavigateAuth("login")}
            >
              Sign In to the Console
            </button>
            <button
              type="button"
              className="aws-btn aws-btn-orange"
              onClick={() => onNavigateAuth("signup")}
            >
              Create Account
            </button>
          </div>
        </div>
      </header>

      <section className="aws-hero">
        <div className="aws-hero-inner">
          <div>
            <span className="aws-hero-eyebrow">
              <span className="aws-live-dot" />
              {appName} {defaultRegion ? `· ${defaultRegion.code} (${defaultRegion.name})` : ""}
            </span>
            <h1>Build, scale, and meter cloud infrastructure from one self-service console.</h1>
            <p>
              {appName} follows AWS control-plane architecture—stateless FastAPI replicas behind
              Nginx, async Celery provisioning over Redis, isolated tenant Docker networks,
              S3-compatible MinIO buckets, and real-time Prometheus + Grafana telemetry.
            </p>
            <div className="aws-hero-cta">
              <button
                type="button"
                className="aws-btn aws-btn-orange"
                onClick={() => onNavigateAuth("signup")}
              >
                Get Started for Free
              </button>
              <button
                type="button"
                className="aws-btn aws-btn-outline-light"
                onClick={() => onNavigateAuth("login")}
              >
                Open Management Console
              </button>
            </div>
            <div className="aws-hero-meta-strip">
              <span className="aws-hero-meta-pill">
                {defaultRegion ? `Region ${defaultRegion.code} (${defaultRegion.availability_zone})` : "Loading region..."}
              </span>
              <span className="aws-hero-meta-pill">
                {awsServices.length > 0
                  ? `${awsServices.length} AWS Services · ${awsCategories.length} Categories`
                  : catalog
                    ? `${instanceTypes.length} Instance Profiles · ${images.length} AMIs`
                    : "Loading catalog..."}
              </span>
              <span className="aws-hero-meta-pill">
                {defaults ? `${defaults.rate_limit_requests} req/${defaults.rate_limit_window_seconds}s Rate Limit` : "Redis Protected"}
              </span>
            </div>
          </div>

          <div className="aws-hero-art-card">
            <img
              src={heroArtUrl}
              alt="Isometric cloud infrastructure topology with load balancer, compute nodes, and object storage"
              className="aws-hero-art-img"
            />
            <div className="aws-hero-art-caption">
              <div>
                <div className="aws-hero-stat-val">
                  {defaults
                    ? `${defaults.default_max_instances} VMs / ${defaults.default_max_storage_mb} MB`
                    : "loading..."}
                </div>
                <div className="aws-hero-stat-label">Default per-account IAM quotas</div>
              </div>
              <div>
                <div className="aws-hero-stat-val">
                  {defaultRegion ? `*.${defaultRegion.endpoint_suffix}` : "loading..."}
                </div>
                <div className="aws-hero-stat-label">Per-instance Nginx reverse proxy</div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section id="services" className="aws-section">
        <div className="aws-section-header">
          <div>
            <h2>Explore {appName} Services</h2>
            <p>
              Filter cloud capabilities below—every module connects directly to live backend APIs.
            </p>
          </div>
        </div>

        <div className="aws-cat-tabs" role="tablist" aria-label="Service categories">
          {CATEGORY_TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={category === tab.id}
              className={`aws-cat-tab ${category === tab.id ? "active" : ""}`}
              onClick={() => setCategory(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="aws-services-grid">
          {visibleServices.map((svc) => (
            <article key={svc.title} className="aws-service-card">
              <div className="aws-service-card-top">
                <AwsServiceIcon service={svc.service} size={40} />
                <div>
                  <span className="aws-service-tag">{svc.awsEquivalent}</span>
                  <h3>{svc.title}</h3>
                </div>
              </div>
              <p>{svc.description}</p>
            </article>
          ))}
        </div>

        {awsCategories.length > 0 && (
          <div style={{ marginTop: "2.75rem" }}>
            <div className="aws-section-header" style={{ marginBottom: "1rem" }}>
              <div>
                <h2>
                  Explore {awsServices.length} AWS Products Across {awsCategories.length} Categories
                </h2>
                <p>
                  Select any category in the rail below to inspect live AWS engines and DB-driven IaC blueprints.
                </p>
              </div>
              <input
                type="search"
                value={explorerQuery}
                onChange={(e) => setExplorerQuery(e.target.value)}
                placeholder={`Filter all ${awsServices.length} AWS services...`}
                style={{
                  padding: "0.55rem 0.9rem",
                  borderRadius: 8,
                  border: "1px solid #d5dbdb",
                  minWidth: 270,
                  fontSize: "0.9rem",
                }}
              />
            </div>

            <div className="aws-explorer-shell">
              <div className="aws-explorer-rail" role="tablist" aria-label="AWS Categories">
                {awsCategories.map((cat) => {
                  const count = awsServices.filter((s) => s.category === cat).length;
                  const isActive = !explorerQuery.trim() && activeExplorerCat === cat;
                  return (
                    <button
                      key={cat}
                      type="button"
                      className={`aws-explorer-cat ${isActive ? "active" : ""}`}
                      onClick={() => {
                        setExplorerQuery("");
                        setActiveExplorerCat(cat);
                      }}
                    >
                      <span>{cat}</span>
                      <span style={{ opacity: 0.72, fontSize: "0.78rem" }}>{count}</span>
                    </button>
                  );
                })}
              </div>

              <div className="aws-explorer-content">
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    marginBottom: "1rem",
                    flexWrap: "wrap",
                    gap: "0.5rem",
                  }}
                >
                  <div>
                    <strong style={{ fontSize: "1.1rem", color: "#0f141a" }}>
                      {explorerQuery.trim()
                        ? `Search results (${explorerServices.length})`
                        : `${activeExplorerCat} (${explorerServices.length})`}
                    </strong>
                  </div>
                  <button
                    type="button"
                    className="aws-btn aws-btn-orange"
                    onClick={() => onNavigateAuth("signup")}
                  >
                    Open {activeExplorerCat || "Console"}
                  </button>
                </div>

                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fill, minmax(230px, 1fr))",
                    gap: "0.85rem",
                  }}
                >
                  {explorerServices.map((svc) => (
                    <div
                      key={svc.slug}
                      style={{
                        padding: "0.9rem",
                        borderRadius: 10,
                        border: "1px solid #dedee3",
                        background: "#ffffff",
                        display: "flex",
                        flexDirection: "column",
                        gap: "0.45rem",
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                        <AwsCategoryIcon category={svc.category} size={28} />
                        <div>
                          <div style={{ fontWeight: 700, fontSize: "0.92rem", color: "#0f141a" }}>
                            {svc.name}
                          </div>
                          <div style={{ fontSize: "0.74rem", color: "#0972d3", fontWeight: 700 }}>
                            {svc.has_deep_console ? "Live Multi-Engine Console" : "DB Blueprint & IaC"}
                          </div>
                        </div>
                      </div>
                      <p style={{ margin: 0, fontSize: "0.82rem", color: "#545b64", lineHeight: 1.4 }}>
                        {svc.description}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </section>

      <section id="architecture" className="aws-section" style={{ paddingTop: 0 }}>
        <div className="aws-section-header">
          <div>
            <h2>Interactive Request &amp; Provisioning Pipeline</h2>
            <p>Click any layer below to inspect how requests flow through Mini Cloud.</p>
          </div>
        </div>
        <AnimatedArchitectureDiagram catalog={catalog} />
      </section>

      <section id="pricing" className="aws-white-band">
        <div className="aws-section">
          <div className="aws-section-header">
            <div>
              <h2>Live On-Demand Compute Catalog ({currency})</h2>
              <p>
                Instance profiles and hourly rates below are served live from{" "}
                <code>GET /catalog</code> and metered via PostgreSQL <code>usage_records</code>.
              </p>
            </div>
          </div>

          <div className="aws-pricing-grid">
            {instanceTypes.map((tier, idx) => (
              <div
                key={tier.name}
                className={`aws-price-card ${idx === 1 ? "featured" : ""}`}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "0.65rem" }}>
                  <AwsServiceIcon service="ec2" size={32} />
                  <span className="aws-service-tag">
                    {tier.display_name} ({tier.name})
                  </span>
                </div>
                <div className="aws-price-amount">
                  ${tier.hourly_rate_usd.toFixed(2)} <span>/ hour ({currency})</span>
                </div>
                <p style={{ margin: 0, color: "#545b64", fontSize: "0.9rem" }}>
                  {tier.description || "Isolated compute instance"}
                </p>
                <ul className="aws-spec-list">
                  <li>{tier.cpu_limit} vCPU (Docker nano_cpus enforced)</li>
                  <li>{tier.memory_limit_mb} MB RAM / swap limit</li>
                  <li>
                    Isolated network (<code>{defaults?.docker_network_prefix}-&lt;uid&gt;</code>)
                  </li>
                  <li>
                    Proxy routing (<code>*.{defaults?.instance_domain_suffix ?? "localhost"}</code>)
                  </li>
                </ul>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="aws-footer">
        <div className="aws-footer-inner">
          <div>
            <strong>{appName}</strong> — Self-Service Cloud Platform (
            {defaults?.environment ?? "production"})
          </div>
          <div style={{ display: "flex", gap: "1.25rem", flexWrap: "wrap" }}>
            <a href="/docs" target="_blank" rel="noreferrer">
              API Docs
            </a>
            <a href="/catalog" target="_blank" rel="noreferrer">
              Service Catalog JSON
            </a>
            <a href="/healthz" target="_blank" rel="noreferrer">
              Health Probe
            </a>
            <a href="/readyz" target="_blank" rel="noreferrer">
              Readiness Probe
            </a>
            {defaults?.grafana_url && (
              <a href={defaults.grafana_url} target="_blank" rel="noreferrer">
                Grafana
              </a>
            )}
            {defaults?.prometheus_url && (
              <a href={defaults.prometheus_url} target="_blank" rel="noreferrer">
                Prometheus
              </a>
            )}
          </div>
        </div>
      </footer>
    </div>
  );
}
