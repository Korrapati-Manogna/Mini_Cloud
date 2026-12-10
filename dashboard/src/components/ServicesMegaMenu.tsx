import { useMemo, useState } from "react";

import { AwsServiceItem } from "../api/client";
import { AwsCategoryIcon, AwsServiceIcon, AwsServiceKey } from "./AwsIcons";
import { ConsoleRoute, hrefToRoute } from "./ConsoleLayout";

const DEEP_ICON_MAP: Record<string, AwsServiceKey> = {
  ec2: "ec2",
  s3: "s3",
  iam: "iam",
  cloudwatch: "cloudwatch",
  vpc: "vpc",
  rds: "rds",
  lambda: "lambda",
  cloudtrail: "cloudtrail",
  budgets: "billing",
  "cost-explorer": "billing",
};

interface ServicesMegaMenuProps {
  open: boolean;
  awsServices: AwsServiceItem[];
  favoriteSlugs: string[];
  recentSlugs: string[];
  onToggleFavorite: (slug: string) => void;
  onSelectRoute: (route: ConsoleRoute, slug?: string) => void;
  onClose: () => void;
}

export function ServicesMegaMenu({
  open,
  awsServices,
  favoriteSlugs,
  recentSlugs,
  onToggleFavorite,
  onSelectRoute,
  onClose,
}: ServicesMegaMenuProps) {
  const [selectedCat, setSelectedCat] = useState<string>("RECENT");
  const [query, setQuery] = useState("");

  const categories = useMemo(
    () => Array.from(new Set(awsServices.map((s) => s.category))),
    [awsServices]
  );

  const visibleServices = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (q) {
      return awsServices.filter(
        (s) =>
          s.name.toLowerCase().includes(q) ||
          s.short_name.toLowerCase().includes(q) ||
          s.category.toLowerCase().includes(q) ||
          s.description.toLowerCase().includes(q)
      );
    }
    if (selectedCat === "RECENT") {
      const rec = recentSlugs
        .map((slug) => awsServices.find((s) => s.slug === slug))
        .filter((s): s is AwsServiceItem => Boolean(s));
      return rec.length > 0 ? rec : awsServices.filter((s) => s.has_deep_console);
    }
    if (selectedCat === "ALL") {
      return [...awsServices].sort((a, b) => a.name.localeCompare(b.name));
    }
    return awsServices.filter((s) => s.category === selectedCat);
  }, [awsServices, query, selectedCat, recentSlugs]);

  if (!open) return null;

  const openService = (svc: AwsServiceItem) => {
    const target = hrefToRoute(svc.console_route);
    onSelectRoute(target ?? `service:${svc.slug}`, svc.slug);
    onClose();
  };

  return (
    <div
      className="aws-mega-backdrop"
      role="dialog"
      aria-label="AWS Services Mega Menu"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="aws-mega-panel">
        <div className="aws-mega-cats">
          <button
            type="button"
            className={`aws-mega-cat-btn ${selectedCat === "RECENT" && !query ? "active" : ""}`}
            onClick={() => {
              setQuery("");
              setSelectedCat("RECENT");
            }}
          >
            <span>Recently visited &amp; Core</span>
            <span>{recentSlugs.length || 9}</span>
          </button>
          <button
            type="button"
            className={`aws-mega-cat-btn ${selectedCat === "ALL" && !query ? "active" : ""}`}
            onClick={() => {
              setQuery("");
              setSelectedCat("ALL");
            }}
          >
            <span>All services (A–Z)</span>
            <span>{awsServices.length}</span>
          </button>
          <div style={{ height: 1, background: "#26313f", margin: "6px 4px" }} />
          {categories.map((cat) => {
            const count = awsServices.filter((s) => s.category === cat).length;
            return (
              <button
                key={cat}
                type="button"
                className={`aws-mega-cat-btn ${selectedCat === cat && !query ? "active" : ""}`}
                onClick={() => {
                  setQuery("");
                  setSelectedCat(cat);
                }}
              >
                <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {cat}
                </span>
                <span style={{ opacity: 0.7 }}>{count}</span>
              </button>
            );
          })}
        </div>

        <div className="aws-mega-main">
          <div className="aws-mega-search-row">
            <input
              type="text"
              className="aws-mega-search-input"
              placeholder={`Search all ${awsServices.length} AWS services (e.g., EC2, Bedrock, DynamoDB, Athena)...`}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              autoFocus
            />
            <button
              type="button"
              className="aws-fav-trigger"
              onClick={() => {
                onSelectRoute("services");
                onClose();
              }}
            >
              Open Full Directory
            </button>
            <button type="button" className="aws-fav-trigger" onClick={onClose}>
              Close (Esc)
            </button>
          </div>

          <div className="aws-mega-grid">
            {visibleServices.map((svc) => {
              const starred = favoriteSlugs.includes(svc.slug);
              return (
                <div key={svc.slug} className="aws-mega-card" onClick={() => openService(svc)}>
                  <div style={{ display: "flex", gap: "0.55rem", alignItems: "flex-start", minWidth: 0 }}>
                    {DEEP_ICON_MAP[svc.slug] ? (
                      <AwsServiceIcon service={DEEP_ICON_MAP[svc.slug]} size={28} />
                    ) : (
                      <AwsCategoryIcon category={svc.category} size={28} />
                    )}
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 700, fontSize: "0.84rem", color: "#ffffff" }}>
                        {svc.short_name}
                      </div>
                      <div style={{ fontSize: "0.74rem", color: "#8d99ae", lineHeight: 1.35 }}>
                        {svc.description}
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-label={starred ? `Unpin ${svc.short_name}` : `Pin ${svc.short_name} to Favorites`}
                    className={`aws-star-btn ${starred ? "starred" : ""}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      onToggleFavorite(svc.slug);
                    }}
                    title={starred ? "Remove from Favorites bar" : "Pin to Favorites bar"}
                  >
                    {starred ? "★" : "☆"}
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
