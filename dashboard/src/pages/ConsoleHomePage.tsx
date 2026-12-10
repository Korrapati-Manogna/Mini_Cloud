import { useState } from "react";
import Board, { BoardProps } from "@cloudscape-design/board-components/board";
import BoardItem from "@cloudscape-design/board-components/board-item";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import ColumnLayout from "@cloudscape-design/components/column-layout";
import Container from "@cloudscape-design/components/container";
import CopyToClipboard from "@cloudscape-design/components/copy-to-clipboard";
import Header from "@cloudscape-design/components/header";
import KeyValuePairs from "@cloudscape-design/components/key-value-pairs";
import Link from "@cloudscape-design/components/link";
import Modal from "@cloudscape-design/components/modal";
import ProgressBar from "@cloudscape-design/components/progress-bar";
import SpaceBetween from "@cloudscape-design/components/space-between";
import StatusIndicator from "@cloudscape-design/components/status-indicator";
import Table from "@cloudscape-design/components/table";
import Toggle from "@cloudscape-design/components/toggle";

import {
  BillingReport,
  ComputeInstance,
  ProvisionJob,
  QuotaUsage,
  ReadyResponse,
  StorageListResponse,
  formatBytes,
  formatDateTime,
} from "../api/client";
import { AwsServiceIcon, AwsServiceKey } from "../components/AwsIcons";
import { ConsoleRoute } from "../components/ConsoleLayout";

interface ConsoleHomePageProps {
  instances: ComputeInstance[];
  quota: QuotaUsage | null;
  storageData: StorageListResponse | null;
  billing: BillingReport | null;
  jobs: ProvisionJob[];
  readiness: ReadyResponse | null;
  loading: boolean;
  onRefresh: () => void;
  onNavigate: (route: ConsoleRoute) => void;
}

interface WidgetData {
  id: string;
  title: string;
}

const DEFAULT_BOARD_ITEMS: BoardProps.Item<WidgetData>[] = [
  {
    id: "ec2-summary",
    rowSpan: 3,
    columnSpan: 2,
    data: { id: "ec2-summary", title: "EC2 Compute Summary" },
  },
  {
    id: "s3-summary",
    rowSpan: 3,
    columnSpan: 2,
    data: { id: "s3-summary", title: "S3 Storage & Quotas" },
  },
  {
    id: "billing-summary",
    rowSpan: 3,
    columnSpan: 2,
    data: { id: "billing-summary", title: "Cost and Usage" },
  },
  {
    id: "health-summary",
    rowSpan: 3,
    columnSpan: 2,
    data: { id: "health-summary", title: "Service Health" },
  },
  {
    id: "security-summary",
    rowSpan: 3,
    columnSpan: 2,
    data: { id: "security-summary", title: "Security & Governance" },
  },
  {
    id: "jobs-summary",
    rowSpan: 4,
    columnSpan: 2,
    data: { id: "jobs-summary", title: "Recent Provisioning Jobs" },
  },
];

const ALL_WIDGET_CATALOG: { id: string; title: string; rowSpan: number; columnSpan: number }[] = [
  { id: "ec2-summary", title: "EC2 Compute Summary", rowSpan: 3, columnSpan: 2 },
  { id: "s3-summary", title: "S3 Storage & Quotas", rowSpan: 3, columnSpan: 2 },
  { id: "billing-summary", title: "Cost and Usage", rowSpan: 3, columnSpan: 2 },
  { id: "health-summary", title: "Service Health", rowSpan: 3, columnSpan: 2 },
  { id: "security-summary", title: "Security & Governance", rowSpan: 3, columnSpan: 2 },
  { id: "jobs-summary", title: "Recent Provisioning Jobs", rowSpan: 4, columnSpan: 2 },
];

const WIDGET_LAYOUT_KEY = "minicloud_home_widgets_v2";

const RECENT_SERVICES: { key: AwsServiceKey; label: string; route: ConsoleRoute }[] = [
  { key: "ec2", label: "EC2", route: "ec2" },
  { key: "lambda", label: "Lambda", route: "lambda" },
  { key: "s3", label: "S3", route: "s3" },
  { key: "rds", label: "RDS", route: "rds" },
  { key: "vpc", label: "VPC", route: "vpc" },
  { key: "iam", label: "IAM", route: "iam" },
  { key: "cloudtrail", label: "CloudTrail", route: "cloudtrail" },
  { key: "cloudwatch", label: "CloudWatch", route: "cloudwatch" },
  { key: "billing", label: "Billing", route: "billing" },
  { key: "services", label: "All 220 Services", route: "services" },
];

const BOARD_I18N: BoardProps.I18nStrings<WidgetData> = {
  liveAnnouncementDndStarted: (op) => `Started ${op} widget`,
  liveAnnouncementDndItemReordered: (op) => `Moved ${op.item.data.title}`,
  liveAnnouncementDndItemResized: (op) => `Resized ${op.item.data.title}`,
  liveAnnouncementDndItemInserted: (op) => `Inserted ${op.item.data.title}`,
  liveAnnouncementDndCommitted: (op) => `Committed ${op}`,
  liveAnnouncementDndDiscarded: (op) => `Discarded ${op}`,
  liveAnnouncementItemRemoved: (op) => `Removed ${op.item.data.title}`,
  navigationAriaLabel: "Board navigation",
  navigationItemAriaLabel: (item) => (item ? item.data.title : "Board item"),
};

const ITEM_I18N = {
  dragHandleAriaLabel: "Drag handle",
  resizeHandleAriaLabel: "Resize handle",
};

export function ConsoleHomePage({
  instances,
  quota,
  storageData,
  billing,
  jobs,
  readiness,
  loading,
  onRefresh,
  onNavigate,
}: ConsoleHomePageProps) {
  const [boardItems, setBoardItems] = useState<ReadonlyArray<BoardProps.Item<WidgetData>>>(() => {
    try {
      const saved = localStorage.getItem(WIDGET_LAYOUT_KEY);
      if (saved) return JSON.parse(saved) as BoardProps.Item<WidgetData>[];
    } catch {
      // ignore
    }
    return DEFAULT_BOARD_ITEMS;
  });
  const [widgetModalOpen, setWidgetModalOpen] = useState(false);

  const updateBoard = (items: ReadonlyArray<BoardProps.Item<WidgetData>>) => {
    setBoardItems(items);
    localStorage.setItem(WIDGET_LAYOUT_KEY, JSON.stringify(items));
  };

  const toggleWidget = (meta: (typeof ALL_WIDGET_CATALOG)[number], enabled: boolean) => {
    if (enabled) {
      if (boardItems.some((b) => b.id === meta.id)) return;
      updateBoard([
        ...boardItems,
        {
          id: meta.id,
          rowSpan: meta.rowSpan,
          columnSpan: meta.columnSpan,
          data: { id: meta.id, title: meta.title },
        },
      ]);
    } else {
      updateBoard(boardItems.filter((b) => b.id !== meta.id));
    }
  };

  const runningCount = instances.filter((i) => i.status === "running").length;
  const stoppedCount = instances.filter((i) => i.status === "stopped").length;

  const instancePct =
    quota && quota.max_instances > 0
      ? Math.min(100, Math.round((quota.active_instances / quota.max_instances) * 100))
      : 0;
  const storagePct =
    quota && quota.max_storage_mb > 0
      ? Math.min(
          100,
          Math.round((quota.used_storage_bytes / (quota.max_storage_mb * 1024 * 1024)) * 100)
        )
      : 0;

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="AWS Management Console Home with customizable widgets, solution accelerators, and live cluster status."
        actions={
          <SpaceBetween direction="horizontal" size="xs">
            <Button onClick={() => setWidgetModalOpen(true)}>+ Add widgets</Button>
            <Button onClick={() => updateBoard(DEFAULT_BOARD_ITEMS)}>Reset to default layout</Button>
            <Button iconName="refresh" loading={loading} onClick={onRefresh}>
              Refresh
            </Button>
            <Button variant="primary" onClick={() => onNavigate("ec2-launch")}>
              Launch instance
            </Button>
          </SpaceBetween>
        }
      >
        Console Home
      </Header>

      <Container header={<Header variant="h2">Build a solution</Header>}>
        <ColumnLayout columns={4}>
          <SpaceBetween size="xxs">
            <Box fontWeight="bold">Launch a web app container</Box>
            <Box variant="small" color="text-body-secondary">
              Run isolated Nginx/Alpine workloads with CPU/RAM limits in EC2.
            </Box>
            <Button onClick={() => onNavigate("ec2-launch")}>Launch virtual server</Button>
          </SpaceBetween>
          <SpaceBetween size="xxs">
            <Box fontWeight="bold">Build serverless microservice</Box>
            <Box variant="small" color="text-body-secondary">
              Pair API Gateway routes with Lambda handlers &amp; DynamoDB tables.
            </Box>
            <Button onClick={() => onNavigate("lambda")}>Open Lambda</Button>
          </SpaceBetween>
          <SpaceBetween size="xxs">
            <Box fontWeight="bold">Deploy Infrastructure as Code</Box>
            <Box variant="small" color="text-body-secondary">
              Provision DynamoDB, SQS, SNS, and KMS keys in one CloudFormation stack.
            </Box>
            <Button onClick={() => onNavigate("cloudformation")}>Create stack</Button>
          </SpaceBetween>
          <SpaceBetween size="xxs">
            <Box fontWeight="bold">Explore Generative AI</Box>
            <Box variant="small" color="text-body-secondary">
              Prompt Claude / Nova / Llama models with guardrails &amp; token metrics.
            </Box>
            <Button onClick={() => onNavigate("bedrock")}>Open Bedrock</Button>
          </SpaceBetween>
        </ColumnLayout>
      </Container>

      <Container header={<Header variant="h2">Recently visited</Header>}>
        <div className="aws-recent-services">
          {RECENT_SERVICES.map((svc) => (
            <button
              key={svc.key}
              type="button"
              className="aws-recent-tile"
              onClick={() => onNavigate(svc.route)}
            >
              <AwsServiceIcon service={svc.key} size={28} />
              <span>{svc.label}</span>
            </button>
          ))}
        </div>
      </Container>

      <Board
        items={boardItems}
        onItemsChange={({ detail }) => updateBoard(detail.items)}
        i18nStrings={BOARD_I18N}
        empty={
          <Box textAlign="center" color="inherit">
            <b>No widgets displayed</b>
            <Box margin={{ top: "s" }}>
              <Button onClick={() => updateBoard(DEFAULT_BOARD_ITEMS)}>
                Restore default widgets
              </Button>
            </Box>
          </Box>
        }
        renderItem={(item) => {
          switch (item.data.id) {
            case "ec2-summary":
              return (
                <BoardItem
                  i18nStrings={ITEM_I18N}
                  header={
                    <Header
                      variant="h2"
                      actions={
                        <Link
                          onFollow={(e) => {
                            e.preventDefault();
                            onNavigate("ec2");
                          }}
                        >
                          Open EC2
                        </Link>
                      }
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
                        <AwsServiceIcon service="ec2" size={24} />
                        EC2 Compute Summary
                      </span>
                    </Header>
                  }
                >
                  <SpaceBetween size="m">
                    <ColumnLayout columns={3} variant="text-grid">
                      <div>
                        <Box variant="awsui-key-label">Running</Box>
                        <Box fontSize="display-l" fontWeight="bold">
                          {runningCount}
                        </Box>
                      </div>
                      <div>
                        <Box variant="awsui-key-label">Stopped</Box>
                        <Box fontSize="display-l" fontWeight="bold">
                          {stoppedCount}
                        </Box>
                      </div>
                      <div>
                        <Box variant="awsui-key-label">Active</Box>
                        <Box fontSize="display-l" fontWeight="bold">
                          {instances.length}
                        </Box>
                      </div>
                    </ColumnLayout>
                    <ProgressBar
                      value={instancePct}
                      label="Instance quota"
                      additionalInfo={
                        quota
                          ? `${quota.active_instances} / ${quota.max_instances} active instances`
                          : "-"
                      }
                    />
                  </SpaceBetween>
                </BoardItem>
              );

            case "s3-summary":
              return (
                <BoardItem
                  i18nStrings={ITEM_I18N}
                  header={
                    <Header
                      variant="h2"
                      actions={
                        <Link
                          onFollow={(e) => {
                            e.preventDefault();
                            onNavigate("s3");
                          }}
                        >
                          Open S3
                        </Link>
                      }
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
                        <AwsServiceIcon service="s3" size={24} />
                        S3 Object Storage
                      </span>
                    </Header>
                  }
                >
                  <SpaceBetween size="m">
                    {storageData?.bucket_name && (
                      <CopyToClipboard
                        variant="inline"
                        copyButtonText="Copy bucket"
                        copySuccessText="Copied"
                        copyErrorText="Copy failed"
                        textToCopy={storageData.bucket_name}
                      />
                    )}
                    <ProgressBar
                      value={storagePct}
                      label="Bucket storage usage"
                      additionalInfo={
                        quota
                          ? `${formatBytes(quota.used_storage_bytes)} of ${quota.max_storage_mb} MB`
                          : "-"
                      }
                    />
                    <SpaceBetween direction="horizontal" size="s">
                      <Button onClick={() => onNavigate("s3")}>Upload objects</Button>
                      <Button onClick={() => onNavigate("iam")}>IAM quotas</Button>
                    </SpaceBetween>
                  </SpaceBetween>
                </BoardItem>
              );

            case "billing-summary":
              return (
                <BoardItem
                  i18nStrings={ITEM_I18N}
                  header={
                    <Header
                      variant="h2"
                      actions={
                        <Link
                          onFollow={(e) => {
                            e.preventDefault();
                            onNavigate("billing");
                          }}
                        >
                          Cost Breakdown
                        </Link>
                      }
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
                        <AwsServiceIcon service="billing" size={24} />
                        Cost &amp; Usage ({billing?.month ?? "Current"})
                      </span>
                    </Header>
                  }
                >
                  <ColumnLayout columns={2} variant="text-grid">
                    <div>
                      <Box variant="awsui-key-label">
                        Month-to-date ({billing?.currency ?? "USD"})
                      </Box>
                      <Box fontSize="display-l" fontWeight="bold">
                        ${billing ? billing.total_cost_usd.toFixed(4) : "0.0000"}
                      </Box>
                    </div>
                    <div>
                      <Box variant="awsui-key-label">Metered Compute Time</Box>
                      <Box fontSize="display-l" fontWeight="bold">
                        {billing ? `${billing.total_seconds.toFixed(1)}s` : "0.0s"}
                      </Box>
                    </div>
                  </ColumnLayout>
                </BoardItem>
              );

            case "health-summary":
              return (
                <BoardItem
                  i18nStrings={ITEM_I18N}
                  header={
                    <Header
                      variant="h2"
                      actions={
                        <Link
                          onFollow={(e) => {
                            e.preventDefault();
                            onNavigate("cloudwatch");
                          }}
                        >
                          Telemetry
                        </Link>
                      }
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
                        <AwsServiceIcon service="cloudwatch" size={24} />
                        Service Health
                      </span>
                    </Header>
                  }
                >
                  <KeyValuePairs
                    columns={2}
                    items={[
                      { label: "API Replica", value: readiness?.replica || "unknown" },
                      {
                        label: "Control Plane",
                        value:
                          readiness?.status === "ready" ? (
                            <StatusIndicator type="success">Ready</StatusIndicator>
                          ) : (
                            <StatusIndicator type="warning">Degraded</StatusIndicator>
                          ),
                      },
                      {
                        label: "Primary DB",
                        value: readiness?.primary_db ? (
                          <StatusIndicator type="success">Connected</StatusIndicator>
                        ) : (
                          <StatusIndicator type="error">Unavailable</StatusIndicator>
                        ),
                      },
                      {
                        label: "Replica & Redis",
                        value:
                          readiness?.read_db && readiness?.redis ? (
                            <StatusIndicator type="success">Healthy</StatusIndicator>
                          ) : (
                            <StatusIndicator type="warning">Check /readyz</StatusIndicator>
                          ),
                      },
                    ]}
                  />
                </BoardItem>
              );

            case "security-summary":
              return (
                <BoardItem
                  i18nStrings={ITEM_I18N}
                  header={
                    <Header
                      variant="h2"
                      actions={
                        <Link
                          onFollow={(e) => {
                            e.preventDefault();
                            onNavigate("iam");
                          }}
                        >
                          Manage IAM
                        </Link>
                      }
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
                        <AwsServiceIcon service="iam" size={24} />
                        Security &amp; Governance
                      </span>
                    </Header>
                  }
                >
                  <SpaceBetween size="s">
                    <KeyValuePairs
                      columns={2}
                      items={[
                        {
                          label: "CloudTrail Auditing",
                          value: <StatusIndicator type="success">Recording All Regions</StatusIndicator>,
                        },
                        {
                          label: "Container Sandbox",
                          value: <StatusIndicator type="success">cap_drop=ALL · NoRoot</StatusIndicator>,
                        },
                      ]}
                    />
                    <SpaceBetween direction="horizontal" size="xs">
                      <Button onClick={() => onNavigate("kms")}>KMS Keys</Button>
                      <Button onClick={() => onNavigate("secrets-manager")}>Secrets</Button>
                      <Button onClick={() => onNavigate("cloudtrail")}>CloudTrail</Button>
                    </SpaceBetween>
                  </SpaceBetween>
                </BoardItem>
              );

            default:
              return (
                <BoardItem
                  i18nStrings={ITEM_I18N}
                  disableContentPaddings
                  header={
                    <Header
                      variant="h2"
                      counter={`(${Math.min(jobs.length, 5)})`}
                      actions={
                        <Button onClick={() => onNavigate("cloudwatch")}>View all jobs</Button>
                      }
                    >
                      Recent Provisioning Jobs
                    </Header>
                  }
                >
                  <Table
                    variant="embedded"
                    items={jobs.slice(0, 5)}
                    empty="No provisioning jobs recorded yet. Launch an EC2 instance to get started."
                    columnDefinitions={[
                      {
                        id: "action",
                        header: "Action",
                        cell: (j) => j.action.toUpperCase(),
                      },
                      {
                        id: "status",
                        header: "Status",
                        cell: (j) => (
                          <StatusIndicator
                            type={
                              j.status === "succeeded"
                                ? "success"
                                : j.status === "failed"
                                  ? "error"
                                  : "in-progress"
                            }
                          >
                            {j.status}
                          </StatusIndicator>
                        ),
                      },
                      {
                        id: "instance_id",
                        header: "Instance ID",
                        cell: (j) => (j.instance_id ? <code>{j.instance_id.slice(0, 8)}</code> : "-"),
                      },
                      {
                        id: "created_at",
                        header: "Created",
                        cell: (j) => formatDateTime(j.created_at),
                      },
                    ]}
                  />
                </BoardItem>
              );
          }
        }}
      />

      <Modal
        visible={widgetModalOpen}
        onDismiss={() => setWidgetModalOpen(false)}
        header="Customize Console Home Widgets"
        footer={
          <Box float="right">
            <Button variant="primary" onClick={() => setWidgetModalOpen(false)}>
              Done
            </Button>
          </Box>
        }
      >
        <SpaceBetween size="s">
          {ALL_WIDGET_CATALOG.map((w) => {
            const active = boardItems.some((b) => b.id === w.id);
            return (
              <Toggle
                key={w.id}
                checked={active}
                onChange={({ detail }) => toggleWidget(w, detail.checked)}
              >
                {w.title}
              </Toggle>
            );
          })}
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}
