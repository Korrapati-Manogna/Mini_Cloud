import { useEffect, useMemo, useState } from "react";
import Alert from "@cloudscape-design/components/alert";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import Container from "@cloudscape-design/components/container";
import CopyToClipboard from "@cloudscape-design/components/copy-to-clipboard";
import FormField from "@cloudscape-design/components/form-field";
import Header from "@cloudscape-design/components/header";
import Input from "@cloudscape-design/components/input";
import KeyValuePairs from "@cloudscape-design/components/key-value-pairs";
import Link from "@cloudscape-design/components/link";
import Modal from "@cloudscape-design/components/modal";
import Select from "@cloudscape-design/components/select";
import SpaceBetween from "@cloudscape-design/components/space-between";
import SplitPanel from "@cloudscape-design/components/split-panel";
import StatusIndicator from "@cloudscape-design/components/status-indicator";
import Table from "@cloudscape-design/components/table";
import Tabs from "@cloudscape-design/components/tabs";
import TextFilter from "@cloudscape-design/components/text-filter";
import Tiles from "@cloudscape-design/components/tiles";
import Toggle from "@cloudscape-design/components/toggle";
import Wizard from "@cloudscape-design/components/wizard";

import {
  ApiError,
  ComputeInstance,
  Ec2SnapshotItem,
  PlatformCatalog,
  QuotaUsage,
  User,
  api,
  formatDateTime,
} from "../api/client";

interface EC2PageProps {
  user: User;
  catalog: PlatformCatalog | null;
  instances: ComputeInstance[];
  includeAll: boolean;
  loading: boolean;
  onToggleIncludeAll: (next: boolean) => void;
  onRefresh: () => Promise<void>;
  onLaunchWizard: () => void;
  onSelectInstance: (instance: ComputeInstance | null) => void;
  selectedInstance: ComputeInstance | null;
  onQueueJob: (jobId: string, label: string) => void;
  onNotify: (type: "success" | "error", content: string) => void;
}

const TRANSITIONAL_STATES = new Set(["pending", "stopping", "starting", "terminating"]);

export function statusIndicatorType(status: string) {
  switch (status) {
    case "running":
      return "success" as const;
    case "stopped":
      return "stopped" as const;
    case "failed":
      return "error" as const;
    default:
      return "in-progress" as const;
  }
}

export function EC2Page({
  user,
  instances,
  includeAll,
  loading,
  onToggleIncludeAll,
  onRefresh,
  onLaunchWizard,
  onSelectInstance,
  selectedInstance,
  onQueueJob,
  onNotify,
}: EC2PageProps) {
  const [filterText, setFilterText] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const [confirmAction, setConfirmAction] = useState<"stop" | "terminate" | null>(null);
  const [confirmPhrase, setConfirmPhrase] = useState("");

  const [snapshots, setSnapshots] = useState<Ec2SnapshotItem[]>([]);
  const [loadingSnapshots, setLoadingSnapshots] = useState(false);
  const [logsModalOpen, setLogsModalOpen] = useState(false);
  const [logsLoading, setLogsLoading] = useState(false);
  const [logsText, setLogsText] = useState("");
  const [snapshotModalOpen, setSnapshotModalOpen] = useState(false);
  const [snapshotName, setSnapshotName] = useState("");
  const [creatingSnapshot, setCreatingSnapshot] = useState(false);

  const loadSnapshots = async () => {
    setLoadingSnapshots(true);
    try {
      const data = await api.listSnapshots();
      setSnapshots(data);
    } catch {
      // ignore initial error
    } finally {
      setLoadingSnapshots(false);
    }
  };

  useEffect(() => {
    void loadSnapshots();
  }, []);

  const hasTransitional = instances.some((i) => TRANSITIONAL_STATES.has(i.status));

  useEffect(() => {
    if (!hasTransitional) return;
    const timer = window.setInterval(() => {
      void onRefresh();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [hasTransitional, onRefresh]);

  const filtered = instances.filter((inst) => {
    const q = filterText.trim().toLowerCase();
    if (!q) return true;
    return (
      inst.name.toLowerCase().includes(q) ||
      inst.id.toLowerCase().includes(q) ||
      inst.status.toLowerCase().includes(q) ||
      inst.instance_type.toLowerCase().includes(q) ||
      (inst.region_code ?? "").toLowerCase().includes(q)
    );
  });

  async function executeAction(action: "stop" | "start" | "reboot" | "terminate") {
    if (!selectedInstance) return;
    setActionBusy(true);
    try {
      const job =
        action === "stop"
          ? await api.stopInstance(selectedInstance.id)
          : action === "start"
            ? await api.startInstance(selectedInstance.id)
            : action === "reboot"
              ? await api.rebootInstance(selectedInstance.id)
              : await api.terminateInstance(selectedInstance.id);
      setConfirmAction(null);
      setConfirmPhrase("");
      onQueueJob(job.id, `${action} "${selectedInstance.name}"`);
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof ApiError ? err.message : `Failed to ${action} instance.`);
    } finally {
      setActionBusy(false);
    }
  }

  async function handleViewLogs() {
    if (!selectedInstance) return;
    setLogsModalOpen(true);
    setLogsLoading(true);
    setLogsText("");
    try {
      const res = await api.getInstanceLogs(selectedInstance.id, 120);
      setLogsText(res.logs || "(no stdout/stderr logs)");
    } catch (err) {
      setLogsText(err instanceof ApiError ? err.message : "Failed to fetch container logs.");
    } finally {
      setLogsLoading(false);
    }
  }

  async function handleCreateSnapshot() {
    if (!selectedInstance || !snapshotName.trim()) return;
    setCreatingSnapshot(true);
    try {
      await api.createInstanceSnapshot(selectedInstance.id, snapshotName.trim());
      setSnapshotModalOpen(false);
      setSnapshotName("");
      onNotify("success", `Queued snapshot "${snapshotName.trim()}" for ${selectedInstance.name}.`);
      await loadSnapshots();
    } catch (err) {
      onNotify("error", err instanceof ApiError ? err.message : "Failed to create snapshot.");
    } finally {
      setCreatingSnapshot(false);
    }
  }

  return (
    <Tabs
      tabs={[
        {
          id: "instances",
          label: `Instances (${instances.length})`,
          content: (
            <>
              <Table
                header={
                  <Header
                    variant="h1"
                    counter={`(${instances.length})`}
                    description="Isolated Docker-backed compute instances with enforced CPU/RAM caps and per-user networks."
                    actions={
                      <SpaceBetween direction="horizontal" size="xs">
                        {user.role === "admin" && (
                          <Toggle
                            checked={includeAll}
                            onChange={({ detail }) => onToggleIncludeAll(detail.checked)}
                          >
                            All tenants (admin)
                          </Toggle>
                        )}
                        <Button iconName="refresh" loading={loading} onClick={onRefresh}>
                          Refresh
                        </Button>
                        <Button
                          disabled={!selectedInstance || selectedInstance.status !== "running" || actionBusy}
                          onClick={() => void executeAction("reboot")}
                        >
                          Reboot
                        </Button>
                        <Button
                          disabled={!selectedInstance || !selectedInstance.container_id}
                          onClick={() => void handleViewLogs()}
                        >
                          View Logs
                        </Button>
                        <Button
                          disabled={!selectedInstance || selectedInstance.status === "terminated"}
                          onClick={() => {
                            setSnapshotName(`${selectedInstance?.name ?? "ec2"}-snap`);
                            setSnapshotModalOpen(true);
                          }}
                        >
                          Snapshot
                        </Button>
                        <Button
                          disabled={!selectedInstance || selectedInstance.status !== "running" || actionBusy}
                          onClick={() => {
                            setConfirmPhrase("");
                            setConfirmAction("stop");
                          }}
                        >
                          Stop
                        </Button>
                        <Button
                          disabled={!selectedInstance || selectedInstance.status !== "stopped" || actionBusy}
                          onClick={() => void executeAction("start")}
                        >
                          Start
                        </Button>
                        <Button
                          disabled={!selectedInstance || actionBusy}
                          onClick={() => {
                            setConfirmPhrase("");
                            setConfirmAction("terminate");
                          }}
                        >
                          Terminate
                        </Button>
                        <Button variant="primary" onClick={onLaunchWizard}>
                          Launch instances
                        </Button>
                      </SpaceBetween>
                    }
                  >
                    Instances
                  </Header>
                }
        selectionType="single"
        selectedItems={selectedInstance ? [selectedInstance] : []}
        onSelectionChange={({ detail }) => onSelectInstance(detail.selectedItems[0] ?? null)}
        items={filtered}
        loading={loading}
        loadingText="Loading EC2 instances..."
        filter={
          <TextFilter
            filteringPlaceholder="Find instances by name, ID, region, type, or state"
            filteringText={filterText}
            onChange={({ detail }) => setFilterText(detail.filteringText)}
          />
        }
        empty={
          <Box textAlign="center" color="inherit">
            <SpaceBetween size="xs">
              <b>No instances</b>
              <Box variant="p" color="inherit">
                Launch an isolated container instance to see it here.
              </Box>
              <Button variant="primary" onClick={onLaunchWizard}>
                Launch instances
              </Button>
            </SpaceBetween>
          </Box>
        }
        columnDefinitions={[
          {
            id: "name",
            header: "Name",
            cell: (item) => <strong>{item.name}</strong>,
          },
          {
            id: "id",
            header: "Instance ID",
            cell: (item) => <code>{item.id.slice(0, 8)}</code>,
          },
          {
            id: "status",
            header: "Instance state",
            cell: (item) => (
              <StatusIndicator type={statusIndicatorType(item.status)}>
                {item.status}
              </StatusIndicator>
            ),
          },
          {
            id: "type",
            header: "Instance type",
            cell: (item) => item.instance_type,
          },
          {
            id: "region",
            header: "Region",
            cell: (item) => item.region_code || "-",
          },
          {
            id: "limits",
            header: "vCPU / RAM",
            cell: (item) => `${item.cpu_limit} vCPU / ${item.memory_limit_mb} MB`,
          },
          {
            id: "url",
            header: "Public DNS / URL",
            cell: (item) =>
              item.url && item.status === "running" ? (
                <Link external href={item.url}>
                  {item.url.replace(/^https?:\/\//, "")}
                </Link>
              ) : (
                "-"
              ),
          },
          {
            id: "created_at",
            header: "Launch time",
            cell: (item) => formatDateTime(item.created_at),
          },
        ]}
      />

      <Modal
        visible={confirmAction === "stop" && selectedInstance !== null}
        onDismiss={() => setConfirmAction(null)}
        header={`Stop instance "${selectedInstance?.name}"?`}
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setConfirmAction(null)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                loading={actionBusy}
                onClick={() => void executeAction("stop")}
              >
                Stop instance
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="s">
          <Box variant="p">
            Stopping <strong>{selectedInstance?.name}</strong> (
            <code>{selectedInstance?.id.slice(0, 8)}</code>) halts the container and closes the
            active billing metering interval. You can start it again later.
          </Box>
        </SpaceBetween>
      </Modal>

      <Modal
        visible={confirmAction === "terminate" && selectedInstance !== null}
        onDismiss={() => setConfirmAction(null)}
        header={`Terminate instance "${selectedInstance?.name}"?`}
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setConfirmAction(null)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                disabled={confirmPhrase.trim().toLowerCase() !== "terminate"}
                loading={actionBusy}
                onClick={() => void executeAction("terminate")}
              >
                Terminate instance
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          <Alert type="warning">
            Termination permanently removes container <code>{selectedInstance?.container_id || "pending"}</code>{" "}
            and its reverse-proxy route. This action cannot be undone.
          </Alert>
          <FormField label='Type "terminate" to confirm permanent removal'>
            <Input
              value={confirmPhrase}
              onChange={({ detail }) => setConfirmPhrase(detail.value)}
              placeholder="terminate"
            />
          </FormField>
        </SpaceBetween>
      </Modal>

      <Modal
        visible={logsModalOpen}
        onDismiss={() => setLogsModalOpen(false)}
        size="large"
        header={`Container Logs — ${selectedInstance?.name ?? ""}`}
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <CopyToClipboard
                copyButtonText="Copy Logs"
                copySuccessText="Copied"
                copyErrorText="Failed"
                textToCopy={logsText}
              />
              <Button variant="primary" onClick={() => setLogsModalOpen(false)}>
                Close
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        {logsLoading ? (
          <StatusIndicator type="loading">Fetching container stdout/stderr...</StatusIndicator>
        ) : (
          <pre
            style={{
              margin: 0,
              padding: 12,
              borderRadius: 6,
              background: "#0f141a",
              color: "#e6edf3",
              maxHeight: 380,
              overflow: "auto",
              fontSize: 12.5,
            }}
          >
            {logsText}
          </pre>
        )}
      </Modal>

      <Modal
        visible={snapshotModalOpen}
        onDismiss={() => setSnapshotModalOpen(false)}
        header={`Create Snapshot of "${selectedInstance?.name ?? ""}"`}
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setSnapshotModalOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                loading={creatingSnapshot}
                disabled={!snapshotName.trim()}
                onClick={() => void handleCreateSnapshot()}
              >
                Create snapshot
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <FormField label="Snapshot Name">
          <Input
            value={snapshotName}
            onChange={({ detail }) => setSnapshotName(detail.value)}
            placeholder="web-server-gold-v1"
          />
        </FormField>
      </Modal>
    </>
          ),
        },
        {
          id: "snapshots",
          label: `Snapshots (${snapshots.length})`,
          content: (
            <Table
              loading={loadingSnapshots}
              items={snapshots}
              trackBy="id"
              header={
                <Header
                  counter={`(${snapshots.length})`}
                  actions={
                    <Button iconName="refresh" onClick={() => void loadSnapshots()}>
                      Refresh
                    </Button>
                  }
                >
                  Container Image Snapshots (AMI Equivalent)
                </Header>
              }
              empty={
                <Box textAlign="center">
                  No snapshots yet. Select a running/stopped EC2 instance and click Snapshot.
                </Box>
              }
              columnDefinitions={[
                { id: "name", header: "Snapshot Name", cell: (s) => s.name, isRowHeader: true },
                { id: "tag", header: "Docker Image Tag", cell: (s) => <code>{s.image_tag}</code> },
                {
                  id: "status",
                  header: "State",
                  cell: (s) => (
                    <StatusIndicator type={statusIndicatorType(s.status === "ready" ? "running" : s.status)}>
                      {s.status}
                    </StatusIndicator>
                  ),
                },
                { id: "size", header: "Size", cell: (s) => `${s.size_mb} MB` },
                { id: "created", header: "Created", cell: (s) => formatDateTime(s.created_at) },
              ]}
            />
          ),
        },
      ]}
    />
  );
}

export function EC2SplitPanel({ instance }: { instance: ComputeInstance | null }) {
  if (!instance) {
    return (
      <SplitPanel header="Select an instance">
        Select an instance row to inspect compute metadata, network isolation, and security boundaries.
      </SplitPanel>
    );
  }
  return (
    <SplitPanel header={`Instance: ${instance.name} (${instance.id.slice(0, 8)})`}>
      <Tabs
        tabs={[
          {
            id: "details",
            label: "Details",
            content: (
              <KeyValuePairs
                columns={3}
                items={[
                  {
                    label: "Instance ID",
                    value: (
                      <CopyToClipboard
                        variant="inline"
                        copyButtonText="Copy ID"
                        copySuccessText="Copied"
                        copyErrorText="Failed"
                        textToCopy={instance.id}
                      />
                    ),
                  },
                  {
                    label: "Instance State",
                    value: (
                      <StatusIndicator type={statusIndicatorType(instance.status)}>
                        {instance.status}
                      </StatusIndicator>
                    ),
                  },
                  { label: "Instance Type", value: instance.instance_type },
                  { label: "Region", value: instance.region_code || "-" },
                  { label: "AMI / Image", value: <code>{instance.image}</code> },
                  { label: "Launch Time", value: formatDateTime(instance.created_at) },
                ]}
              />
            ),
          },
          {
            id: "networking",
            label: "Networking & Proxy",
            content: (
              <KeyValuePairs
                columns={2}
                items={[
                  {
                    label: "Isolated Bridge Network",
                    value: instance.network_name ? (
                      <CopyToClipboard
                        variant="inline"
                        copyButtonText="Copy network"
                        copySuccessText="Copied"
                        copyErrorText="Failed"
                        textToCopy={instance.network_name}
                      />
                    ) : (
                      "-"
                    ),
                  },
                  {
                    label: "Reverse Proxy URL",
                    value: instance.url ? (
                      <SpaceBetween direction="horizontal" size="xs">
                        <Link external href={instance.url}>
                          {instance.url}
                        </Link>
                        <CopyToClipboard
                          variant="icon"
                          copyButtonText="Copy URL"
                          copySuccessText="Copied"
                          copyErrorText="Failed"
                          textToCopy={instance.url}
                        />
                      </SpaceBetween>
                    ) : (
                      "-"
                    ),
                  },
                  {
                    label: "Container ID",
                    value: instance.container_id ? (
                      <CopyToClipboard
                        variant="inline"
                        copyButtonText="Copy container ID"
                        copySuccessText="Copied"
                        copyErrorText="Failed"
                        textToCopy={instance.container_id}
                      />
                    ) : (
                      "-"
                    ),
                  },
                ]}
              />
            ),
          },
          {
            id: "security",
            label: "Security & Compute Limits",
            content: (
              <KeyValuePairs
                columns={3}
                items={[
                  { label: "CPU Cap", value: `${instance.cpu_limit} vCPU (nano_cpus)` },
                  { label: "Memory / Swap Cap", value: `${instance.memory_limit_mb} MB` },
                  {
                    label: "Sandbox Flags",
                    value: "privileged=False, cap_drop=ALL, no-new-privileges:true",
                  },
                ]}
              />
            ),
          },
        ]}
      />
    </SplitPanel>
  );
}

interface LaunchWizardProps {
  catalog: PlatformCatalog | null;
  selectedRegion: string;
  quota: QuotaUsage | null;
  onCancel: () => void;
  onLaunched: (jobId: string, name: string) => Promise<void>;
}

export function LaunchInstanceWizard({
  catalog,
  selectedRegion,
  quota,
  onCancel,
  onLaunched,
}: LaunchWizardProps) {
  const images = catalog?.images ?? [];
  const instanceTypes = catalog?.instance_types ?? [];
  const regions = catalog?.regions ?? [];
  const defaults = catalog?.defaults;

  const defaultImage = images.find((i) => i.is_default)?.image_uri ?? images[0]?.image_uri ?? "";
  const defaultType = instanceTypes[0]?.name ?? "";
  const defaultRegion =
    selectedRegion || regions.find((r) => r.is_default)?.code || regions[0]?.code || "";

  const [activeStepIndex, setActiveStepIndex] = useState(0);
  const [name, setName] = useState("");
  const [image, setImage] = useState(defaultImage);
  const [instanceType, setInstanceType] = useState(defaultType);
  const [regionCode, setRegionCode] = useState(defaultRegion);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!image && defaultImage) setImage(defaultImage);
  }, [image, defaultImage]);

  useEffect(() => {
    if (!instanceType && defaultType) setInstanceType(defaultType);
  }, [instanceType, defaultType]);

  useEffect(() => {
    if (!regionCode && defaultRegion) setRegionCode(defaultRegion);
  }, [regionCode, defaultRegion]);

  const nameRegex = useMemo(() => {
    try {
      return new RegExp(defaults?.instance_name_pattern || "^[a-zA-Z0-9][a-zA-Z0-9_-]*$");
    } catch {
      return /^[a-zA-Z0-9][a-zA-Z0-9_-]*$/;
    }
  }, [defaults?.instance_name_pattern]);

  const nameValid = name.trim().length >= 2 && nameRegex.test(name.trim());
  const selectedTypeObj = instanceTypes.find((t) => t.name === instanceType);
  const selectedImageObj = images.find((img) => img.image_uri === image);
  const selectedRegionObj = regions.find((r) => r.code === regionCode);
  const quotaReached = quota !== null && quota.active_instances >= quota.max_instances;

  async function handleSubmit() {
    setError(null);
    setSubmitting(true);
    try {
      const job = await api.launchInstance({
        name: name.trim(),
        instance_type: instanceType,
        image: image || undefined,
        region_code: regionCode || undefined,
      });
      await onLaunched(job.id, name.trim());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to enqueue instance launch.");
      setSubmitting(false);
    }
  }

  return (
    <SpaceBetween size="l">
      {quotaReached && (
        <Alert type="warning">
          Active instance quota reached ({quota?.active_instances}/{quota?.max_instances}). Terminate
          an existing instance or ask an admin to raise your quota before launching.
        </Alert>
      )}
      {error && <Alert type="error">{error}</Alert>}
      <Wizard
        i18nStrings={{
          stepNumberLabel: (stepNumber) => `Step ${stepNumber}`,
          collapsedStepsLabel: (stepNumber, stepsCount) => `Step ${stepNumber} of ${stepsCount}`,
          cancelButton: "Cancel",
          previousButton: "Previous",
          nextButton: "Next",
          submitButton: "Launch instance",
        }}
        activeStepIndex={activeStepIndex}
        onNavigate={({ detail }) => {
          if (detail.requestedStepIndex > activeStepIndex && activeStepIndex === 0 && !nameValid) {
            setError("Enter a valid instance name (2–64 chars matching platform naming policy).");
            return;
          }
          setError(null);
          setActiveStepIndex(detail.requestedStepIndex);
        }}
        onCancel={onCancel}
        onSubmit={handleSubmit}
        isLoadingNextStep={submitting}
        steps={[
          {
            title: "Name, Region and AMI",
            description: "Select region placement and a vetted container AMI from the live catalog.",
            content: (
              <Container header={<Header variant="h2">Instance Identity &amp; AMI</Header>}>
                <SpaceBetween size="l">
                  <FormField
                    label="Name"
                    description="Letters, digits, hyphens, or underscores (must start with letter/digit)."
                    errorText={
                      name && !nameValid ? "Invalid name format (e.g. web-prod-01)" : undefined
                    }
                  >
                    <Input
                      value={name}
                      onChange={({ detail }) => setName(detail.value)}
                      placeholder="web-prod-01"
                    />
                  </FormField>

                  <FormField label="Target Region">
                    <Select
                      selectedOption={
                        selectedRegionObj
                          ? {
                              label: `${selectedRegionObj.name} (${selectedRegionObj.code})`,
                              value: selectedRegionObj.code,
                              description: `AZ ${selectedRegionObj.availability_zone}`,
                            }
                          : null
                      }
                      onChange={({ detail }) =>
                        setRegionCode(detail.selectedOption.value || defaultRegion)
                      }
                      options={regions.map((r) => ({
                        label: `${r.name} (${r.code})`,
                        value: r.code,
                        description: `AZ ${r.availability_zone} · *.${r.endpoint_suffix}`,
                      }))}
                    />
                  </FormField>

                  <FormField label="Application and OS Image (AMI)">
                    <Tiles
                      value={image}
                      onChange={({ detail }) => setImage(detail.value)}
                      items={images.map((img) => ({
                        value: img.image_uri,
                        label: `${img.display_name} (${img.image_uri})`,
                        description: img.description,
                      }))}
                    />
                  </FormField>
                </SpaceBetween>
              </Container>
            ),
          },
          {
            title: "Instance type",
            description: "Choose enforced vCPU, RAM limits, and live hourly pricing.",
            content: (
              <Container header={<Header variant="h2">Instance Size Profile</Header>}>
                <Tiles
                  value={instanceType}
                  onChange={({ detail }) => setInstanceType(detail.value)}
                  items={instanceTypes.map((t) => ({
                    value: t.name,
                    label: `${t.display_name} (${t.name}) — $${t.hourly_rate_usd.toFixed(2)} / hr ${defaults?.currency ?? "USD"}`,
                    description: `${t.cpu_limit} vCPU, ${t.memory_limit_mb} MB RAM/swap cap · ${t.description}`,
                  }))}
                />
              </Container>
            ),
          },
          {
            title: "Review and launch",
            description: "Confirm security isolation and submit async 202 provisioning job.",
            content: (
              <Container header={<Header variant="h2">Launch Summary</Header>}>
                <KeyValuePairs
                  columns={2}
                  items={[
                    { label: "Instance Name", value: name || "-" },
                    {
                      label: "Region",
                      value: selectedRegionObj
                        ? `${selectedRegionObj.name} (${selectedRegionObj.code})`
                        : regionCode || "-",
                    },
                    {
                      label: "Container Image (AMI)",
                      value: (
                        <code>{selectedImageObj ? selectedImageObj.image_uri : image || "-"}</code>
                      ),
                    },
                    {
                      label: "Instance Type",
                      value: selectedTypeObj
                        ? `${selectedTypeObj.display_name} (${selectedTypeObj.cpu_limit} vCPU, ${selectedTypeObj.memory_limit_mb} MB, $${selectedTypeObj.hourly_rate_usd.toFixed(2)}/hr)`
                        : instanceType,
                    },
                    {
                      label: "Security Sandbox",
                      value: "cap_drop=ALL, privileged=False, no-new-privileges:true",
                    },
                    {
                      label: "Network Isolation",
                      value: `${defaults?.docker_network_prefix ?? "minicloud-net"}-<user_id> + Nginx proxy`,
                    },
                  ]}
                />
              </Container>
            ),
          },
        ]}
      />
    </SpaceBetween>
  );
}
