import { useCallback, useEffect, useState } from "react";
import Alert from "@cloudscape-design/components/alert";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import ColumnLayout from "@cloudscape-design/components/column-layout";
import Container from "@cloudscape-design/components/container";
import FormField from "@cloudscape-design/components/form-field";
import Header from "@cloudscape-design/components/header";
import Input from "@cloudscape-design/components/input";
import KeyValuePairs from "@cloudscape-design/components/key-value-pairs";
import Modal from "@cloudscape-design/components/modal";
import Select from "@cloudscape-design/components/select";
import SpaceBetween from "@cloudscape-design/components/space-between";
import StatusIndicator from "@cloudscape-design/components/status-indicator";
import Table from "@cloudscape-design/components/table";
import Tabs from "@cloudscape-design/components/tabs";

import {
  CloudWatchAlarmItem,
  HealthResponse,
  PlatformCatalog,
  ProvisionJob,
  ReadyResponse,
  TelemetrySummary,
  api,
  formatDateTime,
} from "../api/client";

interface CloudWatchPageProps {
  catalog: PlatformCatalog | null;
  health: HealthResponse | null;
  readiness: ReadyResponse | null;
  telemetry: TelemetrySummary | null;
  jobs: ProvisionJob[];
  loading: boolean;
  onRefresh: () => Promise<void>;
  onNotify?: (type: "success" | "error" | "info", content: string) => void;
}

export function CloudWatchPage({
  catalog,
  health,
  readiness,
  telemetry,
  jobs,
  loading,
  onRefresh,
  onNotify,
}: CloudWatchPageProps) {
  const grafanaUrl = telemetry?.grafana_url || catalog?.defaults.grafana_url;
  const prometheusUrl = telemetry?.prometheus_url || catalog?.defaults.prometheus_url;

  const [alarms, setAlarms] = useState<CloudWatchAlarmItem[]>([]);
  const [loadingAlarms, setLoadingAlarms] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [alarmName, setAlarmName] = useState("");
  const [metricName, setMetricName] = useState<CloudWatchAlarmItem["metric_name"]>("active_instances");
  const [comparison, setComparison] = useState<"gt" | "gte" | "lt">("gte");
  const [threshold, setThreshold] = useState("1");
  const [creating, setCreating] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const loadAlarms = useCallback(async () => {
    setLoadingAlarms(true);
    try {
      const data = await api.listCloudWatchAlarms();
      setAlarms(data);
    } catch {
      // ignore
    } finally {
      setLoadingAlarms(false);
    }
  }, []);

  useEffect(() => {
    void loadAlarms();
  }, [loadAlarms]);

  const handleEvaluateAlarms = async () => {
    setEvaluating(true);
    try {
      const updated = await api.evaluateCloudWatchAlarms();
      setAlarms(updated);
      onNotify?.("info", `Evaluated ${updated.length} CloudWatch alarm(s) against live metrics.`);
    } catch (err) {
      onNotify?.("error", err instanceof Error ? err.message : "Failed to evaluate alarms.");
    } finally {
      setEvaluating(false);
    }
  };

  const handleCreateAlarm = async () => {
    setFormError(null);
    setCreating(true);
    try {
      await api.createCloudWatchAlarm({
        name: alarmName.trim(),
        metric_name: metricName,
        comparison,
        threshold: Number(threshold) || 0,
      });
      setCreateOpen(false);
      setAlarmName("");
      onNotify?.("success", `Created CloudWatch alarm "${alarmName.trim()}".`);
      await loadAlarms();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to create alarm.");
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteAlarm = async (id: string) => {
    try {
      await api.deleteCloudWatchAlarm(id);
      await loadAlarms();
    } catch (err) {
      onNotify?.("error", err instanceof Error ? err.message : "Failed to delete alarm.");
    }
  };

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Live control-plane probes, cluster telemetry summary, async Celery job activity, and Grafana/Prometheus endpoints."
        actions={
          <SpaceBetween direction="horizontal" size="xs">
            <Button iconName="refresh" loading={loading} onClick={onRefresh}>
              Refresh
            </Button>
            {grafanaUrl && (
              <Button href={grafanaUrl} target="_blank" iconName="external">
                Open Grafana
              </Button>
            )}
            {prometheusUrl && (
              <Button href={prometheusUrl} target="_blank" iconName="external">
                Open Prometheus
              </Button>
            )}
          </SpaceBetween>
        }
      >
        CloudWatch &amp; Provisioning Jobs
      </Header>

      <Tabs
        tabs={[
          {
            id: "telemetry",
            label: "Metrics & Provisioning Jobs",
            content: (
              <SpaceBetween size="l">
                <Container header={<Header variant="h2">Live Platform Telemetry</Header>}>
        <ColumnLayout columns={4} variant="text-grid">
          <div>
            <Box variant="awsui-key-label">Running Compute Instances</Box>
            <Box fontSize="display-l" fontWeight="bold">
              {telemetry?.active_instances_total ?? 0}
            </Box>
          </div>
          <div>
            <Box variant="awsui-key-label">Celery Queue Depth</Box>
            <Box fontSize="display-l" fontWeight="bold">
              {telemetry?.celery_queue_length ?? 0}
            </Box>
          </div>
          <div>
            <Box variant="awsui-key-label">Registered Tenants</Box>
            <Box fontSize="display-l" fontWeight="bold">
              {telemetry?.total_users ?? 0}
            </Box>
          </div>
          <div>
            <Box variant="awsui-key-label">Serving API Replica</Box>
            <Box fontSize="heading-m" fontWeight="bold">
              <code>{telemetry?.replica || readiness?.replica || health?.replica || "-"}</code>
            </Box>
          </div>
        </ColumnLayout>
      </Container>

      <Container header={<Header variant="h2">Control Plane Probes</Header>}>
        <KeyValuePairs
          columns={3}
          items={[
            {
              label: "/healthz Liveness",
              value:
                health?.status === "ok" ? (
                  <StatusIndicator type="success">OK ({health.replica})</StatusIndicator>
                ) : (
                  <StatusIndicator type="error">Unavailable</StatusIndicator>
                ),
            },
            {
              label: "/readyz Readiness",
              value:
                readiness?.status === "ready" ? (
                  <StatusIndicator type="success">Ready</StatusIndicator>
                ) : (
                  <StatusIndicator type="warning">Not Ready</StatusIndicator>
                ),
            },
            {
              label: "Jobs Summary",
              value:
                telemetry && Object.keys(telemetry.jobs_by_status).length > 0
                  ? Object.entries(telemetry.jobs_by_status)
                      .map(([k, v]) => `${k}: ${v}`)
                      .join(", ")
                  : "0 jobs",
            },
            {
              label: "Primary DB (PgBouncer)",
              value: readiness?.primary_db ? (
                <StatusIndicator type="success">Connected</StatusIndicator>
              ) : (
                <StatusIndicator type="error">Disconnected</StatusIndicator>
              ),
            },
            {
              label: "Read Replica (PgBouncer-RO)",
              value: readiness?.read_db ? (
                <StatusIndicator type="success">Connected</StatusIndicator>
              ) : (
                <StatusIndicator type="error">Disconnected</StatusIndicator>
              ),
            },
            {
              label: "Redis Cache & Broker",
              value: readiness?.redis ? (
                <StatusIndicator type="success">Connected</StatusIndicator>
              ) : (
                <StatusIndicator type="error">Disconnected</StatusIndicator>
              ),
            },
          ]}
        />
      </Container>

      <Table
        header={
          <Header variant="h2" counter={`(${jobs.length})`}>
            Celery Provisioning Job Log (Last 50)
          </Header>
        }
        loading={loading}
        items={jobs}
        empty="No provisioning jobs found."
        columnDefinitions={[
          {
            id: "id",
            header: "Job ID",
            cell: (item) => <code>{item.id.slice(0, 8)}</code>,
          },
          {
            id: "action",
            header: "Action",
            cell: (item) => item.action.toUpperCase(),
          },
          {
            id: "status",
            header: "Status",
            cell: (item) => (
              <StatusIndicator
                type={
                  item.status === "succeeded"
                    ? "success"
                    : item.status === "failed"
                      ? "error"
                      : "in-progress"
                }
              >
                {item.status}
              </StatusIndicator>
            ),
          },
          {
            id: "instance_id",
            header: "Instance ID",
            cell: (item) => (item.instance_id ? <code>{item.instance_id.slice(0, 8)}</code> : "-"),
          },
          {
            id: "error",
            header: "Error Message",
            cell: (item) => item.error_message || "-",
          },
          {
            id: "created_at",
            header: "Created",
            cell: (item) => formatDateTime(item.created_at),
          },
          {
            id: "completed_at",
            header: "Completed",
            cell: (item) => formatDateTime(item.completed_at),
          },
        ]}
      />
              </SpaceBetween>
            ),
          },
          {
            id: "alarms",
            label: `Threshold Alarms (${alarms.length})`,
            content: (
              <SpaceBetween size="l">
                <Table
                  loading={loadingAlarms}
                  items={alarms}
                  trackBy="id"
                  header={
                    <Header
                      counter={`(${alarms.length})`}
                      description="Evaluate live database metrics against user-defined alarm thresholds."
                      actions={
                        <SpaceBetween direction="horizontal" size="xs">
                          <Button loading={evaluating} onClick={() => void handleEvaluateAlarms()}>
                            Evaluate Alarms
                          </Button>
                          <Button variant="primary" onClick={() => setCreateOpen(true)}>
                            Create alarm
                          </Button>
                        </SpaceBetween>
                      }
                    >
                      CloudWatch Alarms
                    </Header>
                  }
                  empty={<Box textAlign="center">No CloudWatch alarms configured yet.</Box>}
                  columnDefinitions={[
                    { id: "name", header: "Alarm Name", cell: (a) => a.name, isRowHeader: true },
                    { id: "metric", header: "Metric", cell: (a) => <code>{a.metric_name}</code> },
                    {
                      id: "condition",
                      header: "Condition",
                      cell: (a) => `${a.comparison} ${a.threshold}`,
                    },
                    {
                      id: "state",
                      header: "State",
                      cell: (a) => (
                        <StatusIndicator
                          type={
                            a.state === "ALARM"
                              ? "error"
                              : a.state === "OK"
                                ? "success"
                                : "pending"
                          }
                        >
                          {a.state}
                        </StatusIndicator>
                      ),
                    },
                    {
                      id: "lastVal",
                      header: "Last Value",
                      cell: (a) => (a.last_value !== null ? String(a.last_value) : "-"),
                    },
                    {
                      id: "eval",
                      header: "Last Evaluated",
                      cell: (a) => formatDateTime(a.last_evaluated_at),
                    },
                    {
                      id: "actions",
                      header: "Actions",
                      cell: (a) => (
                        <Button
                          variant="inline-link"
                          onClick={() => void handleDeleteAlarm(a.id)}
                        >
                          Delete
                        </Button>
                      ),
                    },
                  ]}
                />

                <Modal
                  visible={createOpen}
                  onDismiss={() => setCreateOpen(false)}
                  header="Create CloudWatch Threshold Alarm"
                  footer={
                    <Box float="right">
                      <SpaceBetween direction="horizontal" size="xs">
                        <Button variant="link" onClick={() => setCreateOpen(false)}>
                          Cancel
                        </Button>
                        <Button
                          variant="primary"
                          loading={creating}
                          disabled={!alarmName.trim()}
                          onClick={() => void handleCreateAlarm()}
                        >
                          Create alarm
                        </Button>
                      </SpaceBetween>
                    </Box>
                  }
                >
                  <SpaceBetween size="m">
                    {formError && <Alert type="error">{formError}</Alert>}
                    <FormField label="Alarm Name">
                      <Input
                        value={alarmName}
                        onChange={({ detail }) => setAlarmName(detail.value)}
                        placeholder="high-active-instances"
                      />
                    </FormField>
                    <FormField label="Metric">
                      <Select
                        selectedOption={{ label: metricName, value: metricName }}
                        onChange={({ detail }) =>
                          setMetricName(
                            (detail.selectedOption.value as typeof metricName) ?? "active_instances"
                          )
                        }
                        options={[
                          { label: "active_instances", value: "active_instances" },
                          { label: "failed_jobs", value: "failed_jobs" },
                          { label: "rds_databases", value: "rds_databases" },
                          { label: "lambda_invocations", value: "lambda_invocations" },
                          { label: "dynamo_tables", value: "dynamo_tables" },
                          { label: "sqs_messages", value: "sqs_messages" },
                          { label: "ecs_services", value: "ecs_services" },
                          { label: "bedrock_invocations", value: "bedrock_invocations" },
                        ]}
                      />
                    </FormField>
                    <ColumnLayout columns={2}>
                      <FormField label="Comparison">
                        <Select
                          selectedOption={{ label: comparison, value: comparison }}
                          onChange={({ detail }) =>
                            setComparison((detail.selectedOption.value as typeof comparison) ?? "gte")
                          }
                          options={[
                            { label: "gt (>)", value: "gt" },
                            { label: "gte (>=)", value: "gte" },
                            { label: "lt (<)", value: "lt" },
                          ]}
                        />
                      </FormField>
                      <FormField label="Threshold">
                        <Input
                          type="number"
                          value={threshold}
                          onChange={({ detail }) => setThreshold(detail.value)}
                        />
                      </FormField>
                    </ColumnLayout>
                  </SpaceBetween>
                </Modal>
              </SpaceBetween>
            ),
          },
        ]}
      />
    </SpaceBetween>
  );
}
