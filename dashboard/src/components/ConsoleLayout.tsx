import { ReactNode, useEffect, useMemo, useState } from "react";
import AppLayout from "@cloudscape-design/components/app-layout";
import Autosuggest from "@cloudscape-design/components/autosuggest";
import BreadcrumbGroup from "@cloudscape-design/components/breadcrumb-group";
import Flashbar, { FlashbarProps } from "@cloudscape-design/components/flashbar";
import SideNavigation, { SideNavigationProps } from "@cloudscape-design/components/side-navigation";
import TopNavigation from "@cloudscape-design/components/top-navigation";

import {
  AwsServiceItem,
  ComputeInstance,
  PlatformCatalog,
  StorageObjectInfo,
  User,
} from "../api/client";
import { AwsCategoryIcon, AwsServiceIcon, AwsServiceKey } from "./AwsIcons";
import { CloudShellDrawer } from "./CloudShellDrawer";
import { ServicesMegaMenu } from "./ServicesMegaMenu";

export type ConsoleRoute =
  | "home"
  | "services"
  | "ec2"
  | "ec2-launch"
  | "s3"
  | "iam"
  | "billing"
  | "cloudwatch"
  | "vpc"
  | "rds"
  | "lambda"
  | "cloudtrail"
  | "dynamodb"
  | "sqs"
  | "sns"
  | "step-functions"
  | "eventbridge"
  | "kms"
  | "secrets-manager"
  | "api-gateway"
  | "route53"
  | "cloudfront"
  | "containers"
  | "cloudformation"
  | "ssm"
  | "bedrock"
  | `service:${string}`;

interface ConsoleLayoutProps {
  user: User;
  catalog: PlatformCatalog | null;
  awsServices: AwsServiceItem[];
  instances: ComputeInstance[];
  storageObjects: StorageObjectInfo[];
  selectedRegion: string;
  onSelectRegion: (code: string) => void;
  route: ConsoleRoute;
  onNavigate: (route: ConsoleRoute) => void;
  onSearchSelectResource: (
    target:
      | { kind: "route"; route: ConsoleRoute }
      | { kind: "instance"; instance: ComputeInstance }
      | { kind: "object"; obj: StorageObjectInfo }
  ) => void;
  onSignOut: () => void;
  darkMode: boolean;
  onToggleTheme: () => void;
  compactDensity: boolean;
  onToggleDensity: () => void;
  notifications: FlashbarProps.MessageDefinition[];
  splitPanel?: ReactNode;
  splitPanelOpen?: boolean;
  onSplitPanelToggle?: (open: boolean) => void;
  tools?: ReactNode;
  toolsOpen: boolean;
  onToolsChange: (open: boolean) => void;
  children: ReactNode;
}

const STATIC_BREADCRUMBS: Record<string, { text: string; href: string }[]> = {
  home: [{ text: "Console Home", href: "#/home" }],
  services: [
    { text: "Console Home", href: "#/home" },
    { text: "All Services", href: "#/services" },
  ],
  ec2: [
    { text: "Console Home", href: "#/home" },
    { text: "EC2", href: "#/ec2" },
    { text: "Instances", href: "#/ec2" },
  ],
  "ec2-launch": [
    { text: "Console Home", href: "#/home" },
    { text: "EC2", href: "#/ec2" },
    { text: "Launch an instance", href: "#/ec2/launch" },
  ],
  lambda: [
    { text: "Console Home", href: "#/home" },
    { text: "Lambda", href: "#/lambda" },
    { text: "Functions", href: "#/lambda" },
  ],
  s3: [
    { text: "Console Home", href: "#/home" },
    { text: "S3", href: "#/s3" },
    { text: "Buckets & Objects", href: "#/s3" },
  ],
  rds: [
    { text: "Console Home", href: "#/home" },
    { text: "RDS", href: "#/rds" },
    { text: "Databases", href: "#/rds" },
  ],
  vpc: [
    { text: "Console Home", href: "#/home" },
    { text: "VPC", href: "#/vpc" },
    { text: "Your VPCs", href: "#/vpc" },
  ],
  iam: [
    { text: "Console Home", href: "#/home" },
    { text: "IAM", href: "#/iam" },
    { text: "Identity, Keys & Quotas", href: "#/iam" },
  ],
  cloudtrail: [
    { text: "Console Home", href: "#/home" },
    { text: "CloudTrail", href: "#/cloudtrail" },
    { text: "Event history", href: "#/cloudtrail" },
  ],
  billing: [
    { text: "Console Home", href: "#/home" },
    { text: "Billing & Cost Management", href: "#/billing" },
  ],
  cloudwatch: [
    { text: "Console Home", href: "#/home" },
    { text: "CloudWatch & Alarms", href: "#/cloudwatch" },
  ],
  dynamodb: [{ text: "Console Home", href: "#/home" }, { text: "DynamoDB", href: "#/dynamodb" }],
  sqs: [{ text: "Console Home", href: "#/home" }, { text: "Amazon SQS", href: "#/sqs" }],
  sns: [{ text: "Console Home", href: "#/home" }, { text: "Amazon SNS", href: "#/sns" }],
  "step-functions": [{ text: "Console Home", href: "#/home" }, { text: "Step Functions", href: "#/step-functions" }],
  eventbridge: [{ text: "Console Home", href: "#/home" }, { text: "EventBridge", href: "#/eventbridge" }],
  kms: [{ text: "Console Home", href: "#/home" }, { text: "AWS KMS", href: "#/kms" }],
  "secrets-manager": [{ text: "Console Home", href: "#/home" }, { text: "Secrets Manager", href: "#/secrets-manager" }],
  "api-gateway": [{ text: "Console Home", href: "#/home" }, { text: "API Gateway", href: "#/api-gateway" }],
  route53: [{ text: "Console Home", href: "#/home" }, { text: "Route 53", href: "#/route53" }],
  cloudfront: [{ text: "Console Home", href: "#/home" }, { text: "CloudFront", href: "#/cloudfront" }],
  containers: [{ text: "Console Home", href: "#/home" }, { text: "ECS / EKS / ECR", href: "#/containers" }],
  cloudformation: [{ text: "Console Home", href: "#/home" }, { text: "CloudFormation", href: "#/cloudformation" }],
  ssm: [{ text: "Console Home", href: "#/home" }, { text: "Systems Manager", href: "#/ssm" }],
  bedrock: [{ text: "Console Home", href: "#/home" }, { text: "Amazon Bedrock", href: "#/bedrock" }],
};

// Inline AWS-style orange cube SVG data URI for TopNavigation logo
const BRAND_LOGO_DATA_URI =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36"><rect width="36" height="36" rx="6" fill="#232F3E"/><path d="M18 6L28 11.5V22.5L18 28L8 22.5V11.5L18 6Z" stroke="#FF9900" stroke-width="2" fill="rgba(255,153,0,0.16)"/><path d="M18 6V17M18 17L28 11.5M18 17L8 11.5M18 17V28" stroke="#FF9900" stroke-width="1.6"/><path d="M10 30.5C13.5 32.8 22.5 32.8 26 30.5" stroke="#FF9900" stroke-width="2.2" stroke-linecap="round"/></svg>'
  );

export function routeToHref(route: ConsoleRoute): string {
  if (route.startsWith("service:")) {
    return `#/service/${route.slice("service:".length)}`;
  }
  switch (route) {
    case "home":
      return "#/home";
    case "services":
      return "#/services";
    case "ec2":
      return "#/ec2";
    case "ec2-launch":
      return "#/ec2/launch";
    case "lambda":
      return "#/lambda";
    case "s3":
      return "#/s3";
    case "rds":
      return "#/rds";
    case "vpc":
      return "#/vpc";
    case "iam":
      return "#/iam";
    case "cloudtrail":
      return "#/cloudtrail";
    case "billing":
      return "#/billing";
    case "cloudwatch":
      return "#/cloudwatch";
    case "dynamodb":
    case "sqs":
    case "sns":
    case "step-functions":
    case "eventbridge":
    case "kms":
    case "secrets-manager":
    case "api-gateway":
    case "route53":
    case "cloudfront":
    case "containers":
    case "cloudformation":
    case "ssm":
    case "bedrock":
      return `#/${route}`;
    default:
      return "#/home";
  }
}

export function hrefToRoute(href: string): ConsoleRoute | null {
  if (href.startsWith("#/service/")) {
    const slug = href.slice("#/service/".length).trim();
    return slug ? (`service:${slug}` as ConsoleRoute) : "services";
  }
  switch (href) {
    case "#/home":
      return "home";
    case "#/services":
      return "services";
    case "#/ec2":
      return "ec2";
    case "#/ec2/launch":
      return "ec2-launch";
    case "#/lambda":
      return "lambda";
    case "#/s3":
      return "s3";
    case "#/rds":
      return "rds";
    case "#/vpc":
      return "vpc";
    case "#/iam":
      return "iam";
    case "#/cloudtrail":
      return "cloudtrail";
    case "#/billing":
      return "billing";
    case "#/cloudwatch":
      return "cloudwatch";
    case "#/dynamodb":
      return "dynamodb";
    case "#/sqs":
      return "sqs";
    case "#/sns":
      return "sns";
    case "#/step-functions":
      return "step-functions";
    case "#/eventbridge":
      return "eventbridge";
    case "#/kms":
      return "kms";
    case "#/secrets-manager":
      return "secrets-manager";
    case "#/api-gateway":
      return "api-gateway";
    case "#/route53":
      return "route53";
    case "#/cloudfront":
      return "cloudfront";
    case "#/containers":
      return "containers";
    case "#/cloudformation":
      return "cloudformation";
    case "#/ssm":
      return "ssm";
    case "#/bedrock":
      return "bedrock";
    default:
      return null;
  }
}

export function ConsoleLayout({
  user,
  catalog,
  awsServices,
  instances,
  storageObjects,
  selectedRegion,
  onSelectRegion,
  route,
  onNavigate,
  onSearchSelectResource,
  onSignOut,
  darkMode,
  onToggleTheme,
  compactDensity,
  onToggleDensity,
  notifications,
  splitPanel,
  splitPanelOpen,
  onSplitPanelToggle,
  tools,
  toolsOpen,
  onToolsChange,
  children,
}: ConsoleLayoutProps) {
  const [searchValue, setSearchValue] = useState("");
  const [megaOpen, setMegaOpen] = useState(false);
  const [cloudShellOpen, setCloudShellOpen] = useState(false);
  const [favoriteSlugs, setFavoriteSlugs] = useState<string[]>(() => {
    try {
      const saved = localStorage.getItem("minicloud_fav_services");
      if (saved) return JSON.parse(saved) as string[];
    } catch {
      // ignore
    }
    return ["ec2", "s3", "lambda", "rds", "dynamodb", "vpc", "iam", "cloudwatch", "bedrock"];
  });
  const [recentSlugs, setRecentSlugs] = useState<string[]>(() => {
    try {
      const saved = localStorage.getItem("minicloud_recent_services");
      if (saved) return JSON.parse(saved) as string[];
    } catch {
      // ignore
    }
    return ["ec2", "lambda", "s3", "dynamodb", "rds"];
  });

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMegaOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const toggleFavorite = (slug: string) => {
    setFavoriteSlugs((prev) => {
      const next = prev.includes(slug) ? prev.filter((s) => s !== slug) : [...prev, slug];
      localStorage.setItem("minicloud_fav_services", JSON.stringify(next));
      return next;
    });
  };

  const navigateWithRecent = (nextRoute: ConsoleRoute, explicitSlug?: string) => {
    const slug =
      explicitSlug ||
      (nextRoute.startsWith("service:") ? nextRoute.slice("service:".length) : nextRoute);
    if (slug && slug !== "home" && slug !== "services") {
      setRecentSlugs((prev) => {
        const next = [slug, ...prev.filter((s) => s !== slug)].slice(0, 12);
        localStorage.setItem("minicloud_recent_services", JSON.stringify(next));
        return next;
      });
    }
    onNavigate(nextRoute);
  };

  const formattedAccountId = useMemo(() => {
    const raw = user.id.replace(/-/g, "").slice(0, 12);
    return `${raw.slice(0, 4)}-${raw.slice(4, 8)}-${raw.slice(8, 12)}`;
  }, [user.id]);

  const defaults = catalog?.defaults;
  const appName = defaults?.app_name ?? "Mini Cloud";
  const regions = catalog?.regions ?? [];
  const activeRegionObj = regions.find((r) => r.code === selectedRegion) ?? regions[0];

  const searchOptions = useMemo(() => {
    const coreOpts = [
      { value: "route:home", label: "Console Home", description: "Dashboard & widgets" },
      {
        value: "route:services",
        label: `All Services Directory (${awsServices.length})`,
        description: "Browse all 22 AWS categories",
      },
      { value: "route:ec2-launch", label: "EC2 — Launch Instance", description: "3-step launch wizard" },
    ];
    const catalogOpts = awsServices.map((svc) => ({
      value: `aws:${svc.console_route}`,
      label: `${svc.name} (${svc.short_name})`,
      description: `${svc.category} · ${svc.has_deep_console ? "Live Console" : "IaC Workbench"}`,
    }));
    const instOpts = instances.map((i) => ({
      value: `ec2:${i.id}`,
      label: `EC2: ${i.name} (${i.status})`,
      description: `${i.instance_type} · ${i.id.slice(0, 8)}`,
    }));
    const s3Opts = storageObjects.map((o) => ({
      value: `s3:${o.key}`,
      label: `S3: ${o.key}`,
      description: `${o.size_bytes} bytes`,
    }));
    return [...coreOpts, ...catalogOpts, ...instOpts, ...s3Opts];
  }, [awsServices, instances, storageObjects]);

  const breadcrumbs = useMemo(() => {
    if (route.startsWith("service:")) {
      const slug = route.slice("service:".length);
      const svc = awsServices.find((s) => s.slug === slug);
      return [
        { text: "Console Home", href: "#/home" },
        { text: "All Services", href: "#/services" },
        { text: svc ? svc.name : slug, href: `#/service/${slug}` },
      ];
    }
    return STATIC_BREADCRUMBS[route] ?? [{ text: "Console Home", href: "#/home" }];
  }, [awsServices, route]);

  const serviceDropdownItems = useMemo(() => {
    const deepItems = [
      { id: "#/services", text: `All Services Directory (${awsServices.length || 220})` },
      { id: "#/home", text: "Console Home" },
      { id: "#/ec2", text: "EC2 — Virtual Compute Instances" },
      { id: "#/lambda", text: "Lambda — Serverless Functions" },
      { id: "#/s3", text: "S3 — Scalable Object Storage" },
      { id: "#/rds", text: "RDS — Managed PostgreSQL & Redis" },
      { id: "#/vpc", text: "VPC — Isolated Tenant Networking" },
      { id: "#/iam", text: "IAM — Users, Keys, Quotas & Catalog" },
      { id: "#/cloudtrail", text: "CloudTrail — Immutable Audit Log" },
      { id: "#/cloudwatch", text: "CloudWatch — Metrics, Logs & Alarms" },
      { id: "#/billing", text: "Billing & Cost Management" },
      { id: "#/dynamodb", text: "DynamoDB — NoSQL Tables & Items" },
      { id: "#/sqs", text: "SQS — Standard & FIFO Queues" },
      { id: "#/sns", text: "SNS — Pub/Sub Topics" },
      { id: "#/step-functions", text: "Step Functions — ASL Workflows" },
      { id: "#/eventbridge", text: "EventBridge — Event Bus & Rules" },
      { id: "#/kms", text: "KMS — Cryptographic Keys" },
      { id: "#/secrets-manager", text: "Secrets Manager — Encrypted Vault" },
      { id: "#/api-gateway", text: "API Gateway — REST/HTTP Proxy" },
      { id: "#/route53", text: "Route 53 — Hosted DNS Zones" },
      { id: "#/cloudfront", text: "CloudFront — CDN Distributions" },
      { id: "#/containers", text: "ECS / EKS / ECR — Containers" },
      { id: "#/cloudformation", text: "CloudFormation — IaC Stacks" },
      { id: "#/ssm", text: "Systems Manager — Params & RunCmd" },
      { id: "#/bedrock", text: "Bedrock — GenAI Playground" },
    ];
    const spotlightCategories = [
      "Machine Learning & AI",
      "Containers",
      "Analytics",
      "Developer Tools",
      "Application Integration",
    ];
    const spotlightItems = spotlightCategories.flatMap((cat) =>
      awsServices
        .filter((s) => s.category === cat && !s.has_deep_console)
        .slice(0, 2)
        .map((s) => ({
          id: s.console_route,
          text: `${s.short_name} (${cat})`,
        }))
    );
    return [...deepItems, ...spotlightItems];
  }, [awsServices]);

  const navItems: SideNavigationProps.Item[] = [
    { type: "link", text: "Console Home", href: "#/home" },
    {
      type: "link",
      text: `All Services (${awsServices.length || 220})`,
      href: "#/services",
    },
    {
      type: "section",
      text: "Compute & Containers",
      items: [
        { type: "link", text: "EC2 Instances", href: "#/ec2" },
        { type: "link", text: "Launch EC2 Wizard", href: "#/ec2/launch" },
        { type: "link", text: "AWS Lambda", href: "#/lambda" },
        { type: "link", text: "ECS / EKS / Fargate / ECR", href: "#/containers" },
      ],
    },
    {
      type: "section",
      text: "Storage & Databases",
      items: [
        { type: "link", text: "Amazon S3", href: "#/s3" },
        { type: "link", text: "Amazon RDS", href: "#/rds" },
        { type: "link", text: "Amazon DynamoDB", href: "#/dynamodb" },
      ],
    },
    {
      type: "section",
      text: "Application Integration",
      items: [
        { type: "link", text: "Amazon SQS", href: "#/sqs" },
        { type: "link", text: "Amazon SNS", href: "#/sns" },
        { type: "link", text: "AWS Step Functions", href: "#/step-functions" },
        { type: "link", text: "Amazon EventBridge", href: "#/eventbridge" },
      ],
    },
    {
      type: "section",
      text: "Networking, Edge & Security",
      items: [
        { type: "link", text: "Amazon VPC", href: "#/vpc" },
        { type: "link", text: "API Gateway", href: "#/api-gateway" },
        { type: "link", text: "Route 53 DNS", href: "#/route53" },
        { type: "link", text: "CloudFront CDN", href: "#/cloudfront" },
        { type: "link", text: "IAM, Keys & Catalog", href: "#/iam" },
        { type: "link", text: "AWS KMS", href: "#/kms" },
        { type: "link", text: "Secrets Manager", href: "#/secrets-manager" },
        { type: "link", text: "AWS CloudTrail", href: "#/cloudtrail" },
      ],
    },
    {
      type: "section",
      text: "Operations, IaC & GenAI",
      items: [
        { type: "link", text: "CloudFormation Stacks", href: "#/cloudformation" },
        { type: "link", text: "Systems Manager (SSM)", href: "#/ssm" },
        { type: "link", text: "Amazon Bedrock AI", href: "#/bedrock" },
        { type: "link", text: "CloudWatch & Alarms", href: "#/cloudwatch" },
        { type: "link", text: "Billing & Cost Management", href: "#/billing" },
      ],
    },
    { type: "divider" },
    { type: "link", text: "OpenAPI Docs (/docs)", href: "/docs", external: true },
    ...(defaults?.grafana_url
      ? [{ type: "link" as const, text: "Grafana Dashboard", href: defaults.grafana_url, external: true }]
      : []),
    ...(defaults?.prometheus_url
      ? [{ type: "link" as const, text: "Prometheus Metrics", href: defaults.prometheus_url, external: true }]
      : []),
  ];

  return (
    <div className="aws-console-wrap">
      <div id="aws-top-nav" style={{ position: "sticky", top: 0, zIndex: 1002 }}>
        <TopNavigation
          identity={{
            href: "#/home",
            title: `${appName} Console`,
            logo: { src: BRAND_LOGO_DATA_URI, alt: `${appName} logo` },
            onFollow: (e) => {
              e.preventDefault();
              setMegaOpen(false);
              navigateWithRecent("home");
            },
          }}
          search={
            <Autosuggest
              value={searchValue}
              onChange={({ detail }) => setSearchValue(detail.value)}
              onSelect={({ detail }) => {
                const val = detail.value;
                setSearchValue("");
                if (val.startsWith("route:")) {
                  navigateWithRecent(val.replace("route:", "") as ConsoleRoute);
                } else if (val.startsWith("aws:")) {
                  const target = hrefToRoute(val.replace("aws:", ""));
                  if (target) navigateWithRecent(target);
                } else if (val.startsWith("ec2:")) {
                  const id = val.replace("ec2:", "");
                  const match = instances.find((i) => i.id === id);
                  if (match) onSearchSelectResource({ kind: "instance", instance: match });
                } else if (val.startsWith("s3:")) {
                  const key = val.replace("s3:", "");
                  const match = storageObjects.find((o) => o.key === key);
                  if (match) onSearchSelectResource({ kind: "object", obj: match });
                } else {
                  navigateWithRecent("services");
                }
              }}
              options={searchOptions}
              enteredTextLabel={(value) => `Filter All Services for "${value}"`}
              placeholder="Search all 220 AWS services, EC2, S3..."
              ariaLabel="Global Console Search"
              empty="No matching services or resources"
            />
          }
          utilities={[
            {
              type: "button",
              iconName: "script",
              ariaLabel: "Open AWS CloudShell",
              title: "Toggle AWS CloudShell CLI Drawer",
              onClick: () => setCloudShellOpen((o) => !o),
            },
            {
              type: "menu-dropdown",
              text: "Services",
              iconName: "grid-view",
              onItemClick: ({ detail }) => {
                const target = hrefToRoute(detail.id);
                if (target) navigateWithRecent(target);
              },
              items: serviceDropdownItems,
            },
            {
              type: "button",
              iconName: "status-info",
              ariaLabel: "API & CLI Help",
              title: "Toggle AWS API / CLI Help drawer",
              onClick: () => onToolsChange(!toolsOpen),
            },
            {
              type: "button",
              text: darkMode ? "Light" : "Dark",
              iconName: darkMode ? "status-positive" : "view-full",
              onClick: onToggleTheme,
            },
            {
              type: "menu-dropdown",
              text: activeRegionObj ? activeRegionObj.code : selectedRegion || "Region",
              ariaLabel: "Region",
              onItemClick: ({ detail }) => onSelectRegion(detail.id),
              items:
                regions.length > 0
                  ? regions.map((r) => ({
                      id: r.code,
                      text: `${r.name} (${r.code})`,
                      description: `AZ: ${r.availability_zone}`,
                    }))
                  : [{ id: "default", text: "Loading regions...", disabled: true }],
            },
            {
              type: "menu-dropdown",
              text: user.email,
              description: `Account ID: ${formattedAccountId} · ${user.role}`,
              iconName: "user-profile",
              onItemClick: ({ detail }) => {
                if (detail.id === "signout") {
                  onSignOut();
                } else if (detail.id === "iam") {
                  navigateWithRecent("iam", "iam");
                } else if (detail.id === "billing") {
                  navigateWithRecent("billing", "billing");
                } else if (detail.id === "density") {
                  onToggleDensity();
                }
              },
              items: [
                { id: "acct", text: `Account ID: ${formattedAccountId}`, disabled: true },
                { id: "iam", text: "Security Credentials & IAM" },
                { id: "billing", text: "Billing & Cost Management" },
                {
                  id: "density",
                  text: compactDensity ? "Density: Switch to Comfortable" : "Density: Switch to Compact",
                },
                { id: "signout", text: "Sign out" },
              ],
            },
          ]}
        />

        {/* Persistent AWS Console Favorites Strip + Services Mega-Menu Trigger */}
        <div className="aws-favorites-bar">
          <div className="aws-favorites-scroll">
            <button
              type="button"
              className={`aws-fav-trigger ${megaOpen ? "open" : ""}`}
              onClick={() => setMegaOpen((o) => !o)}
              aria-expanded={megaOpen}
            >
              <span>⊞</span>
              <span>All 220 Services</span>
            </button>
            {favoriteSlugs.map((slug) => {
              const svc = awsServices.find((s) => s.slug === slug);
              if (!svc) return null;
              const target = hrefToRoute(svc.console_route) ?? (`service:${svc.slug}` as ConsoleRoute);
              const isActive = route === target;
              const iconKeyMap: Record<string, AwsServiceKey> = {
                ec2: "ec2",
                s3: "s3",
                iam: "iam",
                cloudwatch: "cloudwatch",
                vpc: "vpc",
                rds: "rds",
                lambda: "lambda",
                cloudtrail: "cloudtrail",
              };
              return (
                <button
                  key={svc.slug}
                  type="button"
                  className={`aws-fav-chip ${isActive ? "active" : ""}`}
                  onClick={() => {
                    setMegaOpen(false);
                    navigateWithRecent(target, svc.slug);
                  }}
                >
                  {iconKeyMap[svc.slug] ? (
                    <AwsServiceIcon service={iconKeyMap[svc.slug]} size={16} />
                  ) : (
                    <AwsCategoryIcon category={svc.category} size={16} />
                  )}
                  <span>{svc.short_name}</span>
                </button>
              );
            })}
          </div>
          <div className="aws-uxc-acct">
            <span className="aws-uxc-dot" />
            <span>Acct {formattedAccountId}</span>
            <span>·</span>
            <span>{activeRegionObj ? activeRegionObj.code : selectedRegion || "us-east-1"}</span>
          </div>
        </div>
      </div>

      <ServicesMegaMenu
        open={megaOpen}
        awsServices={awsServices}
        favoriteSlugs={favoriteSlugs}
        recentSlugs={recentSlugs}
        onToggleFavorite={toggleFavorite}
        onSelectRoute={(r, slug) => navigateWithRecent(r, slug)}
        onClose={() => setMegaOpen(false)}
      />

      <AppLayout
        headerSelector="#aws-top-nav"
        navigation={
          <SideNavigation
            activeHref={routeToHref(route)}
            header={{ text: "Services", href: "#/home" }}
            items={navItems}
            onFollow={(e) => {
              if (e.detail.external) return;
              const next = hrefToRoute(e.detail.href);
              if (next) {
                e.preventDefault();
                navigateWithRecent(next);
              }
            }}
          />
        }
        breadcrumbs={
          <BreadcrumbGroup
            items={breadcrumbs}
            onFollow={(e) => {
              e.preventDefault();
              const next = hrefToRoute(e.detail.href);
              if (next) navigateWithRecent(next);
            }}
          />
        }
        notifications={
          notifications.length > 0 ? <Flashbar items={notifications} stackItems /> : undefined
        }
        splitPanel={splitPanel}
        splitPanelOpen={splitPanelOpen}
        onSplitPanelToggle={
          onSplitPanelToggle ? ({ detail }) => onSplitPanelToggle(detail.open) : undefined
        }
        tools={tools}
        toolsOpen={toolsOpen}
        onToolsChange={({ detail }) => onToolsChange(detail.open)}
        content={children}
      />

      <CloudShellDrawer
        open={cloudShellOpen}
        user={user}
        selectedRegion={selectedRegion}
        onClose={() => setCloudShellOpen(false)}
      />

      <footer className="aws-bottom-bar">
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <button
            type="button"
            className={`aws-bottom-btn ${cloudShellOpen ? "active" : ""}`}
            onClick={() => setCloudShellOpen((o) => !o)}
          >
            <span>&gt;_</span>
            <span>CloudShell</span>
          </button>
          <button type="button" className="aws-bottom-btn" onClick={onToggleDensity}>
            <span>Density: {compactDensity ? "Compact" : "Comfortable"}</span>
          </button>
          <button
            type="button"
            className="aws-bottom-btn"
            onClick={() => navigateWithRecent("cloudtrail", "cloudtrail")}
          >
            <span>CloudTrail</span>
          </button>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "1rem", color: "#8d99ae" }}>
          <span>{appName} Visual Refresh</span>
          <span>·</span>
          <span>Account {formattedAccountId}</span>
        </div>
      </footer>
    </div>
  );
}
