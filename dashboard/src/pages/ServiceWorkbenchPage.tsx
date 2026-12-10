import { useCallback, useEffect, useMemo, useState } from "react";
import Alert from "@cloudscape-design/components/alert";
import Badge from "@cloudscape-design/components/badge";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import ColumnLayout from "@cloudscape-design/components/column-layout";
import Container from "@cloudscape-design/components/container";
import CopyToClipboard from "@cloudscape-design/components/copy-to-clipboard";
import FormField from "@cloudscape-design/components/form-field";
import Header from "@cloudscape-design/components/header";
import Input from "@cloudscape-design/components/input";
import Modal from "@cloudscape-design/components/modal";
import Select from "@cloudscape-design/components/select";
import SpaceBetween from "@cloudscape-design/components/space-between";
import StatusIndicator from "@cloudscape-design/components/status-indicator";
import Table from "@cloudscape-design/components/table";
import Tabs from "@cloudscape-design/components/tabs";
import Textarea from "@cloudscape-design/components/textarea";
import Toggle from "@cloudscape-design/components/toggle";

import {
  api,
  AuditEventItem,
  AwsServiceBlueprint,
  AwsServiceItem,
  formatDateTime,
  ServiceResourceItem,
} from "../api/client";
import { AwsCategoryIcon } from "../components/AwsIcons";
import { ConsoleRoute } from "../components/ConsoleLayout";

interface ServiceWorkbenchPageProps {
  slug: string;
  awsServices: AwsServiceItem[];
  selectedRegion: string;
  onNavigate: (route: ConsoleRoute) => void;
  onNotify: (type: "success" | "error" | "info", content: string) => void;
}

export function ServiceWorkbenchPage({
  slug,
  awsServices,
  selectedRegion,
  onNavigate,
  onNotify,
}: ServiceWorkbenchPageProps) {
  const serviceFromList = useMemo(
    () => awsServices.find((s) => s.slug === slug) ?? null,
    [awsServices, slug]
  );

  const [serviceDetail, setServiceDetail] = useState<AwsServiceItem | null>(serviceFromList);
  const blueprint: AwsServiceBlueprint | undefined = serviceDetail?.blueprint;

  const [resources, setResources] = useState<ServiceResourceItem[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<ServiceResourceItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState("");
  const [regionCode, setRegionCode] = useState(selectedRegion || "us-east-1");
  const [fieldValues, setFieldValues] = useState<Record<string, string | number | boolean>>({});
  const [tagsText, setTagsText] = useState('{\n  "Environment": "production"\n}');
  const [submitting, setSubmitting] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    setRegionCode(selectedRegion || "us-east-1");
  }, [selectedRegion]);

  useEffect(() => {
    if (serviceFromList?.blueprint) {
      setServiceDetail(serviceFromList);
    } else {
      void api
        .listAwsServices({ q: slug })
        .then((res) => {
          const exact = res.items.find((s) => s.slug === slug);
          if (exact) setServiceDetail(exact);
        })
        .catch(() => {});
    }
  }, [slug, serviceFromList]);

  useEffect(() => {
    const defaults: Record<string, string | number | boolean> = {};
    for (const f of blueprint?.fields ?? []) {
      defaults[f.name] = f.default_value;
    }
    setFieldValues(defaults);
  }, [blueprint, slug]);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [resRows, auditRows] = await Promise.all([
        api.listServiceResources(slug),
        api.listCloudTrailEvents({ event_source: `${slug}.minicloud.local`, limit: 25 }).catch(() => []),
      ]);
      setResources(resRows);
      setAuditEvents(auditRows);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to load service resources");
    } finally {
      setLoading(false);
    }
  }, [slug, onNotify]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreate = async () => {
    setFormError(null);
    let parsedTags: Record<string, string> = {};
    try {
      parsedTags = JSON.parse(tagsText || "{}");
    } catch {
      setFormError("Tags must be valid JSON.");
      return;
    }
    setSubmitting(true);
    try {
      await api.createServiceResource(slug, {
        name: name.trim(),
        region_code: blueprint?.global_service ? "global" : regionCode.trim() || "us-east-1",
        config: fieldValues,
        tags: parsedTags,
      });
      setCreateOpen(false);
      setName("");
      onNotify("success", `Provisioned ${blueprint?.resource_label ?? slug} in PostgreSQL.`);
      await loadData();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to create resource");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRunAction = async (actionId: string, actionLabel: string) => {
    const target = selected[0];
    if (!target) return;
    setActionBusy(true);
    try {
      const updated = await api.runServiceResourceAction(slug, target.id, actionId);
      setSelected([updated]);
      onNotify("success", `${actionLabel} executed on "${updated.name}" (status: ${updated.status}).`);
      await loadData();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Action failed");
    } finally {
      setActionBusy(false);
    }
  };

  const handleDelete = async (res: ServiceResourceItem) => {
    try {
      await api.deleteServiceResource(slug, res.id);
      setSelected([]);
      onNotify("info", `Deleted ${res.name}.`);
      await loadData();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to delete resource");
    }
  };

  const terraformCode = useMemo(() => {
    const tfType = blueprint?.terraform_type ?? `aws_${slug.replace(/[^a-z0-9_]/gi, "_")}_resource`;
    if (resources.length === 0) {
      return `terraform {\n  required_version = ">= 1.6.0"\n}\n\nresource "${tfType}" "example" {\n  name   = "${slug}-primary"\n  region = "${selectedRegion}"\n}`;
    }
    return resources
      .map((r) => {
        const resName = r.name.replace(/[^a-z0-9_]/gi, "_").toLowerCase();
        const extra = Object.entries(r.config)
          .map(([k, v]) => `  ${k} = ${JSON.stringify(v)}`)
          .join("\n");
        return `resource "${tfType}" "${resName}" {\n  name   = "${r.name}"\n  region = "${r.region_code}"\n${extra ? `${extra}\n` : ""}  tags   = ${JSON.stringify(r.tags)}\n}`;
      })
      .join("\n\n");
  }, [blueprint, resources, selectedRegion, slug]);

  const cloudFormationJson = useMemo(() => {
    const cfnType = blueprint?.cloudformation_type ?? `AWS::${slug}::Resource`;
    const list =
      resources.length > 0
        ? resources
        : [
            {
              id: "sample",
              name: `${slug}-example`,
              region_code: selectedRegion,
              config: fieldValues,
              tags: {},
            },
          ];
    return JSON.stringify(
      {
        AWSTemplateFormatVersion: "2010-09-09",
        Description: `Mini Cloud ${serviceDetail?.name ?? slug} stack`,
        Resources: Object.fromEntries(
          list.map((r, i) => [
            `Resource${i + 1}`,
            {
              Type: cfnType,
              Properties: {
                Name: r.name,
                Region: r.region_code,
                ...r.config,
              },
            },
          ])
        ),
      },
      null,
      2
    );
  }, [blueprint, fieldValues, resources, selectedRegion, serviceDetail, slug]);

  const activeResource = selected[0] ?? resources[0] ?? null;

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description={
          serviceDetail
            ? `${serviceDetail.category} · ${serviceDetail.description}`
            : `AWS Service Console for ${slug}`
        }
        actions={
          <SpaceBetween direction="horizontal" size="xs">
            <Button onClick={() => onNavigate("services")}>All 220 Services</Button>
            <Button iconName="refresh" onClick={() => void loadData()} loading={loading}>
              Refresh
            </Button>
            <Button variant="primary" onClick={() => setCreateOpen(true)}>
              Create {blueprint?.resource_label ?? serviceDetail?.short_name ?? slug}
            </Button>
          </SpaceBetween>
        }
      >
        <SpaceBetween direction="horizontal" size="s" alignItems="center">
          <AwsCategoryIcon category={serviceDetail?.category ?? "Compute"} size={36} />
          <span>{serviceDetail?.name ?? slug}</span>
        </SpaceBetween>
      </Header>

      <Container>
        <ColumnLayout columns={4} variant="text-grid">
          <div>
            <Box variant="awsui-key-label">CloudWatch Namespace</Box>
            <code>{blueprint?.metrics.namespace ?? `AWS/${slug}`}</code>
          </div>
          <div>
            <Box variant="awsui-key-label">ARN Pattern</Box>
            <code style={{ fontSize: 12 }}>{blueprint?.arn_pattern ?? `arn:aws:${slug}:...`}</code>
          </div>
          <div>
            <Box variant="awsui-key-label">Scope / Region</Box>
            <Badge color={blueprint?.global_service ? "blue" : "grey"}>
              {blueprint?.global_service ? "Global Service" : selectedRegion || "us-east-1"}
            </Badge>
          </div>
          <div>
            <Box variant="awsui-key-label">CloudTrail &amp; Tags</Box>
            <StatusIndicator type="success">Audited ({auditEvents.length} events)</StatusIndicator>
          </div>
        </ColumnLayout>
      </Container>

      <Tabs
        tabs={[
          {
            id: "resources",
            label: `${blueprint?.resource_label ?? "Resource"}s (${resources.length})`,
            content: (
              <Table
                loading={loading}
                items={resources}
                selectedItems={selected}
                onSelectionChange={({ detail }) => setSelected(detail.selectedItems)}
                selectionType="single"
                trackBy="id"
                header={
                  <Header
                    counter={`(${resources.length})`}
                    actions={
                      <SpaceBetween direction="horizontal" size="xs">
                        {(blueprint?.actions ?? []).map((act) => (
                          <Button
                            key={act.id}
                            disabled={selected.length === 0 || actionBusy}
                            onClick={() => void handleRunAction(act.id, act.label)}
                          >
                            {act.label}
                          </Button>
                        ))}
                        <Button
                          disabled={selected.length === 0}
                          onClick={() => selected[0] && void handleDelete(selected[0])}
                        >
                          Delete
                        </Button>
                      </SpaceBetween>
                    }
                  >
                    Provisioned {blueprint?.resource_label ?? slug}s
                  </Header>
                }
                empty={
                  <Box textAlign="center" color="inherit">
                    <b>No {blueprint?.resource_label ?? slug} resources created yet</b>
                    <Box padding={{ bottom: "s" }} color="inherit">
                      Configure typed service parameters persisted in PostgreSQL with full ARN &amp; CloudTrail audit tracking.
                    </Box>
                    <Button variant="primary" onClick={() => setCreateOpen(true)}>
                      Create {blueprint?.resource_label ?? "Resource"}
                    </Button>
                  </Box>
                }
                columnDefinitions={[
                  { id: "name", header: "Name", cell: (r) => r.name, isRowHeader: true },
                  {
                    id: "arn",
                    header: "ARN",
                    cell: (r) =>
                      r.arn ? (
                        <CopyToClipboard
                          variant="inline"
                          copyButtonText="Copy ARN"
                          copySuccessText="Copied"
                          copyErrorText="Failed"
                          textToCopy={r.arn}
                        />
                      ) : (
                        "-"
                      ),
                  },
                  {
                    id: "status",
                    header: "State",
                    cell: (r) => (
                      <StatusIndicator
                        type={
                          r.status === "active" || r.status === "deployed" || r.status === "verified"
                            ? "success"
                            : "stopped"
                        }
                      >
                        {r.status}
                      </StatusIndicator>
                    ),
                  },
                  { id: "region", header: "Region", cell: (r) => r.region_code },
                  {
                    id: "config",
                    header: "Configuration",
                    cell: (r) => <code>{JSON.stringify(r.config)}</code>,
                  },
                  { id: "created", header: "Created", cell: (r) => formatDateTime(r.created_at) },
                ]}
              />
            ),
          },
          {
            id: "config",
            label: "Configuration & Schema",
            content: (
              <Container header={<Header variant="h2">Service Parameters ({blueprint?.short_name ?? slug})</Header>}>
                {activeResource ? (
                  <ColumnLayout columns={2} variant="text-grid">
                    {Object.entries(activeResource.config).map(([k, v]) => (
                      <div key={k}>
                        <Box variant="awsui-key-label">{k}</Box>
                        <div>{String(v)}</div>
                      </div>
                    ))}
                  </ColumnLayout>
                ) : (
                  <ColumnLayout columns={2} variant="text-grid">
                    {(blueprint?.fields ?? []).map((f) => (
                      <div key={f.name}>
                        <Box variant="awsui-key-label">{f.label}</Box>
                        <div>
                          Default: <code>{String(f.default_value)}</code> ({f.type})
                        </div>
                      </div>
                    ))}
                  </ColumnLayout>
                )}
              </Container>
            ),
          },
          {
            id: "observability",
            label: `CloudWatch & CloudTrail (${auditEvents.length})`,
            content: (
              <SpaceBetween size="l">
                <Container header={<Header variant="h2">CloudWatch Metric Stream</Header>}>
                  <ColumnLayout columns={3} variant="text-grid">
                    {(blueprint?.metrics.metric_names ?? []).map((m) => (
                      <div key={m}>
                        <Box variant="awsui-key-label">
                          {blueprint?.metrics.namespace} :: {m}
                        </Box>
                        <StatusIndicator type="success">
                          {resources.length > 0 ? "Active Telemetry" : "Awaiting Resources"}
                        </StatusIndicator>
                      </div>
                    ))}
                  </ColumnLayout>
                </Container>
                <Table
                  items={auditEvents}
                  trackBy="id"
                  header={<Header counter={`(${auditEvents.length})`}>Service CloudTrail Events</Header>}
                  empty={<Box textAlign="center">No CloudTrail events for {slug} yet.</Box>}
                  columnDefinitions={[
                    { id: "time", header: "Time", cell: (e) => formatDateTime(e.created_at) },
                    { id: "event", header: "Event Name", cell: (e) => e.event_name },
                    { id: "actor", header: "Actor", cell: (e) => e.actor_email },
                    { id: "details", header: "Details", cell: (e) => <code>{e.details_json}</code> },
                  ]}
                />
              </SpaceBetween>
            ),
          },
          {
            id: "iac",
            label: "Terraform / CFN / AWS CLI",
            content: (
              <SpaceBetween size="l">
                <Container header={<Header variant="h2">AWS CLI v2 Commands</Header>}>
                  <SpaceBetween size="s">
                    {(blueprint?.cli_commands ?? []).map((cmd) => (
                      <CopyToClipboard
                        key={cmd}
                        copyButtonText="Copy CLI"
                        copySuccessText="Copied"
                        copyErrorText="Failed"
                        textToCopy={cmd.replace("<region>", selectedRegion || "us-east-1")}
                      />
                    ))}
                    <pre style={{ margin: 0, padding: 12, borderRadius: 6, background: "#0f141a", color: "#e6edf3", overflowX: "auto" }}>
                      {(blueprint?.cli_commands ?? [])
                        .map((c) => c.replace("<region>", selectedRegion || "us-east-1"))
                        .join("\n")}
                    </pre>
                  </SpaceBetween>
                </Container>
                <Container
                  header={
                    <Header
                      actions={
                        <CopyToClipboard
                          copyButtonText="Copy Terraform"
                          copySuccessText="Copied"
                          copyErrorText="Failed"
                          textToCopy={terraformCode}
                        />
                      }
                    >
                      Terraform HCL
                    </Header>
                  }
                >
                  <pre style={{ margin: 0, padding: 12, borderRadius: 6, background: "#0f141a", color: "#e6edf3", overflowX: "auto" }}>
                    {terraformCode}
                  </pre>
                </Container>
                <Container
                  header={
                    <Header
                      actions={
                        <CopyToClipboard
                          copyButtonText="Copy CFN JSON"
                          copySuccessText="Copied"
                          copyErrorText="Failed"
                          textToCopy={cloudFormationJson}
                        />
                      }
                    >
                      CloudFormation Template
                    </Header>
                  }
                >
                  <pre style={{ margin: 0, padding: 12, borderRadius: 6, background: "#0f141a", color: "#e6edf3", overflowX: "auto" }}>
                    {cloudFormationJson}
                  </pre>
                </Container>
              </SpaceBetween>
            ),
          },
        ]}
      />

      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header={`Create ${blueprint?.resource_label ?? slug}`}
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setCreateOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                onClick={() => void handleCreate()}
                loading={submitting}
                disabled={!name.trim()}
              >
                Create {blueprint?.resource_label ?? "Resource"}
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          {formError && <Alert type="error">{formError}</Alert>}
          <FormField label="Resource Name">
            <Input
              value={name}
              onChange={({ detail }) => setName(detail.value)}
              placeholder={`${slug}-prod-01`}
            />
          </FormField>
          {!blueprint?.global_service && (
            <FormField label="Region">
              <Input value={regionCode} onChange={({ detail }) => setRegionCode(detail.value)} />
            </FormField>
          )}
          {(blueprint?.fields ?? []).map((f) => {
            const val = fieldValues[f.name] ?? f.default_value;
            if (f.type === "select") {
              return (
                <FormField key={f.name} label={f.label} description={f.helper || undefined}>
                  <Select
                    selectedOption={{ label: String(val), value: String(val) }}
                    onChange={({ detail }) =>
                      setFieldValues((prev) => ({ ...prev, [f.name]: detail.selectedOption.value ?? "" }))
                    }
                    options={f.options.map((o) => ({ label: o, value: o }))}
                  />
                </FormField>
              );
            }
            if (f.type === "boolean") {
              return (
                <FormField key={f.name} label={f.label}>
                  <Toggle
                    checked={Boolean(val)}
                    onChange={({ detail }) =>
                      setFieldValues((prev) => ({ ...prev, [f.name]: detail.checked }))
                    }
                  >
                    {Boolean(val) ? "Enabled" : "Disabled"}
                  </Toggle>
                </FormField>
              );
            }
            return (
              <FormField key={f.name} label={f.label} description={f.helper || undefined}>
                <Input
                  type={f.type === "number" ? "number" : "text"}
                  value={String(val)}
                  onChange={({ detail }) =>
                    setFieldValues((prev) => ({
                      ...prev,
                      [f.name]: f.type === "number" ? Number(detail.value || 0) : detail.value,
                    }))
                  }
                />
              </FormField>
            );
          })}
          <FormField label="AWS Resource Tags (JSON)">
            <Textarea rows={3} value={tagsText} onChange={({ detail }) => setTagsText(detail.value)} />
          </FormField>
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}
