import { useCallback, useEffect, useState } from "react";
import Alert from "@cloudscape-design/components/alert";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import CopyToClipboard from "@cloudscape-design/components/copy-to-clipboard";
import FormField from "@cloudscape-design/components/form-field";
import Header from "@cloudscape-design/components/header";
import Input from "@cloudscape-design/components/input";
import Modal from "@cloudscape-design/components/modal";
import Select from "@cloudscape-design/components/select";
import SpaceBetween from "@cloudscape-design/components/space-between";
import StatusIndicator from "@cloudscape-design/components/status-indicator";
import Table from "@cloudscape-design/components/table";

import { api, formatDateTime, PlatformCatalog, RdsDatabaseItem } from "../api/client";
import { AwsServiceIcon } from "../components/AwsIcons";

interface RDSPageProps {
  catalog: PlatformCatalog | null;
  onNotify: (type: "success" | "error" | "info", content: string) => void;
}

export function RDSPage({ catalog, onNotify }: RDSPageProps) {
  const [databases, setDatabases] = useState<RdsDatabaseItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<RdsDatabaseItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);

  const [name, setName] = useState("");
  const [engine, setEngine] = useState<"postgres" | "redis">("postgres");
  const [instanceType, setInstanceType] = useState(
    catalog?.instance_types[0]?.name ?? "t3.micro"
  );
  const [dbName, setDbName] = useState("appdb");
  const [username, setUsername] = useState("postgres");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const loadDatabases = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listRdsDatabases();
      setDatabases(data);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to load RDS databases");
    } finally {
      setLoading(false);
    }
  }, [onNotify]);

  useEffect(() => {
    void loadDatabases();
  }, [loadDatabases]);

  const handleCreate = async () => {
    setFormError(null);
    setSubmitting(true);
    try {
      await api.createRdsDatabase({
        name: name.trim(),
        engine,
        instance_type: instanceType,
        db_name: dbName.trim() || "appdb",
        username: username.trim() || "postgres",
        password,
      });
      setCreateOpen(false);
      setName("");
      setPassword("");
      onNotify("success", `Provisioning RDS ${engine} database "${name}" inside your VPC.`);
      await loadDatabases();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to create RDS database");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (db: RdsDatabaseItem) => {
    try {
      await api.deleteRdsDatabase(db.id);
      setSelected([]);
      onNotify("info", `Terminating RDS database "${db.name}".`);
      await loadDatabases();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to delete RDS database");
    }
  };

  const instanceTypeOptions = (catalog?.instance_types ?? []).map((t) => ({
    label: `${t.display_name} (${t.cpu_limit} vCPU, ${t.memory_limit_mb} MB)`,
    value: t.name,
  }));

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Provision managed PostgreSQL 16 & Redis 7 database containers on your isolated tenant VPC."
        actions={
          <SpaceBetween direction="horizontal" size="xs">
            <Button iconName="refresh" onClick={() => void loadDatabases()} loading={loading}>
              Refresh
            </Button>
            <Button variant="primary" onClick={() => setCreateOpen(true)}>
              Create database
            </Button>
          </SpaceBetween>
        }
      >
        <SpaceBetween direction="horizontal" size="s" alignItems="center">
          <AwsServiceIcon service="rds" size={36} />
          <span>Amazon RDS — Managed Databases</span>
        </SpaceBetween>
      </Header>

      <Table
        loading={loading}
        items={databases}
        selectedItems={selected}
        onSelectionChange={({ detail }) => setSelected(detail.selectedItems)}
        selectionType="single"
        trackBy="id"
        header={
          <Header
            counter={`(${databases.length})`}
            actions={
              <Button
                disabled={selected.length === 0}
                onClick={() => selected[0] && void handleDelete(selected[0])}
              >
                Delete database
              </Button>
            }
          >
            DB Instances
          </Header>
        }
        empty={
          <Box textAlign="center" color="inherit">
            <b>No managed databases yet</b>
            <Box padding={{ bottom: "s" }} color="inherit">
              Launch an isolated PostgreSQL 16 or Redis 7 instance attached to your VPC bridge.
            </Box>
            <Button variant="primary" onClick={() => setCreateOpen(true)}>
              Create database
            </Button>
          </Box>
        }
        columnDefinitions={[
          { id: "name", header: "DB Identifier", cell: (d) => d.name, isRowHeader: true },
          { id: "engine", header: "Engine", cell: (d) => d.engine.toUpperCase() },
          {
            id: "status",
            header: "Status",
            cell: (d) => (
              <StatusIndicator
                type={
                  d.status === "running"
                    ? "success"
                    : d.status === "failed"
                      ? "error"
                      : "in-progress"
                }
              >
                {d.status}
              </StatusIndicator>
            ),
          },
          { id: "type", header: "Class", cell: (d) => d.instance_type },
          {
            id: "endpoint",
            header: "Endpoint",
            cell: (d) =>
              d.endpoint ? (
                <CopyToClipboard
                  variant="inline"
                  copyButtonText="Copy"
                  copySuccessText="Copied"
                  copyErrorText="Failed"
                  textToCopy={d.endpoint}
                />
              ) : (
                "Pending..."
              ),
          },
          { id: "network", header: "VPC Network", cell: (d) => <code>{d.network_name}</code> },
          { id: "created", header: "Created", cell: (d) => formatDateTime(d.created_at) },
        ]}
      />

      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Create Managed RDS Database"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setCreateOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                loading={submitting}
                disabled={!name.trim() || password.length < 8}
                onClick={() => void handleCreate()}
              >
                Create database
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          {formError && <Alert type="error">{formError}</Alert>}
          <FormField label="DB Instance Identifier">
            <Input
              value={name}
              onChange={({ detail }) => setName(detail.value)}
              placeholder="orders-pg-primary"
            />
          </FormField>
          <FormField label="Database Engine">
            <Select
              selectedOption={{
                label: engine === "postgres" ? "PostgreSQL 16 Alpine" : "Redis 7 Alpine",
                value: engine,
              }}
              onChange={({ detail }) =>
                setEngine((detail.selectedOption.value as "postgres" | "redis") ?? "postgres")
              }
              options={[
                { label: "PostgreSQL 16 Alpine", value: "postgres" },
                { label: "Redis 7 Alpine", value: "redis" },
              ]}
            />
          </FormField>
          {instanceTypeOptions.length > 0 && (
            <FormField label="Instance Class">
              <Select
                selectedOption={
                  instanceTypeOptions.find((o) => o.value === instanceType) ??
                  instanceTypeOptions[0]
                }
                onChange={({ detail }) =>
                  setInstanceType(detail.selectedOption.value ?? instanceType)
                }
                options={instanceTypeOptions}
              />
            </FormField>
          )}
          <FormField label="Initial Database Name">
            <Input value={dbName} onChange={({ detail }) => setDbName(detail.value)} />
          </FormField>
          <FormField label="Master Username">
            <Input value={username} onChange={({ detail }) => setUsername(detail.value)} />
          </FormField>
          <FormField label="Master Password" constraintText="Minimum 8 characters.">
            <Input
              type="password"
              value={password}
              onChange={({ detail }) => setPassword(detail.value)}
            />
          </FormField>
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}
