import { useCallback, useEffect, useState } from "react";
import Alert from "@cloudscape-design/components/alert";
import Badge from "@cloudscape-design/components/badge";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import Container from "@cloudscape-design/components/container";
import CopyToClipboard from "@cloudscape-design/components/copy-to-clipboard";
import FormField from "@cloudscape-design/components/form-field";
import Header from "@cloudscape-design/components/header";
import Input from "@cloudscape-design/components/input";
import KeyValuePairs from "@cloudscape-design/components/key-value-pairs";
import Modal from "@cloudscape-design/components/modal";
import ProgressBar from "@cloudscape-design/components/progress-bar";
import Select from "@cloudscape-design/components/select";
import SpaceBetween from "@cloudscape-design/components/space-between";
import StatusIndicator from "@cloudscape-design/components/status-indicator";
import Table from "@cloudscape-design/components/table";
import Tabs from "@cloudscape-design/components/tabs";

import {
  AdminUserSummary,
  ApiError,
  IamAccessKeyCreated,
  IamAccessKeyItem,
  PlatformCatalog,
  QuotaUsage,
  User,
  api,
  formatBytes,
  formatDateTime,
} from "../api/client";

interface IAMPageProps {
  user: User;
  quota: QuotaUsage | null;
  catalog: PlatformCatalog | null;
  onRefresh: () => Promise<void>;
  onRefreshCatalog: () => Promise<void>;
  onNotify: (type: "success" | "error", content: string) => void;
}

export function IAMPage({
  user,
  quota,
  catalog,
  onRefresh,
  onRefreshCatalog,
  onNotify,
}: IAMPageProps) {
  const [users, setUsers] = useState<AdminUserSummary[]>([]);
  const [selectedUser, setSelectedUser] = useState<AdminUserSummary | null>(null);
  const [loadingUsers, setLoadingUsers] = useState(false);

  const [quotaModalOpen, setQuotaModalOpen] = useState(false);
  const [editMaxInst, setEditMaxInst] = useState("");
  const [editMaxStorage, setEditMaxStorage] = useState("");
  const [editRole, setEditRole] = useState<"user" | "admin">("user");
  const [savingUser, setSavingUser] = useState(false);
  const [userModalError, setUserModalError] = useState<string | null>(null);

  // Admin catalog creation state
  const [typeModalOpen, setTypeModalOpen] = useState(false);
  const [newTypeName, setNewTypeName] = useState("");
  const [newTypeDisplay, setNewTypeDisplay] = useState("");
  const [newTypeCpu, setNewTypeCpu] = useState("2.0");
  const [newTypeMem, setNewTypeMem] = useState("2048");
  const [newTypeRate, setNewTypeRate] = useState("0.20");
  const [newTypeDesc, setNewTypeDesc] = useState("");

  const [imageModalOpen, setImageModalOpen] = useState(false);
  const [newImgUri, setNewImgUri] = useState("");
  const [newImgName, setNewImgName] = useState("");
  const [newImgCmd, setNewImgCmd] = useState("");
  const [newImgDesc, setNewImgDesc] = useState("");

  const [regionModalOpen, setRegionModalOpen] = useState(false);
  const [newRegCode, setNewRegCode] = useState("");
  const [newRegName, setNewRegName] = useState("");
  const [newRegAz, setNewRegAz] = useState("");
  const [newRegSuffix, setNewRegSuffix] = useState("");

  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [savingCatalog, setSavingCatalog] = useState(false);

  const [accessKeys, setAccessKeys] = useState<IamAccessKeyItem[]>([]);
  const [loadingKeys, setLoadingKeys] = useState(false);
  const [keyModalOpen, setKeyModalOpen] = useState(false);
  const [keyDescription, setKeyDescription] = useState("");
  const [createdKey, setCreatedKey] = useState<IamAccessKeyCreated | null>(null);
  const [creatingKey, setCreatingKey] = useState(false);

  const defaults = catalog?.defaults;
  const isAdmin = user.role === "admin";

  const loadAccessKeys = useCallback(async () => {
    setLoadingKeys(true);
    try {
      const keys = await api.listIamKeys();
      setAccessKeys(keys);
    } catch {
      // ignore
    } finally {
      setLoadingKeys(false);
    }
  }, []);

  useEffect(() => {
    void loadAccessKeys();
  }, [loadAccessKeys]);

  async function handleCreateAccessKey() {
    setCreatingKey(true);
    try {
      const res = await api.createIamKey(keyDescription.trim() || "CLI Access Key");
      setCreatedKey(res);
      setKeyDescription("");
      onNotify("success", `Created IAM access key ${res.access_key_id}.`);
      await loadAccessKeys();
    } catch (err) {
      onNotify("error", err instanceof ApiError ? err.message : "Failed to create access key.");
    } finally {
      setCreatingKey(false);
    }
  }

  async function handleDeleteAccessKey(keyId: string) {
    try {
      await api.deleteIamKey(keyId);
      onNotify("success", "Revoked IAM access key.");
      await loadAccessKeys();
    } catch (err) {
      onNotify("error", err instanceof ApiError ? err.message : "Failed to revoke access key.");
    }
  }

  const loadAdminUsers = useCallback(async () => {
    if (!isAdmin) return;
    setLoadingUsers(true);
    try {
      const rows = await api.listUsers();
      setUsers(rows);
    } finally {
      setLoadingUsers(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    void loadAdminUsers();
  }, [loadAdminUsers]);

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

  function openEditUserModal(target: AdminUserSummary) {
    setSelectedUser(target);
    setEditMaxInst(String(target.max_instances));
    setEditMaxStorage(String(target.max_storage_mb));
    setEditRole(target.role === "admin" ? "admin" : "user");
    setUserModalError(null);
    setQuotaModalOpen(true);
  }

  async function handleSaveUserChanges() {
    if (!selectedUser) return;
    setUserModalError(null);
    setSavingUser(true);
    try {
      await api.updateUserQuota(selectedUser.id, {
        max_instances: Number(editMaxInst),
        max_storage_mb: Number(editMaxStorage),
      });
      if (editRole !== selectedUser.role) {
        await api.updateUserIam(selectedUser.id, { role: editRole });
      }
      onNotify("success", `Updated IAM & quotas for ${selectedUser.email}.`);
      setQuotaModalOpen(false);
      await Promise.all([onRefresh(), loadAdminUsers()]);
    } catch (err) {
      setUserModalError(err instanceof ApiError ? err.message : "Failed to save user changes.");
    } finally {
      setSavingUser(false);
    }
  }

  async function handleCreateType() {
    setCatalogError(null);
    setSavingCatalog(true);
    try {
      await api.createInstanceType({
        name: newTypeName.trim(),
        display_name: newTypeDisplay.trim(),
        cpu_limit: Number(newTypeCpu),
        memory_limit_mb: Number(newTypeMem),
        hourly_rate_usd: Number(newTypeRate),
        description: newTypeDesc.trim(),
        sort_order: (catalog?.instance_types.length ?? 0) + 1,
      });
      onNotify("success", `Added instance type "${newTypeName.trim()}" to live catalog.`);
      setTypeModalOpen(false);
      setNewTypeName("");
      setNewTypeDisplay("");
      setNewTypeDesc("");
      await onRefreshCatalog();
    } catch (err) {
      setCatalogError(err instanceof ApiError ? err.message : "Failed to create instance type.");
    } finally {
      setSavingCatalog(false);
    }
  }

  async function handleCreateImage() {
    setCatalogError(null);
    setSavingCatalog(true);
    try {
      await api.createContainerImage({
        image_uri: newImgUri.trim(),
        display_name: newImgName.trim(),
        description: newImgDesc.trim(),
        default_command: newImgCmd.trim() || null,
        is_default: false,
      });
      onNotify("success", `Registered AMI "${newImgUri.trim()}" in live catalog.`);
      setImageModalOpen(false);
      setNewImgUri("");
      setNewImgName("");
      setNewImgCmd("");
      setNewImgDesc("");
      await onRefreshCatalog();
    } catch (err) {
      setCatalogError(err instanceof ApiError ? err.message : "Failed to register AMI.");
    } finally {
      setSavingCatalog(false);
    }
  }

  async function handleCreateRegion() {
    setCatalogError(null);
    setSavingCatalog(true);
    try {
      await api.createRegion({
        code: newRegCode.trim(),
        name: newRegName.trim(),
        availability_zone: newRegAz.trim(),
        endpoint_suffix: newRegSuffix.trim() || defaults?.instance_domain_suffix || "localhost",
        is_default: false,
      });
      onNotify("success", `Registered region "${newRegCode.trim()}".`);
      setRegionModalOpen(false);
      setNewRegCode("");
      setNewRegName("");
      setNewRegAz("");
      setNewRegSuffix("");
      await onRefreshCatalog();
    } catch (err) {
      setCatalogError(err instanceof ApiError ? err.message : "Failed to create region.");
    } finally {
      setSavingCatalog(false);
    }
  }

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="IAM identity, applied service quotas, and dynamic control-plane catalog management."
        actions={
          <Button
            iconName="refresh"
            onClick={() => void Promise.all([onRefresh(), onRefreshCatalog(), loadAdminUsers()])}
          >
            Refresh
          </Button>
        }
      >
        IAM, Quotas &amp; Service Catalog
      </Header>

      <Tabs
        tabs={[
          {
            id: "identity",
            label: "My Identity & Quotas",
            content: (
              <SpaceBetween size="l">
                <Container header={<Header variant="h2">Account Identity &amp; Policies</Header>}>
                  <KeyValuePairs
                    columns={3}
                    items={[
                      {
                        label: "User ID",
                        value: (
                          <CopyToClipboard
                            variant="inline"
                            copyButtonText="Copy User ID"
                            copySuccessText="Copied"
                            copyErrorText="Failed"
                            textToCopy={user.id}
                          />
                        ),
                      },
                      { label: "Email", value: user.email },
                      {
                        label: "IAM Role",
                        value: (
                          <Badge color={isAdmin ? "red" : "blue"}>{user.role.toUpperCase()}</Badge>
                        ),
                      },
                      {
                        label: "Account Status",
                        value: user.is_active ? (
                          <StatusIndicator type="success">Active</StatusIndicator>
                        ) : (
                          <StatusIndicator type="stopped">Disabled</StatusIndicator>
                        ),
                      },
                      {
                        label: "Token Expiry Policy",
                        value: defaults
                          ? `${defaults.access_token_expire_minutes}m access / ${defaults.refresh_token_expire_days}d refresh`
                          : "-",
                      },
                      {
                        label: "Tenant Network & Bucket",
                        value: (
                          <code>
                            {defaults?.docker_network_prefix ?? "net"}-{user.id.slice(0, 8)}... /{" "}
                            {defaults?.minio_bucket_prefix ?? "s3"}-{user.id.slice(0, 8)}...
                          </code>
                        ),
                      },
                    ]}
                  />
                </Container>

                <Container header={<Header variant="h2">Applied Service Quotas</Header>}>
                  <SpaceBetween size="l">
                    <ProgressBar
                      value={instancePct}
                      label="EC2 Active Compute Instances"
                      additionalInfo={
                        quota
                          ? `${quota.active_instances} of ${quota.max_instances} instances`
                          : "-"
                      }
                    />
                    <ProgressBar
                      value={storagePct}
                      label="S3 Object Storage Capacity"
                      additionalInfo={
                        quota
                          ? `${formatBytes(quota.used_storage_bytes)} of ${quota.max_storage_mb} MB`
                          : "-"
                      }
                    />
                  </SpaceBetween>
                </Container>
              </SpaceBetween>
            ),
          },
          {
            id: "access-keys",
            label: `Programmatic Access Keys (${accessKeys.length})`,
            content: (
              <SpaceBetween size="l">
                {createdKey && (
                  <Alert
                    type="success"
                    dismissible
                    onDismiss={() => setCreatedKey(null)}
                    header="Save your Secret Access Key now — it will not be shown again"
                  >
                    <SpaceBetween size="s">
                      <KeyValuePairs
                        columns={2}
                        items={[
                          {
                            label: "Access Key ID",
                            value: (
                              <CopyToClipboard
                                variant="inline"
                                copyButtonText="Copy ID"
                                copySuccessText="Copied"
                                copyErrorText="Failed"
                                textToCopy={createdKey.access_key_id}
                              />
                            ),
                          },
                          {
                            label: "Secret Access Key",
                            value: (
                              <CopyToClipboard
                                variant="inline"
                                copyButtonText="Copy Secret"
                                copySuccessText="Copied"
                                copyErrorText="Failed"
                                textToCopy={createdKey.secret_access_key}
                              />
                            ),
                          },
                        ]}
                      />
                      <Box variant="small">
                        Use with curl:{" "}
                        <code>
                          {`curl -H "X-API-Key: ${createdKey.access_key_id}:${createdKey.secret_access_key}" ${window.location.origin}/auth/me`}
                        </code>
                      </Box>
                    </SpaceBetween>
                  </Alert>
                )}

                <Table
                  loading={loadingKeys}
                  items={accessKeys}
                  trackBy="id"
                  header={
                    <Header
                      counter={`(${accessKeys.length})`}
                      description="Use X-API-Key: <access_key_id>:<secret_access_key> for CLI/CI scripts."
                      actions={
                        <SpaceBetween direction="horizontal" size="xs">
                          <Button iconName="refresh" onClick={() => void loadAccessKeys()}>
                            Refresh
                          </Button>
                          <Button variant="primary" onClick={() => setKeyModalOpen(true)}>
                            Create access key
                          </Button>
                        </SpaceBetween>
                      }
                    >
                      IAM Access Keys
                    </Header>
                  }
                  empty={<Box textAlign="center">No programmatic access keys created yet.</Box>}
                  columnDefinitions={[
                    {
                      id: "id",
                      header: "Access Key ID",
                      cell: (k) => <code>{k.access_key_id}</code>,
                    },
                    { id: "desc", header: "Description", cell: (k) => k.description },
                    {
                      id: "status",
                      header: "Status",
                      cell: (k) => (
                        <StatusIndicator type={k.is_active ? "success" : "stopped"}>
                          {k.is_active ? "Active" : "Inactive"}
                        </StatusIndicator>
                      ),
                    },
                    {
                      id: "lastUsed",
                      header: "Last Used",
                      cell: (k) => formatDateTime(k.last_used_at),
                    },
                    {
                      id: "created",
                      header: "Created",
                      cell: (k) => formatDateTime(k.created_at),
                    },
                    {
                      id: "actions",
                      header: "Actions",
                      cell: (k) => (
                        <Button
                          variant="inline-link"
                          onClick={() => void handleDeleteAccessKey(k.id)}
                        >
                          Revoke
                        </Button>
                      ),
                    },
                  ]}
                />

                <Modal
                  visible={keyModalOpen}
                  onDismiss={() => setKeyModalOpen(false)}
                  header="Create IAM Access Key"
                  footer={
                    <Box float="right">
                      <SpaceBetween direction="horizontal" size="xs">
                        <Button variant="link" onClick={() => setKeyModalOpen(false)}>
                          Cancel
                        </Button>
                        <Button
                          variant="primary"
                          loading={creatingKey}
                          onClick={async () => {
                            await handleCreateAccessKey();
                            setKeyModalOpen(false);
                          }}
                        >
                          Create key
                        </Button>
                      </SpaceBetween>
                    </Box>
                  }
                >
                  <FormField label="Description">
                    <Input
                      value={keyDescription}
                      onChange={({ detail }) => setKeyDescription(detail.value)}
                      placeholder="github-actions-deploy"
                    />
                  </FormField>
                </Modal>
              </SpaceBetween>
            ),
          },
          ...(isAdmin
            ? [
                {
                  id: "users",
                  label: `IAM Users Directory (${users.length})`,
                  content: (
                    <Table
                      header={
                        <Header
                          variant="h2"
                          counter={`(${users.length})`}
                          actions={
                            <Button
                              disabled={!selectedUser}
                              variant="primary"
                              onClick={() => selectedUser && openEditUserModal(selectedUser)}
                            >
                              Edit Role &amp; Quotas
                            </Button>
                          }
                        >
                          Platform IAM Users
                        </Header>
                      }
                      selectionType="single"
                      selectedItems={selectedUser ? [selectedUser] : []}
                      onSelectionChange={({ detail }) =>
                        setSelectedUser(detail.selectedItems[0] ?? null)
                      }
                      loading={loadingUsers}
                      items={users}
                      columnDefinitions={[
                        { id: "email", header: "Email", cell: (u) => <strong>{u.email}</strong> },
                        {
                          id: "role",
                          header: "Role",
                          cell: (u) => (
                            <Badge color={u.role === "admin" ? "red" : "blue"}>{u.role}</Badge>
                          ),
                        },
                        {
                          id: "quotas",
                          header: "Quotas",
                          cell: (u) => `${u.max_instances} VMs / ${u.max_storage_mb} MB`,
                        },
                        {
                          id: "created",
                          header: "Created",
                          cell: (u) => formatDateTime(u.created_at),
                        },
                      ]}
                    />
                  ),
                },
                {
                  id: "catalog",
                  label: "Admin Service Catalog",
                  content: (
                    <SpaceBetween size="l">
                      <Table
                        header={
                          <Header
                            variant="h2"
                            actions={
                              <Button variant="primary" onClick={() => setTypeModalOpen(true)}>
                                Add Instance Type
                              </Button>
                            }
                          >
                            EC2 Instance Types
                          </Header>
                        }
                        items={catalog?.instance_types ?? []}
                        columnDefinitions={[
                          { id: "name", header: "Type", cell: (t) => <code>{t.name}</code> },
                          { id: "display", header: "Display Name", cell: (t) => t.display_name },
                          {
                            id: "specs",
                            header: "Specs",
                            cell: (t) => `${t.cpu_limit} vCPU / ${t.memory_limit_mb} MB`,
                          },
                          {
                            id: "rate",
                            header: "Rate",
                            cell: (t) => `$${t.hourly_rate_usd.toFixed(2)}/hr`,
                          },
                        ]}
                      />

                      <Table
                        wrapLines
                        header={
                          <Header
                            variant="h2"
                            actions={
                              <Button onClick={() => setImageModalOpen(true)}>Register AMI</Button>
                            }
                          >
                            Vetted AMIs (Container Images)
                          </Header>
                        }
                        items={catalog?.images ?? []}
                        columnDefinitions={[
                          { id: "name", header: "Name", cell: (i) => i.display_name },
                          { id: "uri", header: "Image URI", cell: (i) => <code>{i.image_uri}</code> },
                          {
                            id: "cmd",
                            header: "Command",
                            cell: (i) => <code>{i.default_command || "default"}</code>,
                          },
                          {
                            id: "actions",
                            header: "Actions",
                            width: 130,
                            minWidth: 130,
                            cell: (i) => (
                              <span className="aws-nowrap-btn">
                                <Button
                                  variant="inline-link"
                                  onClick={async () => {
                                    await api.deactivateContainerImage(i.id);
                                    onNotify("success", `Deactivated AMI ${i.image_uri}.`);
                                    await onRefreshCatalog();
                                  }}
                                >
                                  Deactivate
                                </Button>
                              </span>
                            ),
                          },
                        ]}
                      />

                      <Table
                        header={
                          <Header
                            variant="h2"
                            actions={
                              <Button onClick={() => setRegionModalOpen(true)}>Add Region</Button>
                            }
                          >
                            Cloud Regions
                          </Header>
                        }
                        items={catalog?.regions ?? []}
                        columnDefinitions={[
                          { id: "code", header: "Code", cell: (r) => <code>{r.code}</code> },
                          { id: "name", header: "Name", cell: (r) => r.name },
                          { id: "az", header: "AZ", cell: (r) => r.availability_zone },
                          { id: "suffix", header: "Domain Suffix", cell: (r) => r.endpoint_suffix },
                        ]}
                      />
                    </SpaceBetween>
                  ),
                },
              ]
            : []),
        ]}
      />

      {/* Admin Edit User Quota & Role Modal */}
      <Modal
        visible={quotaModalOpen}
        onDismiss={() => setQuotaModalOpen(false)}
        header={`Manage IAM User: ${selectedUser?.email}`}
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setQuotaModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" loading={savingUser} onClick={handleSaveUserChanges}>
                Save Changes
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          {userModalError && <Alert type="error">{userModalError}</Alert>}
          <FormField label="IAM Role">
            <Select
              selectedOption={{ label: editRole.toUpperCase(), value: editRole }}
              onChange={({ detail }) =>
                setEditRole((detail.selectedOption.value as "user" | "admin") || "user")
              }
              options={[
                { label: "USER", value: "user" },
                { label: "ADMIN", value: "admin" },
              ]}
            />
          </FormField>
          <FormField label="Max Compute Instances">
            <Input
              type="number"
              value={editMaxInst}
              onChange={({ detail }) => setEditMaxInst(detail.value)}
            />
          </FormField>
          <FormField label="Max S3 Storage (MB)">
            <Input
              type="number"
              value={editMaxStorage}
              onChange={({ detail }) => setEditMaxStorage(detail.value)}
            />
          </FormField>
        </SpaceBetween>
      </Modal>

      {/* Admin Create Instance Type Modal */}
      <Modal
        visible={typeModalOpen}
        onDismiss={() => setTypeModalOpen(false)}
        header="Add EC2 Instance Type"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setTypeModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" loading={savingCatalog} onClick={handleCreateType}>
                Create Instance Type
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          {catalogError && <Alert type="error">{catalogError}</Alert>}
          <FormField label="Type Key (e.g. xlarge)">
            <Input value={newTypeName} onChange={({ detail }) => setNewTypeName(detail.value)} />
          </FormField>
          <FormField label="Display Name (e.g. mc.xlarge)">
            <Input
              value={newTypeDisplay}
              onChange={({ detail }) => setNewTypeDisplay(detail.value)}
            />
          </FormField>
          <FormField label="vCPU Limit">
            <Input
              type="number"
              value={newTypeCpu}
              onChange={({ detail }) => setNewTypeCpu(detail.value)}
            />
          </FormField>
          <FormField label="Memory Limit (MB)">
            <Input
              type="number"
              value={newTypeMem}
              onChange={({ detail }) => setNewTypeMem(detail.value)}
            />
          </FormField>
          <FormField label="Hourly Rate (USD)">
            <Input
              type="number"
              value={newTypeRate}
              onChange={({ detail }) => setNewTypeRate(detail.value)}
            />
          </FormField>
          <FormField label="Description">
            <Input value={newTypeDesc} onChange={({ detail }) => setNewTypeDesc(detail.value)} />
          </FormField>
        </SpaceBetween>
      </Modal>

      {/* Admin Register AMI Modal */}
      <Modal
        visible={imageModalOpen}
        onDismiss={() => setImageModalOpen(false)}
        header="Register Vetted Container AMI"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setImageModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" loading={savingCatalog} onClick={handleCreateImage}>
                Register AMI
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          {catalogError && <Alert type="error">{catalogError}</Alert>}
          <FormField label="Docker Image URI">
            <Input
              value={newImgUri}
              onChange={({ detail }) => setNewImgUri(detail.value)}
              placeholder="busybox:latest"
            />
          </FormField>
          <FormField label="Display Name">
            <Input value={newImgName} onChange={({ detail }) => setNewImgName(detail.value)} />
          </FormField>
          <FormField label="Default Command (optional)">
            <Input
              value={newImgCmd}
              onChange={({ detail }) => setNewImgCmd(detail.value)}
              placeholder="sleep infinity"
            />
          </FormField>
          <FormField label="Description">
            <Input value={newImgDesc} onChange={({ detail }) => setNewImgDesc(detail.value)} />
          </FormField>
        </SpaceBetween>
      </Modal>

      {/* Admin Add Region Modal */}
      <Modal
        visible={regionModalOpen}
        onDismiss={() => setRegionModalOpen(false)}
        header="Add Cloud Region"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setRegionModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" loading={savingCatalog} onClick={handleCreateRegion}>
                Create Region
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          {catalogError && <Alert type="error">{catalogError}</Alert>}
          <FormField label="Region Code (e.g. eu-west-1)">
            <Input value={newRegCode} onChange={({ detail }) => setNewRegCode(detail.value)} />
          </FormField>
          <FormField label="Region Name">
            <Input value={newRegName} onChange={({ detail }) => setNewRegName(detail.value)} />
          </FormField>
          <FormField label="Availability Zone">
            <Input value={newRegAz} onChange={({ detail }) => setNewRegAz(detail.value)} />
          </FormField>
          <FormField label="Proxy Domain Suffix">
            <Input
              value={newRegSuffix}
              onChange={({ detail }) => setNewRegSuffix(detail.value)}
              placeholder={defaults?.instance_domain_suffix || "localhost"}
            />
          </FormField>
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}
