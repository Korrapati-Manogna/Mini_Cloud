import { useCallback, useEffect, useState } from "react";
import Alert from "@cloudscape-design/components/alert";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import ColumnLayout from "@cloudscape-design/components/column-layout";
import Container from "@cloudscape-design/components/container";
import FormField from "@cloudscape-design/components/form-field";
import Header from "@cloudscape-design/components/header";
import Input from "@cloudscape-design/components/input";
import Modal from "@cloudscape-design/components/modal";
import Select from "@cloudscape-design/components/select";
import SpaceBetween from "@cloudscape-design/components/space-between";
import StatusIndicator from "@cloudscape-design/components/status-indicator";
import Table from "@cloudscape-design/components/table";
import Textarea from "@cloudscape-design/components/textarea";

import { api, formatDateTime, LambdaFunctionItem, LambdaInvocationItem } from "../api/client";
import { AwsServiceIcon } from "../components/AwsIcons";

interface LambdaPageProps {
  onNotify: (type: "success" | "error" | "info", content: string) => void;
}

const DEFAULT_PYTHON_CODE = `def handler(event):
    name = event.get("name", "Mini Cloud")
    return {"message": f"Hello from AWS Lambda, {name}!", "event": event}`;

const DEFAULT_NODE_CODE = `exports.handler = async (event) => {
  return { message: "Hello from Node.js 22 Lambda!", event };
};`;

export function LambdaPage({ onNotify }: LambdaPageProps) {
  const [functions, setFunctions] = useState<LambdaFunctionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedFn, setSelectedFn] = useState<LambdaFunctionItem | null>(null);
  const [invocations, setInvocations] = useState<LambdaInvocationItem[]>([]);
  const [payloadText, setPayloadText] = useState('{\n  "name": "architect"\n}');
  const [invoking, setInvoking] = useState(false);

  const [createOpen, setCreateOpen] = useState(false);
  const [fnName, setFnName] = useState("");
  const [runtime, setRuntime] = useState<"python3.12" | "nodejs22">("python3.12");
  const [code, setCode] = useState(DEFAULT_PYTHON_CODE);
  const [memoryMb, setMemoryMb] = useState("128");
  const [timeoutSec, setTimeoutSec] = useState("10");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const loadFunctions = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listLambdaFunctions();
      setFunctions(data);
      setSelectedFn((prev) => (prev ? data.find((f) => f.id === prev.id) ?? data[0] ?? null : data[0] ?? null));
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to load Lambda functions");
    } finally {
      setLoading(false);
    }
  }, [onNotify]);

  useEffect(() => {
    void loadFunctions();
  }, [loadFunctions]);

  const loadInvocations = useCallback(async (fnId: string) => {
    try {
      const data = await api.listLambdaInvocations(fnId);
      setInvocations(data);
    } catch {
      setInvocations([]);
    }
  }, []);

  useEffect(() => {
    if (selectedFn) {
      void loadInvocations(selectedFn.id);
    } else {
      setInvocations([]);
    }
  }, [selectedFn, loadInvocations]);

  const handleCreate = async () => {
    setFormError(null);
    setSubmitting(true);
    try {
      const created = await api.createLambdaFunction({
        name: fnName.trim(),
        runtime,
        handler: runtime === "python3.12" ? "handler" : "index.handler",
        code,
        memory_mb: Number(memoryMb) || 128,
        timeout_sec: Number(timeoutSec) || 10,
      });
      setCreateOpen(false);
      setFnName("");
      onNotify("success", `Created Lambda function "${created.name}".`);
      await loadFunctions();
      setSelectedFn(created);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to create Lambda function");
    } finally {
      setSubmitting(false);
    }
  };

  const handleInvoke = async () => {
    if (!selectedFn) return;
    let payload: Record<string, unknown> = {};
    try {
      payload = JSON.parse(payloadText || "{}");
    } catch {
      onNotify("error", "Test event payload must be valid JSON.");
      return;
    }
    setInvoking(true);
    try {
      const res = await api.invokeLambdaFunction(selectedFn.id, payload);
      onNotify(
        res.status === "succeeded" ? "success" : "error",
        `Invocation ${res.status} in ${res.duration_ms} ms`
      );
      await loadInvocations(selectedFn.id);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Lambda invocation failed");
    } finally {
      setInvoking(false);
    }
  };

  const handleDelete = async (fn: LambdaFunctionItem) => {
    try {
      await api.deleteLambdaFunction(fn.id);
      if (selectedFn?.id === fn.id) setSelectedFn(null);
      onNotify("info", `Deleted Lambda function "${fn.name}".`);
      await loadFunctions();
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to delete Lambda function");
    }
  };

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Execute isolated Python 3.12 and Node.js 22 functions inside sandboxed worker containers."
        actions={
          <SpaceBetween direction="horizontal" size="xs">
            <Button iconName="refresh" onClick={() => void loadFunctions()} loading={loading}>
              Refresh
            </Button>
            <Button variant="primary" onClick={() => setCreateOpen(true)}>
              Create function
            </Button>
          </SpaceBetween>
        }
      >
        <SpaceBetween direction="horizontal" size="s" alignItems="center">
          <AwsServiceIcon service="lambda" size={36} />
          <span>AWS Lambda — Serverless Functions</span>
        </SpaceBetween>
      </Header>

      <Table
        loading={loading}
        items={functions}
        selectedItems={selectedFn ? [selectedFn] : []}
        onSelectionChange={({ detail }) => setSelectedFn(detail.selectedItems[0] ?? null)}
        selectionType="single"
        trackBy="id"
        header={
          <Header
            counter={`(${functions.length})`}
            actions={
              <Button
                disabled={!selectedFn}
                onClick={() => selectedFn && void handleDelete(selectedFn)}
              >
                Delete function
              </Button>
            }
          >
            Functions
          </Header>
        }
        empty={
          <Box textAlign="center" color="inherit">
            <b>No Lambda functions yet</b>
            <Box padding={{ bottom: "s" }} color="inherit">
              Create a Python 3.12 or Node.js 22 handler and invoke it live inside a network-isolated container.
            </Box>
            <Button variant="primary" onClick={() => setCreateOpen(true)}>
              Create function
            </Button>
          </Box>
        }
        columnDefinitions={[
          { id: "name", header: "Function Name", cell: (f) => f.name, isRowHeader: true },
          { id: "runtime", header: "Runtime", cell: (f) => f.runtime },
          { id: "memory", header: "Memory", cell: (f) => `${f.memory_mb} MB` },
          { id: "timeout", header: "Timeout", cell: (f) => `${f.timeout_sec}s` },
          { id: "created", header: "Created", cell: (f) => formatDateTime(f.created_at) },
        ]}
      />

      {selectedFn && (
        <ColumnLayout columns={2}>
          <Container
            header={
              <Header
                actions={
                  <Button variant="primary" loading={invoking} onClick={() => void handleInvoke()}>
                    Test Invoke
                  </Button>
                }
              >
                Function Code &amp; Test Event ({selectedFn.name})
              </Header>
            }
          >
            <SpaceBetween size="m">
              <FormField label={`Source Code (${selectedFn.runtime})`}>
                <pre
                  style={{
                    margin: 0,
                    padding: 12,
                    borderRadius: 6,
                    background: "#0f141a",
                    color: "#e6edf3",
                    overflowX: "auto",
                    fontSize: 13,
                  }}
                >
                  {selectedFn.code}
                </pre>
              </FormField>
              <FormField label="Test Event Payload (JSON)">
                <Textarea
                  rows={4}
                  value={payloadText}
                  onChange={({ detail }) => setPayloadText(detail.value)}
                />
              </FormField>
            </SpaceBetween>
          </Container>

          <Container header={<Header counter={`(${invocations.length})`}>Execution Output &amp; History</Header>}>
            <Table
              items={invocations}
              trackBy="id"
              variant="embedded"
              empty={<Box color="text-body-secondary">Invoke the function to view container stdout and duration.</Box>}
              columnDefinitions={[
                {
                  id: "status",
                  header: "Result",
                  cell: (inv) => (
                    <StatusIndicator type={inv.status === "succeeded" ? "success" : "error"}>
                      {inv.status}
                    </StatusIndicator>
                  ),
                },
                { id: "duration", header: "Duration", cell: (inv) => `${inv.duration_ms} ms` },
                {
                  id: "output",
                  header: "Output / Error",
                  cell: (inv) => (
                    <code style={{ wordBreak: "break-word" }}>
                      {inv.output || inv.error_message || "-"}
                    </code>
                  ),
                },
                { id: "when", header: "Executed", cell: (inv) => formatDateTime(inv.created_at) },
              ]}
            />
          </Container>
        </ColumnLayout>
      )}

      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        size="large"
        header="Create AWS Lambda Function"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setCreateOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                loading={submitting}
                disabled={!fnName.trim() || !code.trim()}
                onClick={() => void handleCreate()}
              >
                Create function
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          {formError && <Alert type="error">{formError}</Alert>}
          <FormField label="Function Name">
            <Input
              value={fnName}
              onChange={({ detail }) => setFnName(detail.value)}
              placeholder="invoice-pdf-processor"
            />
          </FormField>
          <FormField label="Runtime">
            <Select
              selectedOption={{
                label: runtime === "python3.12" ? "Python 3.12" : "Node.js 22.x",
                value: runtime,
              }}
              onChange={({ detail }) => {
                const next = (detail.selectedOption.value as "python3.12" | "nodejs22") ?? "python3.12";
                setRuntime(next);
                setCode(next === "python3.12" ? DEFAULT_PYTHON_CODE : DEFAULT_NODE_CODE);
              }}
              options={[
                { label: "Python 3.12", value: "python3.12" },
                { label: "Node.js 22.x", value: "nodejs22" },
              ]}
            />
          </FormField>
          <ColumnLayout columns={2}>
            <FormField label="Memory (MB)">
              <Input
                type="number"
                value={memoryMb}
                onChange={({ detail }) => setMemoryMb(detail.value)}
              />
            </FormField>
            <FormField label="Timeout (seconds)">
              <Input
                type="number"
                value={timeoutSec}
                onChange={({ detail }) => setTimeoutSec(detail.value)}
              />
            </FormField>
          </ColumnLayout>
          <FormField label="Handler Source Code">
            <Textarea rows={7} value={code} onChange={({ detail }) => setCode(detail.value)} />
          </FormField>
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}
