import { useCallback, useEffect, useState } from "react";
import { FlashbarProps } from "@cloudscape-design/components/flashbar";
import { Density, Mode, applyDensity, applyMode } from "@cloudscape-design/global-styles";

import {
  AwsServiceItem,
  BillingReport,
  ComputeInstance,
  HealthResponse,
  PlatformCatalog,
  ProvisionJob,
  QuotaUsage,
  ReadyResponse,
  StorageListResponse,
  StorageObjectInfo,
  TelemetrySummary,
  User,
  api,
  clearTokens,
  getAccessToken,
} from "./api/client";
import { ConsoleLayout, ConsoleRoute, hrefToRoute, routeToHref } from "./components/ConsoleLayout";
import { HelpToolsPanel } from "./components/HelpToolsPanel";
import { AllServicesPage } from "./pages/AllServicesPage";
import { AuthPage } from "./pages/AuthPage";
import { BillingPage } from "./pages/BillingPage";
import { CloudOpsGenAiPage } from "./pages/CloudOpsGenAiPage";
import { CloudTrailPage } from "./pages/CloudTrailPage";
import { CloudWatchPage } from "./pages/CloudWatchPage";
import { ConsoleHomePage } from "./pages/ConsoleHomePage";
import { EC2Page, EC2SplitPanel, LaunchInstanceWizard } from "./pages/EC2Page";
import { IAMPage } from "./pages/IAMPage";
import { LandingPage } from "./pages/LandingPage";
import { LambdaPage } from "./pages/LambdaPage";
import { MessagingWorkflowsPage } from "./pages/MessagingWorkflowsPage";
import { RDSPage } from "./pages/RDSPage";
import { S3Page, S3SplitPanel } from "./pages/S3Page";
import { SecurityEdgePage } from "./pages/SecurityEdgePage";
import { ServiceWorkbenchPage } from "./pages/ServiceWorkbenchPage";
import { VPCPage } from "./pages/VPCPage";

type PublicView = "landing" | "login" | "signup";

const THEME_KEY = "minicloud_theme_mode";
const DENSITY_KEY = "minicloud_density_mode";
const REGION_KEY = "minicloud_region_code";

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [publicView, setPublicView] = useState<PublicView>("landing");
  const [route, setRoute] = useState<ConsoleRoute>(() => {
    return hrefToRoute(window.location.hash) || "home";
  });

  const [darkMode, setDarkMode] = useState<boolean>(() => {
    return localStorage.getItem(THEME_KEY) === "dark";
  });
  const [compactDensity, setCompactDensity] = useState<boolean>(() => {
    return localStorage.getItem(DENSITY_KEY) === "compact";
  });

  const [catalog, setCatalog] = useState<PlatformCatalog | null>(null);
  const [awsServices, setAwsServices] = useState<AwsServiceItem[]>([]);
  const [selectedRegion, setSelectedRegion] = useState<string>(() => {
    return localStorage.getItem(REGION_KEY) || "";
  });

  const [instances, setInstances] = useState<ComputeInstance[]>([]);
  const [includeAll, setIncludeAll] = useState(false);
  const [selectedInstance, setSelectedInstance] = useState<ComputeInstance | null>(null);
  const [selectedS3Object, setSelectedS3Object] = useState<StorageObjectInfo | null>(null);
  const [splitPanelOpen, setSplitPanelOpen] = useState(false);
  const [toolsOpen, setToolsOpen] = useState(false);

  const [quota, setQuota] = useState<QuotaUsage | null>(null);
  const [storageData, setStorageData] = useState<StorageListResponse | null>(null);
  const [billing, setBilling] = useState<BillingReport | null>(null);
  const [billingMonth, setBillingMonth] = useState("");
  const [jobs, setJobs] = useState<ProvisionJob[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [readiness, setReadiness] = useState<ReadyResponse | null>(null);
  const [telemetry, setTelemetry] = useState<TelemetrySummary | null>(null);
  const [loadingData, setLoadingData] = useState(false);
  const [notifications, setNotifications] = useState<FlashbarProps.MessageDefinition[]>([]);

  useEffect(() => {
    applyMode(user ? (darkMode ? Mode.Dark : Mode.Light) : Mode.Light);
    localStorage.setItem(THEME_KEY, darkMode ? "dark" : "light");
  }, [darkMode, user]);

  useEffect(() => {
    applyDensity(user && compactDensity ? Density.Compact : Density.Comfortable);
    localStorage.setItem(DENSITY_KEY, compactDensity ? "compact" : "comfortable");
  }, [compactDensity, user]);

  useEffect(() => {
    function onHashChange() {
      const next = hrefToRoute(window.location.hash);
      if (next) setRoute(next);
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const loadCatalog = useCallback(async () => {
    try {
      const [cat, svcRes] = await Promise.all([
        api.getCatalog(),
        api.listAwsServices().catch(() => null),
      ]);
      setCatalog(cat);
      if (svcRes?.items) {
        setAwsServices(svcRes.items);
      }
      const defaultReg =
        cat.regions.find((r) => r.is_default)?.code ?? cat.regions[0]?.code ?? "";
      setSelectedRegion((prev) => prev || defaultReg);
    } catch {
      // ignore if unreachable during startup
    }
  }, []);

  useEffect(() => {
    void loadCatalog();
  }, [loadCatalog]);

  const navigateConsole = useCallback((next: ConsoleRoute) => {
    setRoute(next);
    setSplitPanelOpen(false);
    window.location.hash = routeToHref(next);
  }, []);

  const pushNotification = useCallback(
    (type: "success" | "error" | "info", content: string, customId?: string) => {
      const id = customId || `${Date.now()}-${Math.random().toString(16).slice(2, 6)}`;
      setNotifications((prev) => [
        {
          id,
          type,
          content,
          dismissible: true,
          onDismiss: () => setNotifications((cur) => cur.filter((n) => n.id !== id)),
        },
        ...prev.filter((n) => n.id !== id).slice(0, 2),
      ]);
    },
    []
  );

  const loadConsoleData = useCallback(
    async (opts?: { includeAllFlag?: boolean; monthOverride?: string }) => {
      setLoadingData(true);
      const useAll = opts?.includeAllFlag ?? includeAll;
      const month = opts?.monthOverride ?? billingMonth;
      try {
        const [
          instRes,
          quotaRes,
          storageRes,
          billingRes,
          jobsRes,
          healthRes,
          readyRes,
          telemetryRes,
        ] = await Promise.all([
          api.listInstances(useAll),
          api.getQuota(),
          api.listObjects().catch(() => null),
          api.getBillingUsage(month || undefined).catch(() => null),
          api.listJobs().catch(() => []),
          api.healthz().catch(() => null),
          api.readyz().catch(() => null),
          api.getTelemetry().catch(() => null),
        ]);
        setInstances(instRes.items);
        setSelectedInstance((prev) =>
          prev ? instRes.items.find((i) => i.id === prev.id) ?? null : null
        );
        setQuota(quotaRes);
        if (storageRes) setStorageData(storageRes);
        if (billingRes) setBilling(billingRes);
        setJobs(jobsRes);
        setHealth(healthRes);
        setReadiness(readyRes);
        setTelemetry(telemetryRes);
      } finally {
        setLoadingData(false);
      }
    },
    [includeAll, billingMonth]
  );

  const hydrateSession = useCallback(async () => {
    if (!getAccessToken()) {
      setUser(null);
      setBooting(false);
      return;
    }
    try {
      const me = await api.me();
      setUser(me);
      if (!window.location.hash) {
        window.location.hash = "#/home";
      }
      await Promise.all([loadCatalog(), loadConsoleData()]);
    } catch {
      clearTokens();
      setUser(null);
    } finally {
      setBooting(false);
    }
  }, [loadCatalog, loadConsoleData]);

  useEffect(() => {
    void hydrateSession();
  }, [hydrateSession]);

  function pollJob(jobId: string, label: string) {
    const notifId = `job-${jobId}`;
    pushNotification(
      "info",
      `Queued job ${jobId.slice(0, 8)} (${label}). Provisioning...`,
      notifId
    );
    let attempts = 0;
    let settled = false;

    const tick = async () => {
      if (settled) return;
      attempts += 1;
      try {
        const job = await api.getJob(jobId);
        if (settled) return;
        if (job.status === "succeeded") {
          settled = true;
          pushNotification("success", `${label} completed.`, notifId);
          await loadConsoleData();
          return;
        }
        if (job.status === "failed") {
          settled = true;
          pushNotification(
            "error",
            `${label} failed: ${job.error_message || "unknown error"}`,
            notifId
          );
          await loadConsoleData();
          return;
        }
        if (attempts >= 45) {
          settled = true;
          await loadConsoleData();
          return;
        }
        window.setTimeout(() => void tick(), 800);
      } catch {
        settled = true;
      }
    };

    window.setTimeout(() => void tick(), 800);
  }

  function handleSignOut() {
    clearTokens();
    setUser(null);
    setInstances([]);
    setStorageData(null);
    setBilling(null);
    setJobs([]);
    setTelemetry(null);
    setPublicView("landing");
    window.location.hash = "";
  }

  if (booting) {
    return null;
  }

  if (!user) {
    if (publicView === "login" || publicView === "signup") {
      return (
        <AuthPage
          initialMode={publicView}
          catalog={catalog}
          onAuthenticated={hydrateSession}
          onBackHome={() => setPublicView("landing")}
        />
      );
    }
    return (
      <LandingPage
        catalog={catalog}
        awsServices={awsServices}
        onNavigateAuth={(mode) => setPublicView(mode)}
      />
    );
  }

  const activeSplitPanel =
    route === "ec2" ? (
      <EC2SplitPanel instance={selectedInstance} />
    ) : route === "s3" ? (
      <S3SplitPanel bucketName={storageData?.bucket_name} selectedObject={selectedS3Object} />
    ) : undefined;

  return (
    <ConsoleLayout
      user={user}
      catalog={catalog}
      awsServices={awsServices}
      instances={instances}
      storageObjects={storageData?.items ?? []}
      selectedRegion={selectedRegion}
      onSelectRegion={(code) => {
        setSelectedRegion(code);
        localStorage.setItem(REGION_KEY, code);
      }}
      route={route}
      onNavigate={navigateConsole}
      onSearchSelectResource={(target) => {
        if (target.kind === "route") {
          navigateConsole(target.route);
        } else if (target.kind === "instance") {
          setRoute("ec2");
          window.location.hash = "#/ec2";
          setSelectedInstance(target.instance);
          setSplitPanelOpen(true);
        } else if (target.kind === "object") {
          setRoute("s3");
          window.location.hash = "#/s3";
          setSelectedS3Object(target.obj);
          setSplitPanelOpen(true);
        }
      }}
      onSignOut={handleSignOut}
      darkMode={darkMode}
      onToggleTheme={() => setDarkMode((d) => !d)}
      compactDensity={compactDensity}
      onToggleDensity={() => setCompactDensity((c) => !c)}
      notifications={notifications}
      splitPanel={activeSplitPanel}
      splitPanelOpen={route === "ec2" || route === "s3" ? splitPanelOpen : false}
      onSplitPanelToggle={
        route === "ec2" || route === "s3" ? setSplitPanelOpen : undefined
      }
      tools={
        <HelpToolsPanel
          route={route}
          catalog={catalog}
          selectedRegion={selectedRegion}
          selectedInstance={selectedInstance}
          bucketName={storageData?.bucket_name}
        />
      }
      toolsOpen={toolsOpen}
      onToolsChange={setToolsOpen}
    >
      {route === "home" && (
        <ConsoleHomePage
          instances={instances}
          quota={quota}
          storageData={storageData}
          billing={billing}
          jobs={jobs}
          readiness={readiness}
          loading={loadingData}
          onRefresh={() => void loadConsoleData()}
          onNavigate={navigateConsole}
        />
      )}

      {route === "ec2" && (
        <EC2Page
          user={user}
          catalog={catalog}
          instances={instances}
          includeAll={includeAll}
          loading={loadingData}
          onToggleIncludeAll={(next) => {
            setIncludeAll(next);
            void loadConsoleData({ includeAllFlag: next });
          }}
          onRefresh={() => loadConsoleData()}
          onLaunchWizard={() => navigateConsole("ec2-launch")}
          onSelectInstance={(inst) => {
            setSelectedInstance(inst);
            if (inst) setSplitPanelOpen(true);
          }}
          selectedInstance={selectedInstance}
          onQueueJob={pollJob}
          onNotify={pushNotification}
        />
      )}

      {route === "ec2-launch" && (
        <LaunchInstanceWizard
          catalog={catalog}
          selectedRegion={selectedRegion}
          quota={quota}
          onCancel={() => navigateConsole("ec2")}
          onLaunched={async (jobId, name) => {
            navigateConsole("ec2");
            await loadConsoleData();
            pollJob(jobId, `Launch "${name}"`);
          }}
        />
      )}

      {route === "s3" && (
        <S3Page
          storageData={storageData}
          loading={loadingData}
          onRefresh={() => loadConsoleData()}
          onSelectObject={(obj) => {
            setSelectedS3Object(obj);
            if (obj) setSplitPanelOpen(true);
          }}
          onNotify={pushNotification}
        />
      )}

      {route === "iam" && (
        <IAMPage
          user={user}
          quota={quota}
          catalog={catalog}
          onRefresh={() => loadConsoleData()}
          onRefreshCatalog={loadCatalog}
          onNotify={pushNotification}
        />
      )}

      {route === "billing" && (
        <BillingPage
          billing={billing}
          selectedMonth={billingMonth}
          loading={loadingData}
          onMonthChange={async (month) => {
            setBillingMonth(month);
            await loadConsoleData({ monthOverride: month });
          }}
          onNotify={pushNotification}
        />
      )}

      {route === "cloudwatch" && (
        <CloudWatchPage
          catalog={catalog}
          health={health}
          readiness={readiness}
          telemetry={telemetry}
          jobs={jobs}
          loading={loadingData}
          onRefresh={() => loadConsoleData()}
          onNotify={pushNotification}
        />
      )}

      {route === "services" && (
        <AllServicesPage awsServices={awsServices} onNavigate={navigateConsole} />
      )}

      {route === "vpc" && (
        <VPCPage onNavigate={navigateConsole} onNotify={pushNotification} />
      )}

      {route === "rds" && <RDSPage catalog={catalog} onNotify={pushNotification} />}

      {route === "lambda" && <LambdaPage onNotify={pushNotification} />}

      {route === "cloudtrail" && <CloudTrailPage onNotify={pushNotification} />}

      {(route === "dynamodb" ||
        route === "sqs" ||
        route === "sns" ||
        route === "step-functions" ||
        route === "eventbridge") && (
        <MessagingWorkflowsPage kind={route} onNotify={pushNotification} />
      )}

      {(route === "kms" ||
        route === "secrets-manager" ||
        route === "api-gateway" ||
        route === "route53" ||
        route === "cloudfront") && (
        <SecurityEdgePage kind={route} onNotify={pushNotification} />
      )}

      {(route === "containers" ||
        route === "cloudformation" ||
        route === "ssm" ||
        route === "bedrock") && (
        <CloudOpsGenAiPage kind={route} instances={instances} onNotify={pushNotification} />
      )}

      {route.startsWith("service:") && (
        <ServiceWorkbenchPage
          slug={route.slice("service:".length)}
          awsServices={awsServices}
          selectedRegion={selectedRegion}
          onNavigate={navigateConsole}
          onNotify={pushNotification}
        />
      )}
    </ConsoleLayout>
  );
}
