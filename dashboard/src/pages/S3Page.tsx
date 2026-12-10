import { useMemo, useState } from "react";
import Alert from "@cloudscape-design/components/alert";
import Box from "@cloudscape-design/components/box";
import BreadcrumbGroup from "@cloudscape-design/components/breadcrumb-group";
import Button from "@cloudscape-design/components/button";
import CopyToClipboard from "@cloudscape-design/components/copy-to-clipboard";
import FileUpload from "@cloudscape-design/components/file-upload";
import FormField from "@cloudscape-design/components/form-field";
import Header from "@cloudscape-design/components/header";
import Icon from "@cloudscape-design/components/icon";
import Input from "@cloudscape-design/components/input";
import KeyValuePairs from "@cloudscape-design/components/key-value-pairs";
import Link from "@cloudscape-design/components/link";
import Modal from "@cloudscape-design/components/modal";
import ProgressBar from "@cloudscape-design/components/progress-bar";
import SpaceBetween from "@cloudscape-design/components/space-between";
import SplitPanel from "@cloudscape-design/components/split-panel";
import Table from "@cloudscape-design/components/table";
import Tabs from "@cloudscape-design/components/tabs";
import TextFilter from "@cloudscape-design/components/text-filter";

import {
  ApiError,
  PresignedUrlResponse,
  S3BackupItem,
  StorageListResponse,
  StorageObjectInfo,
  api,
  formatBytes,
  formatDateTime,
} from "../api/client";

interface S3RowItem {
  id: string;
  name: string;
  isFolder: boolean;
  fullKey: string;
  sizeBytes: number;
  lastModified: string | null;
  etag: string | null;
  raw?: StorageObjectInfo;
}

interface S3PageProps {
  storageData: StorageListResponse | null;
  loading: boolean;
  onRefresh: () => Promise<void>;
  onSelectObject: (obj: StorageObjectInfo | null) => void;
  onNotify: (type: "success" | "error" | "info", content: string) => void;
}

export function S3Page({
  storageData,
  loading,
  onRefresh,
  onSelectObject,
  onNotify,
}: S3PageProps) {
  const [prefix, setPrefix] = useState("");
  const [filterText, setFilterText] = useState("");
  const [selectedItems, setSelectedItems] = useState<S3RowItem[]>([]);
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [uploadFiles, setUploadFiles] = useState<File[]>([]);
  const [customKey, setCustomKey] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [deletePhrase, setDeletePhrase] = useState("");
  const [deleting, setDeleting] = useState(false);

  const [presignModalOpen, setPresignModalOpen] = useState(false);
  const [presigned, setPresigned] = useState<PresignedUrlResponse | null>(null);
  const [backups, setBackups] = useState<S3BackupItem[]>([]);
  const [backupModalOpen, setBackupModalOpen] = useState(false);
  const [backupName, setBackupName] = useState("");
  const [creatingBackup, setCreatingBackup] = useState(false);

  const objects = useMemo(() => storageData?.items ?? [], [storageData]);

  // Group objects under the active `/` prefix into folders and files (AWS S3 Console style).
  const rows = useMemo<S3RowItem[]>(() => {
    const folders = new Set<string>();
    const files: S3RowItem[] = [];
    for (const obj of objects) {
      if (!obj.key.startsWith(prefix)) continue;
      const rest = obj.key.slice(prefix.length);
      const slashIdx = rest.indexOf("/");
      if (slashIdx >= 0) {
        folders.add(rest.slice(0, slashIdx + 1));
      } else if (rest.length > 0) {
        files.push({
          id: obj.key,
          name: rest,
          isFolder: false,
          fullKey: obj.key,
          sizeBytes: obj.size_bytes,
          lastModified: obj.last_modified,
          etag: obj.etag,
          raw: obj,
        });
      }
    }
    const folderRows: S3RowItem[] = Array.from(folders)
      .sort()
      .map((folderName) => ({
        id: `folder:${prefix}${folderName}`,
        name: folderName,
        isFolder: true,
        fullKey: `${prefix}${folderName}`,
        sizeBytes: 0,
        lastModified: null,
        etag: null,
      }));
    return [...folderRows, ...files].filter((r) =>
      r.name.toLowerCase().includes(filterText.trim().toLowerCase())
    );
  }, [objects, prefix, filterText]);

  const selectedFiles = selectedItems.filter((item) => !item.isFolder);
  const usedBytes = storageData?.used_bytes ?? 0;
  const maxMb = storageData?.max_storage_mb ?? 0;
  const pct = maxMb > 0 ? Math.min(100, Math.round((usedBytes / (maxMb * 1024 * 1024)) * 100)) : 0;

  const prefixBreadcrumbs = useMemo(() => {
    const parts = prefix.split("/").filter(Boolean);
    const items = [{ text: storageData?.bucket_name || "bucket", href: "" }];
    let acc = "";
    for (const part of parts) {
      acc += `${part}/`;
      items.push({ text: part, href: acc });
    }
    return items;
  }, [prefix, storageData?.bucket_name]);

  async function handleUpload() {
    if (uploadFiles.length === 0) {
      setUploadError("Select a file to upload.");
      return;
    }
    setUploadError(null);
    setUploading(true);
    try {
      const targetKey = customKey.trim() || `${prefix}${uploadFiles[0].name}`;
      const uploaded = await api.uploadObject(uploadFiles[0], targetKey);
      onNotify("success", `Uploaded "${uploaded.key}" (${formatBytes(uploaded.size_bytes)}) to S3.`);
      setUploadModalOpen(false);
      setUploadFiles([]);
      setCustomKey("");
      await onRefresh();
    } catch (err) {
      setUploadError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleDownload(key: string) {
    try {
      const blob = await api.downloadObject(key);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = key.split("/").pop() || "object";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      onNotify("error", err instanceof ApiError ? err.message : "Failed to download object.");
    }
  }

  async function handleConfirmDelete() {
    if (selectedFiles.length === 0) return;
    setDeleting(true);
    try {
      await Promise.all(selectedFiles.map((f) => api.deleteObject(f.fullKey)));
      onNotify("success", `Permanently deleted ${selectedFiles.length} object(s) from S3.`);
      setSelectedItems([]);
      onSelectObject(null);
      setDeleteModalOpen(false);
      setDeletePhrase("");
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof ApiError ? err.message : "Failed to delete object(s).");
    } finally {
      setDeleting(false);
    }
  }

  async function handleEnsureBucket() {
    try {
      const res = await api.createBucket();
      onNotify(
        "info",
        res.created
          ? `Provisioned isolated S3 bucket "${res.bucket_name}".`
          : `Bucket "${res.bucket_name}" is active.`
      );
      await onRefresh();
    } catch (err) {
      onNotify("error", err instanceof ApiError ? err.message : "Bucket verification failed.");
    }
  }

  async function handlePresign(key: string) {
    try {
      const res = await api.presignObject(key, 3600);
      setPresigned(res);
      setPresignModalOpen(true);
    } catch (err) {
      onNotify("error", err instanceof ApiError ? err.message : "Failed to generate presigned URL.");
    }
  }

  async function handleLoadBackups() {
    try {
      const rows = await api.listStorageBackups();
      setBackups(rows);
    } catch {
      // ignore
    }
  }

  async function handleCreateBackup() {
    if (!backupName.trim()) return;
    setCreatingBackup(true);
    try {
      await api.createStorageBackup(backupName.trim());
      setBackupModalOpen(false);
      setBackupName("");
      onNotify("success", `Recorded S3 bucket backup "${backupName.trim()}".`);
      await handleLoadBackups();
    } catch (err) {
      onNotify("error", err instanceof ApiError ? err.message : "Failed to create backup.");
    } finally {
      setCreatingBackup(false);
    }
  }

  return (
    <Tabs
      onChange={({ detail }) => {
        if (detail.activeTabId === "backups") void handleLoadBackups();
      }}
      tabs={[
        {
          id: "objects",
          label: `Objects (${objects.length})`,
          content: (
            <SpaceBetween size="l">
              <Table
                header={
                  <Header
                    variant="h1"
                    counter={`(${objects.length})`}
                    description={`Per-user isolated MinIO S3 bucket: ${storageData?.bucket_name || "loading..."}`}
                    actions={
                      <SpaceBetween direction="horizontal" size="xs">
                        <Button iconName="refresh" loading={loading} onClick={onRefresh}>
                          Refresh
                        </Button>
                        <Button onClick={handleEnsureBucket}>Verify Bucket</Button>
                        <Button
                          disabled={selectedFiles.length !== 1}
                          onClick={() => void handlePresign(selectedFiles[0].fullKey)}
                        >
                          Presigned URL
                        </Button>
                        <Button
                          disabled={selectedFiles.length !== 1}
                          onClick={() => void handleDownload(selectedFiles[0].fullKey)}
                        >
                          Download
                        </Button>
                <Button
                  disabled={selectedFiles.length === 0}
                  onClick={() => {
                    setDeletePhrase("");
                    setDeleteModalOpen(true);
                  }}
                >
                  Delete
                </Button>
                <Button
                  variant="primary"
                  onClick={() => {
                    setCustomKey(prefix);
                    setUploadError(null);
                    setUploadModalOpen(true);
                  }}
                >
                  Upload
                </Button>
              </SpaceBetween>
            }
          >
            S3 Bucket Objects
          </Header>
        }
        selectionType="multi"
        selectedItems={selectedItems}
        onSelectionChange={({ detail }) => {
          setSelectedItems(detail.selectedItems);
          const firstFile = detail.selectedItems.find((i) => !i.isFolder);
          onSelectObject(firstFile?.raw ?? null);
        }}
        items={rows}
        loading={loading}
        loadingText="Loading bucket objects..."
        filter={
          <SpaceBetween size="m">
            <ProgressBar
              value={pct}
              label="Bucket quota utilization"
              additionalInfo={
                storageData ? `${formatBytes(usedBytes)} / ${maxMb} MB` : "Loading quota..."
              }
            />
            {prefix && (
              <BreadcrumbGroup
                items={prefixBreadcrumbs}
                onFollow={(e) => {
                  e.preventDefault();
                  setPrefix(e.detail.href);
                  setSelectedItems([]);
                }}
              />
            )}
            <TextFilter
              filteringPlaceholder="Find objects or prefixes"
              filteringText={filterText}
              onChange={({ detail }) => setFilterText(detail.filteringText)}
            />
          </SpaceBetween>
        }
        empty={
          <Box textAlign="center" color="inherit">
            <SpaceBetween size="xs">
              <b>No objects in this prefix</b>
              <Box variant="p" color="inherit">
                Upload files to your isolated MinIO bucket.
              </Box>
              <Button variant="primary" onClick={() => setUploadModalOpen(true)}>
                Upload object
              </Button>
            </SpaceBetween>
          </Box>
        }
        columnDefinitions={[
          {
            id: "name",
            header: "Name",
            cell: (item) =>
              item.isFolder ? (
                <Link
                  onFollow={(e) => {
                    e.preventDefault();
                    setPrefix(item.fullKey);
                    setSelectedItems([]);
                  }}
                >
                  <span style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem" }}>
                    <Icon name="folder" />
                    {item.name}
                  </span>
                </Link>
              ) : (
                <span style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem" }}>
                  <Icon name="file" />
                  <strong>{item.name}</strong>
                </span>
              ),
          },
          {
            id: "type",
            header: "Type",
            cell: (item) => (item.isFolder ? "Folder" : "Object"),
          },
          {
            id: "size",
            header: "Size",
            cell: (item) => (item.isFolder ? "-" : formatBytes(item.sizeBytes)),
          },
          {
            id: "last_modified",
            header: "Last modified",
            cell: (item) => formatDateTime(item.lastModified),
          },
          {
            id: "actions",
            header: "Actions",
            cell: (item) =>
              item.isFolder ? null : (
                <Button variant="inline-link" onClick={() => void handleDownload(item.fullKey)}>
                  Download
                </Button>
              ),
          },
        ]}
      />

      <Modal
        visible={uploadModalOpen}
        onDismiss={() => setUploadModalOpen(false)}
        header="Upload object to S3"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setUploadModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" loading={uploading} onClick={handleUpload}>
                Upload
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          {uploadError && <Alert type="error">{uploadError}</Alert>}
          <FormField label="Select file">
            <FileUpload
              value={uploadFiles}
              onChange={({ detail }) => {
                setUploadFiles(detail.value);
                if (detail.value[0] && (!customKey || customKey === prefix)) {
                  setCustomKey(`${prefix}${detail.value[0].name}`);
                }
              }}
              i18nStrings={{
                uploadButtonText: (multiple) => (multiple ? "Choose files" : "Choose file"),
                dropzoneText: (multiple) =>
                  multiple ? "Drop files to upload" : "Drop file to upload",
                removeFileAriaLabel: (idx) => `Remove file ${idx + 1}`,
                errorIconAriaLabel: "Error",
              }}
              showFileSize
              showFileLastModified
            />
          </FormField>
          <FormField
            label="Object key"
            description="Supports folder prefixes (e.g. logs/2026/app.log)."
          >
            <Input
              value={customKey}
              onChange={({ detail }) => setCustomKey(detail.value)}
              placeholder="folder/my-object.txt"
            />
          </FormField>
        </SpaceBetween>
      </Modal>

      <Modal
        visible={deleteModalOpen}
        onDismiss={() => setDeleteModalOpen(false)}
        header={`Delete ${selectedFiles.length} S3 object(s)?`}
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setDeleteModalOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                disabled={deletePhrase.trim().toLowerCase() !== "permanently delete"}
                loading={deleting}
                onClick={handleConfirmDelete}
              >
                Delete objects
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          <Alert type="warning">
            Deleting objects from bucket <code>{storageData?.bucket_name}</code> is permanent:
            <ul style={{ margin: "0.4rem 0 0", paddingLeft: "1.2rem" }}>
              {selectedFiles.map((f) => (
                <li key={f.fullKey}>
                  <code>{f.fullKey}</code> ({formatBytes(f.sizeBytes)})
                </li>
              ))}
            </ul>
          </Alert>
          <FormField label='Type "permanently delete" to confirm'>
            <Input
              value={deletePhrase}
              onChange={({ detail }) => setDeletePhrase(detail.value)}
              placeholder="permanently delete"
            />
          </FormField>
        </SpaceBetween>
      </Modal>

      <Modal
        visible={presignModalOpen}
        onDismiss={() => setPresignModalOpen(false)}
        header="Presigned S3 Download URL"
        footer={
          <Box float="right">
            <Button variant="primary" onClick={() => setPresignModalOpen(false)}>
              Done
            </Button>
          </Box>
        }
      >
        {presigned && (
          <SpaceBetween size="m">
            <Box>
              Temporary signed URL for <code>{presigned.key}</code> (expires in{" "}
              {presigned.expires_in_seconds}s):
            </Box>
            <CopyToClipboard
              copyButtonText="Copy Presigned URL"
              copySuccessText="Copied"
              copyErrorText="Failed"
              textToCopy={presigned.url}
            />
            <code style={{ wordBreak: "break-all", fontSize: 12 }}>{presigned.url}</code>
          </SpaceBetween>
        )}
      </Modal>

      <Modal
        visible={backupModalOpen}
        onDismiss={() => setBackupModalOpen(false)}
        header="Create S3 Point-in-Time Backup"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setBackupModalOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                loading={creatingBackup}
                disabled={!backupName.trim()}
                onClick={() => void handleCreateBackup()}
              >
                Create backup
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <FormField label="Backup Label">
          <Input
            value={backupName}
            onChange={({ detail }) => setBackupName(detail.value)}
            placeholder="daily-bucket-checkpoint"
          />
        </FormField>
      </Modal>
    </SpaceBetween>
          ),
        },
        {
          id: "backups",
          label: `Backups (${backups.length})`,
          content: (
            <Table
              items={backups}
              trackBy="id"
              header={
                <Header
                  counter={`(${backups.length})`}
                  actions={
                    <SpaceBetween direction="horizontal" size="xs">
                      <Button iconName="refresh" onClick={() => void handleLoadBackups()}>
                        Refresh
                      </Button>
                      <Button
                        variant="primary"
                        onClick={() => {
                          setBackupName(`backup-${new Date().toISOString().slice(0, 10)}`);
                          setBackupModalOpen(true);
                        }}
                      >
                        Create backup
                      </Button>
                    </SpaceBetween>
                  }
                >
                  Point-in-Time Bucket Backups
                </Header>
              }
              empty={<Box textAlign="center">No S3 backups recorded yet.</Box>}
              columnDefinitions={[
                { id: "name", header: "Backup Name", cell: (b) => b.name, isRowHeader: true },
                { id: "bucket", header: "Bucket", cell: (b) => <code>{b.bucket_name}</code> },
                { id: "count", header: "Object Count", cell: (b) => b.object_count },
                { id: "size", header: "Total Size", cell: (b) => formatBytes(b.total_bytes) },
                { id: "created", header: "Created", cell: (b) => formatDateTime(b.created_at) },
              ]}
            />
          ),
        },
      ]}
    />
  );
}

export function S3SplitPanel({
  bucketName,
  selectedObject,
}: {
  bucketName: string | undefined;
  selectedObject: StorageObjectInfo | null;
}) {
  if (!selectedObject) {
    return (
      <SplitPanel header="Object properties">
        Select an object row to inspect its S3 key, ETag, size, and timestamp.
      </SplitPanel>
    );
  }
  return (
    <SplitPanel header={`Object: ${selectedObject.key}`}>
      <KeyValuePairs
        columns={3}
        items={[
          {
            label: "Bucket",
            value: bucketName ? (
              <CopyToClipboard
                variant="inline"
                copyButtonText="Copy bucket"
                copySuccessText="Copied"
                copyErrorText="Failed"
                textToCopy={bucketName}
              />
            ) : (
              "-"
            ),
          },
          {
            label: "Object Key",
            value: (
              <CopyToClipboard
                variant="inline"
                copyButtonText="Copy key"
                copySuccessText="Copied"
                copyErrorText="Failed"
                textToCopy={selectedObject.key}
              />
            ),
          },
          { label: "Size", value: formatBytes(selectedObject.size_bytes) },
          { label: "ETag", value: <code>{selectedObject.etag || "-"}</code> },
          { label: "Last Modified", value: formatDateTime(selectedObject.last_modified) },
        ]}
      />
    </SplitPanel>
  );
}
