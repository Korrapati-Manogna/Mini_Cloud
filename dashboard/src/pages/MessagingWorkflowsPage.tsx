import { useCallback, useEffect, useState } from "react";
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
import Textarea from "@cloudscape-design/components/textarea";
import Toggle from "@cloudscape-design/components/toggle";

import {
  api,
  DynamoRowItem,
  DynamoTableItem,
  EventBridgeRuleItem,
  formatDateTime,
  SnsSubscriptionItem,
  SnsTopicItem,
  SqsMessageItem,
  SqsQueueItem,
  StepExecutionItem,
  StepMachineItem,
} from "../api/client";

type AppEngineKind = "dynamodb" | "sqs" | "sns" | "step-functions" | "eventbridge";

interface Props {
  kind: AppEngineKind;
  onNotify: (type: "success" | "error" | "info", content: string) => void;
}

const DEFAULT_ASL = JSON.stringify(
  {
    StartAt: "ValidateInput",
    States: {
      ValidateInput: { Type: "Pass", Result: { validated: true }, Next: "RouteOrder" },
      RouteOrder: {
        Type: "Choice",
        Choices: [{ Variable: "$.validated", BooleanEquals: true, Next: "Complete" }],
        Default: "Complete",
      },
      Complete: { Type: "Succeed" },
    },
  },
  null,
  2
);

export function MessagingWorkflowsPage({ kind, onNotify }: Props) {
  if (kind === "dynamodb") return <DynamoConsole onNotify={onNotify} />;
  if (kind === "sqs") return <SqsConsole onNotify={onNotify} />;
  if (kind === "sns") return <SnsConsole onNotify={onNotify} />;
  if (kind === "step-functions") return <StepFunctionsConsole onNotify={onNotify} />;
  return <EventBridgeConsole onNotify={onNotify} />;
}

function DynamoConsole({ onNotify }: { onNotify: Props["onNotify"] }) {
  const [tables, setTables] = useState<DynamoTableItem[]>([]);
  const [selectedTable, setSelectedTable] = useState<DynamoTableItem | null>(null);
  const [items, setItems] = useState<DynamoRowItem[]>([]);
  const [pkFilter, setPkFilter] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [tName, setTName] = useState("");
  const [pkName, setPkName] = useState("id");
  const [skName, setSkName] = useState("");
  const [itemOpen, setItemOpen] = useState(false);
  const [itemJson, setItemJson] = useState('{\n  "id": "item-001",\n  "status": "active"\n}');

  const loadTables = useCallback(async () => {
    const data = await api.listDynamoTables();
    setTables(data);
    setSelectedTable((prev) => (prev ? data.find((t) => t.id === prev.id) ?? data[0] ?? null : data[0] ?? null));
  }, []);

  const loadItems = useCallback(async (tableId: string, pk?: string) => {
    const rows = await api.listDynamoItems(tableId, pk);
    setItems(rows);
  }, []);

  useEffect(() => {
    void loadTables();
  }, [loadTables]);

  useEffect(() => {
    if (selectedTable) void loadItems(selectedTable.id, pkFilter || undefined);
    else setItems([]);
  }, [selectedTable, pkFilter, loadItems]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Serverless NoSQL tables with Partition/Sort keys and live JSON item queries backed by PostgreSQL."
        actions={
          <SpaceBetween direction="horizontal" size="xs">
            <Button iconName="refresh" onClick={() => void loadTables()}>Refresh</Button>
            <Button variant="primary" onClick={() => setCreateOpen(true)}>Create table</Button>
          </SpaceBetween>
        }
      >
        Amazon DynamoDB
      </Header>
      <Table
        items={tables}
        selectedItems={selectedTable ? [selectedTable] : []}
        onSelectionChange={({ detail }) => setSelectedTable(detail.selectedItems[0] ?? null)}
        selectionType="single"
        trackBy="id"
        header={
          <Header
            counter={`(${tables.length})`}
            actions={
              <Button
                disabled={!selectedTable}
                onClick={async () => {
                  if (!selectedTable) return;
                  await api.deleteDynamoTable(selectedTable.id);
                  onNotify("info", `Deleted table ${selectedTable.name}`);
                  await loadTables();
                }}
              >
                Delete table
              </Button>
            }
          >
            DynamoDB Tables
          </Header>
        }
        empty={<Box textAlign="center">Create a DynamoDB table to store and query JSON items.</Box>}
        columnDefinitions={[
          { id: "name", header: "Table Name", cell: (t) => t.name, isRowHeader: true },
          { id: "status", header: "Status", cell: (t) => <StatusIndicator type="success">{t.status}</StatusIndicator> },
          { id: "pk", header: "Partition Key", cell: (t) => `${t.partition_key} (${t.partition_key_type})` },
          { id: "sk", header: "Sort Key", cell: (t) => (t.sort_key ? `${t.sort_key} (${t.sort_key_type})` : "-") },
          { id: "arn", header: "ARN", cell: (t) => <CopyToClipboard variant="inline" copyButtonText="ARN" copySuccessText="Copied" copyErrorText="Err" textToCopy={t.arn} /> },
        ]}
      />
      {selectedTable && (
        <Table
          items={items}
          trackBy="id"
          header={
            <Header
              counter={`(${items.length})`}
              actions={
                <SpaceBetween direction="horizontal" size="xs">
                  <Input placeholder={`Filter by ${selectedTable.partition_key}`} value={pkFilter} onChange={({ detail }) => setPkFilter(detail.value)} />
                  <Button
                    variant="primary"
                    onClick={() => {
                      const base: Record<string, string> = { [selectedTable.partition_key]: "key-001", payload: "hello" };
                      if (selectedTable.sort_key) base[selectedTable.sort_key] = "sort-01";
                      setItemJson(JSON.stringify(base, null, 2));
                      setItemOpen(true);
                    }}
                  >
                    Put Item
                  </Button>
                </SpaceBetween>
              }
            >
              Items Explorer ({selectedTable.name})
            </Header>
          }
          empty={<Box textAlign="center">No items in {selectedTable.name} yet.</Box>}
          columnDefinitions={[
            { id: "pk", header: selectedTable.partition_key, cell: (r) => <code>{r.pk_value}</code> },
            { id: "sk", header: selectedTable.sort_key || "SK", cell: (r) => <code>{r.sk_value || "-"}</code> },
            { id: "json", header: "Item JSON", cell: (r) => <code>{JSON.stringify(r.item)}</code> },
            {
              id: "del",
              header: "Actions",
              cell: (r) => (
                <Button variant="inline-link" onClick={async () => { await api.deleteDynamoItem(selectedTable.id, r.id); await loadItems(selectedTable.id); }}>
                  Delete
                </Button>
              ),
            },
          ]}
        />
      )}
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Create DynamoDB Table"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setCreateOpen(false)}>Cancel</Button>
              <Button
                variant="primary"
                disabled={!tName.trim() || !pkName.trim()}
                onClick={async () => {
                  try {
                    await api.createDynamoTable({
                      name: tName.trim(),
                      partition_key: pkName.trim(),
                      partition_key_type: "S",
                      sort_key: skName.trim() || null,
                      sort_key_type: skName.trim() ? "S" : null,
                      billing_mode: "PAY_PER_REQUEST",
                    });
                    setCreateOpen(false);
                    setTName("");
                    onNotify("success", `Created DynamoDB table ${tName}`);
                    await loadTables();
                  } catch (e) {
                    onNotify("error", e instanceof Error ? e.message : "Failed");
                  }
                }}
              >
                Create table
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          <FormField label="Table Name"><Input value={tName} onChange={({ detail }) => setTName(detail.value)} placeholder="orders-table" /></FormField>
          <FormField label="Partition Key"><Input value={pkName} onChange={({ detail }) => setPkName(detail.value)} /></FormField>
          <FormField label="Sort Key (Optional)"><Input value={skName} onChange={({ detail }) => setSkName(detail.value)} /></FormField>
        </SpaceBetween>
      </Modal>
      <Modal
        visible={itemOpen}
        onDismiss={() => setItemOpen(false)}
        header="Put Item (JSON)"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setItemOpen(false)}>Cancel</Button>
              <Button
                variant="primary"
                onClick={async () => {
                  if (!selectedTable) return;
                  try {
                    await api.putDynamoItem(selectedTable.id, JSON.parse(itemJson));
                    setItemOpen(false);
                    onNotify("success", "Item saved to DynamoDB table.");
                    await loadItems(selectedTable.id);
                  } catch (e) {
                    onNotify("error", e instanceof Error ? e.message : "Invalid JSON or key");
                  }
                }}
              >
                Save item
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <FormField label="Item Attributes (JSON)">
          <Textarea rows={6} value={itemJson} onChange={({ detail }) => setItemJson(detail.value)} />
        </FormField>
      </Modal>
    </SpaceBetween>
  );
}

function SqsConsole({ onNotify }: { onNotify: Props["onNotify"] }) {
  const [queues, setQueues] = useState<SqsQueueItem[]>([]);
  const [selectedQ, setSelectedQ] = useState<SqsQueueItem | null>(null);
  const [received, setReceived] = useState<SqsMessageItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [qName, setQName] = useState("");
  const [isFifo, setIsFifo] = useState(false);
  const [msgBody, setMsgBody] = useState('{"event": "order.created"}');

  const loadQueues = useCallback(async () => {
    const data = await api.listSqsQueues();
    setQueues(data);
    setSelectedQ((p) => (p ? data.find((q) => q.id === p.id) ?? data[0] ?? null : data[0] ?? null));
  }, []);

  useEffect(() => {
    void loadQueues();
  }, [loadQueues]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Managed Standard & FIFO message queues with visibility timeouts and dead-letter durability."
        actions={
          <SpaceBetween direction="horizontal" size="xs">
            <Button iconName="refresh" onClick={() => void loadQueues()}>Refresh</Button>
            <Button variant="primary" onClick={() => setCreateOpen(true)}>Create queue</Button>
          </SpaceBetween>
        }
      >
        Amazon SQS
      </Header>
      <Table
        items={queues}
        selectedItems={selectedQ ? [selectedQ] : []}
        onSelectionChange={({ detail }) => setSelectedQ(detail.selectedItems[0] ?? null)}
        selectionType="single"
        trackBy="id"
        header={
          <Header
            counter={`(${queues.length})`}
            actions={
              <SpaceBetween direction="horizontal" size="xs">
                <Button disabled={!selectedQ} onClick={async () => { if (selectedQ) { await api.purgeSqsQueue(selectedQ.id); setReceived([]); await loadQueues(); } }}>Purge</Button>
                <Button disabled={!selectedQ} onClick={async () => { if (selectedQ) { await api.deleteSqsQueue(selectedQ.id); setSelectedQ(null); await loadQueues(); } }}>Delete</Button>
              </SpaceBetween>
            }
          >
            SQS Queues
          </Header>
        }
        empty={<Box textAlign="center">No SQS queues created yet.</Box>}
        columnDefinitions={[
          { id: "name", header: "Queue Name", cell: (q) => q.name, isRowHeader: true },
          { id: "type", header: "Type", cell: (q) => (q.is_fifo ? "FIFO" : "Standard") },
          { id: "count", header: "Messages Available", cell: (q) => q.message_count },
          { id: "url", header: "Queue URL", cell: (q) => <CopyToClipboard variant="inline" copyButtonText="URL" copySuccessText="Copied" copyErrorText="Err" textToCopy={q.url} /> },
        ]}
      />
      {selectedQ && (
        <ColumnLayout columns={2}>
          <Container
            header={
              <Header
                actions={
                  <Button
                    variant="primary"
                    onClick={async () => {
                      await api.sendSqsMessage(selectedQ.id, msgBody);
                      onNotify("success", `Message enqueued onto ${selectedQ.name}`);
                      await loadQueues();
                    }}
                  >
                    Send message
                  </Button>
                }
              >
                Send Message ({selectedQ.name})
              </Header>
            }
          >
            <FormField label="Message Body">
              <Textarea rows={4} value={msgBody} onChange={({ detail }) => setMsgBody(detail.value)} />
            </FormField>
          </Container>
          <Container
            header={
              <Header
                actions={
                  <SpaceBetween direction="horizontal" size="xs">
                    <Button onClick={async () => setReceived(await api.receiveSqsMessages(selectedQ.id, false))}>Poll messages</Button>
                    <Button onClick={async () => { setReceived(await api.receiveSqsMessages(selectedQ.id, true)); await loadQueues(); }}>Consume &amp; Delete</Button>
                  </SpaceBetween>
                }
              >
                Receive Messages ({received.length})
              </Header>
            }
          >
            {received.length === 0 ? (
              <Box color="text-body-secondary">Click Poll messages to read from the queue.</Box>
            ) : (
              <Table
                variant="embedded"
                items={received}
                columnDefinitions={[
                  { id: "id", header: "ID", cell: (m) => <code>{m.id.slice(0, 8)}</code> },
                  { id: "body", header: "Body", cell: (m) => <code>{m.body}</code> },
                  { id: "time", header: "Sent", cell: (m) => formatDateTime(m.created_at) },
                ]}
              />
            )}
          </Container>
        </ColumnLayout>
      )}
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Create SQS Queue"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setCreateOpen(false)}>Cancel</Button>
              <Button
                variant="primary"
                disabled={!qName.trim()}
                onClick={async () => {
                  await api.createSqsQueue({ name: qName.trim(), is_fifo: isFifo, visibility_timeout_sec: 30 });
                  setCreateOpen(false);
                  setQName("");
                  onNotify("success", "Created SQS queue.");
                  await loadQueues();
                }}
              >
                Create queue
              </Button>
            </SpaceBetween>
          </Box>
        }
      >
        <SpaceBetween size="m">
          <FormField label="Queue Name"><Input value={qName} onChange={({ detail }) => setQName(detail.value)} placeholder="orders-events" /></FormField>
          <Toggle checked={isFifo} onChange={({ detail }) => setIsFifo(detail.checked)}>FIFO Queue (auto-appends .fifo)</Toggle>
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}

function SnsConsole({ onNotify }: { onNotify: Props["onNotify"] }) {
  const [topics, setTopics] = useState<SnsTopicItem[]>([]);
  const [selectedTopic, setSelectedTopic] = useState<SnsTopicItem | null>(null);
  const [subs, setSubs] = useState<SnsSubscriptionItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [tName, setTName] = useState("");
  const [protocol, setProtocol] = useState<"sqs" | "lambda" | "http" | "email">("sqs");
  const [endpoint, setEndpoint] = useState("");
  const [subject, setSubject] = useState("Cloud Event");
  const [msg, setMsg] = useState("Deployment completed.");

  const loadTopics = useCallback(async () => {
    const data = await api.listSnsTopics();
    setTopics(data);
    setSelectedTopic((p) => (p ? data.find((t) => t.id === p.id) ?? data[0] ?? null : data[0] ?? null));
  }, []);

  useEffect(() => {
    void loadTopics();
  }, [loadTopics]);

  useEffect(() => {
    if (selectedTopic) void api.listSnsSubscriptions(selectedTopic.id).then(setSubs);
    else setSubs([]);
  }, [selectedTopic]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Pub/Sub messaging fan-out dispatching directly to subscribed SQS queues, Lambda functions, or webhooks."
        actions={<Button variant="primary" onClick={() => setCreateOpen(true)}>Create topic</Button>}
      >
        Amazon SNS
      </Header>
      <Table
        items={topics}
        selectedItems={selectedTopic ? [selectedTopic] : []}
        onSelectionChange={({ detail }) => setSelectedTopic(detail.selectedItems[0] ?? null)}
        selectionType="single"
        trackBy="id"
        header={<Header counter={`(${topics.length})`}>SNS Topics</Header>}
        empty={<Box textAlign="center">No SNS topics created yet.</Box>}
        columnDefinitions={[
          { id: "name", header: "Topic Name", cell: (t) => t.name, isRowHeader: true },
          { id: "arn", header: "ARN", cell: (t) => <CopyToClipboard variant="inline" copyButtonText="ARN" copySuccessText="Copied" copyErrorText="Err" textToCopy={t.arn} /> },
        ]}
      />
      {selectedTopic && (
        <ColumnLayout columns={2}>
          <Container header={<Header counter={`(${subs.length})`}>Subscriptions</Header>}>
            <SpaceBetween size="m">
              <ColumnLayout columns={3}>
                <Select
                  selectedOption={{ label: protocol.toUpperCase(), value: protocol }}
                  onChange={({ detail }) => setProtocol((detail.selectedOption.value as typeof protocol) ?? "sqs")}
                  options={[
                    { label: "SQS Queue", value: "sqs" },
                    { label: "Lambda Function", value: "lambda" },
                    { label: "HTTP Webhook", value: "http" },
                    { label: "Email", value: "email" },
                  ]}
                />
                <Input value={endpoint} onChange={({ detail }) => setEndpoint(detail.value)} placeholder="queue or fn name" />
                <Button
                  disabled={!endpoint.trim()}
                  onClick={async () => {
                    await api.subscribeSnsTopic(selectedTopic.id, { protocol, endpoint: endpoint.trim() });
                    setEndpoint("");
                    setSubs(await api.listSnsSubscriptions(selectedTopic.id));
                    onNotify("success", "Added confirmed SNS subscription.");
                  }}
                >
                  Subscribe
                </Button>
              </ColumnLayout>
              <Table
                variant="embedded"
                items={subs}
                columnDefinitions={[
                  { id: "proto", header: "Protocol", cell: (s) => s.protocol.toUpperCase() },
                  { id: "ep", header: "Endpoint", cell: (s) => s.endpoint },
                  { id: "st", header: "Status", cell: (s) => <StatusIndicator type="success">{s.status}</StatusIndicator> },
                ]}
              />
            </SpaceBetween>
          </Container>
          <Container
            header={
              <Header
                actions={
                  <Button
                    variant="primary"
                    onClick={async () => {
                      const res = await api.publishSnsMessage(selectedTopic.id, subject, msg);
                      onNotify("success", `Published to SNS (${JSON.stringify(res.deliveries)}).`);
                    }}
                  >
                    Publish message
                  </Button>
                }
              >
                Publish Notification
              </Header>
            }
          >
            <SpaceBetween size="s">
              <FormField label="Subject"><Input value={subject} onChange={({ detail }) => setSubject(detail.value)} /></FormField>
              <FormField label="Payload"><Textarea rows={4} value={msg} onChange={({ detail }) => setMsg(detail.value)} /></FormField>
            </SpaceBetween>
          </Container>
        </ColumnLayout>
      )}
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Create SNS Topic"
        footer={
          <Box float="right">
            <Button
              variant="primary"
              disabled={!tName.trim()}
              onClick={async () => {
                await api.createSnsTopic({ name: tName.trim(), display_name: tName.trim(), is_fifo: false });
                setCreateOpen(false);
                setTName("");
                await loadTopics();
              }}
            >
              Create topic
            </Button>
          </Box>
        }
      >
        <FormField label="Topic Name"><Input value={tName} onChange={({ detail }) => setTName(detail.value)} placeholder="system-alerts" /></FormField>
      </Modal>
    </SpaceBetween>
  );
}

function StepFunctionsConsole({ onNotify }: { onNotify: Props["onNotify"] }) {
  const [machines, setMachines] = useState<StepMachineItem[]>([]);
  const [selectedM, setSelectedM] = useState<StepMachineItem | null>(null);
  const [execs, setExecs] = useState<StepExecutionItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [mName, setMName] = useState("");
  const [aslText, setAslText] = useState(DEFAULT_ASL);
  const [inputText, setInputText] = useState('{\n  "orderId": "ord-101"\n}');

  const loadMachines = useCallback(async () => {
    const data = await api.listStepMachines();
    setMachines(data);
    setSelectedM((p) => (p ? data.find((m) => m.id === p.id) ?? data[0] ?? null : data[0] ?? null));
  }, []);

  useEffect(() => {
    void loadMachines();
  }, [loadMachines]);

  useEffect(() => {
    if (selectedM) void api.listStepExecutions(selectedM.id).then(setExecs);
    else setExecs([]);
  }, [selectedM]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Execute Amazon States Language (ASL) Pass, Choice, Task (Lambda), and Succeed workflows with step-by-step traces."
        actions={<Button variant="primary" onClick={() => setCreateOpen(true)}>Create state machine</Button>}
      >
        AWS Step Functions
      </Header>
      <Table
        items={machines}
        selectedItems={selectedM ? [selectedM] : []}
        onSelectionChange={({ detail }) => setSelectedM(detail.selectedItems[0] ?? null)}
        selectionType="single"
        trackBy="id"
        header={<Header counter={`(${machines.length})`}>State Machines</Header>}
        empty={<Box textAlign="center">No Step Functions state machines created yet.</Box>}
        columnDefinitions={[
          { id: "name", header: "Name", cell: (m) => m.name, isRowHeader: true },
          { id: "type", header: "Type", cell: (m) => m.machine_type },
          { id: "arn", header: "ARN", cell: (m) => <CopyToClipboard variant="inline" copyButtonText="ARN" copySuccessText="Copied" copyErrorText="Err" textToCopy={m.arn} /> },
        ]}
      />
      {selectedM && (
        <ColumnLayout columns={2}>
          <Container
            header={
              <Header
                actions={
                  <Button
                    variant="primary"
                    onClick={async () => {
                      try {
                        const ex = await api.startStepExecution(
                          selectedM.id,
                          `exec-${Date.now()}`,
                          JSON.parse(inputText || "{}")
                        );
                        onNotify("success", `Execution ${ex.status} in ${ex.duration_ms} ms`);
                        setExecs(await api.listStepExecutions(selectedM.id));
                      } catch (e) {
                        onNotify("error", e instanceof Error ? e.message : "Failed");
                      }
                    }}
                  >
                    Start execution
                  </Button>
                }
              >
                Start Execution ({selectedM.name})
              </Header>
            }
          >
            <FormField label="Execution Input (JSON)">
              <Textarea rows={5} value={inputText} onChange={({ detail }) => setInputText(detail.value)} />
            </FormField>
          </Container>
          <Container header={<Header counter={`(${execs.length})`}>Execution Trace History</Header>}>
            <Table
              variant="embedded"
              items={execs}
              columnDefinitions={[
                { id: "name", header: "Execution", cell: (e) => e.name },
                { id: "st", header: "Status", cell: (e) => <StatusIndicator type={e.status === "SUCCEEDED" ? "success" : "error"}>{e.status}</StatusIndicator> },
                { id: "trace", header: "Step Transitions", cell: (e) => <code>{e.trace.map((t) => `${t.state}(${t.status})`).join(" -> ")}</code> },
                { id: "out", header: "Final Output", cell: (e) => <code>{JSON.stringify(e.output)}</code> },
              ]}
            />
          </Container>
        </ColumnLayout>
      )}
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        size="large"
        header="Create State Machine (ASL)"
        footer={
          <Box float="right">
            <Button
              variant="primary"
              disabled={!mName.trim()}
              onClick={async () => {
                try {
                  await api.createStepMachine({
                    name: mName.trim(),
                    machine_type: "STANDARD",
                    definition: JSON.parse(aslText),
                  });
                  setCreateOpen(false);
                  setMName("");
                  await loadMachines();
                } catch (e) {
                  onNotify("error", e instanceof Error ? e.message : "Invalid ASL JSON");
                }
              }}
            >
              Create state machine
            </Button>
          </Box>
        }
      >
        <SpaceBetween size="m">
          <FormField label="State Machine Name"><Input value={mName} onChange={({ detail }) => setMName(detail.value)} placeholder="order-orchestrator" /></FormField>
          <FormField label="Amazon States Language Definition (JSON)"><Textarea rows={10} value={aslText} onChange={({ detail }) => setAslText(detail.value)} /></FormField>
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}

function EventBridgeConsole({ onNotify }: { onNotify: Props["onNotify"] }) {
  const [rules, setRules] = useState<EventBridgeRuleItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [rName, setRName] = useState("");
  const [sourcePattern, setSourcePattern] = useState("custom.orders");
  const [targetQueue, setTargetQueue] = useState("");
  const [testSource, setTestSource] = useState("custom.orders");
  const [testDetailType, setTestDetailType] = useState("OrderPlaced");

  const loadRules = useCallback(async () => {
    setRules(await api.listEventRules());
  }, []);

  useEffect(() => {
    void loadRules();
  }, [loadRules]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Serverless event bus rules matching JSON patterns and routing matched events to SQS or Audit logs."
        actions={<Button variant="primary" onClick={() => setCreateOpen(true)}>Create rule</Button>}
      >
        Amazon EventBridge
      </Header>
      <Table
        items={rules}
        trackBy="id"
        header={<Header counter={`(${rules.length})`}>EventBridge Rules</Header>}
        empty={<Box textAlign="center">No EventBridge rules created yet.</Box>}
        columnDefinitions={[
          { id: "name", header: "Rule Name", cell: (r) => r.name, isRowHeader: true },
          { id: "pat", header: "Pattern", cell: (r) => <code>{JSON.stringify(r.event_pattern)}</code> },
          { id: "tgt", header: "Target", cell: (r) => `${r.target_type}: ${r.target_id || "audit"}` },
          { id: "cnt", header: "Matched Invocations", cell: (r) => r.invocations_count },
          { id: "del", header: "Actions", cell: (r) => <Button variant="inline-link" onClick={async () => { await api.deleteEventRule(r.id); await loadRules(); }}>Delete</Button> },
        ]}
      />
      <Container
        header={
          <Header
            actions={
              <Button
                variant="primary"
                onClick={async () => {
                  const res = await api.putEventBridgeEvent({
                    source: testSource,
                    detail_type: testDetailType,
                    detail: { timestamp: new Date().toISOString() },
                  });
                  onNotify("success", `Event sent. Matched rules: ${res.matched_rules.join(", ") || "none"}`);
                  await loadRules();
                }}
              >
                Send Event (PutEvents)
              </Button>
            }
          >
            Test Event Bus
          </Header>
        }
      >
        <ColumnLayout columns={2}>
          <FormField label="Event Source"><Input value={testSource} onChange={({ detail }) => setTestSource(detail.value)} /></FormField>
          <FormField label="Detail-Type"><Input value={testDetailType} onChange={({ detail }) => setTestDetailType(detail.value)} /></FormField>
        </ColumnLayout>
      </Container>
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Create EventBridge Rule"
        footer={
          <Box float="right">
            <Button
              variant="primary"
              disabled={!rName.trim()}
              onClick={async () => {
                await api.createEventRule({
                  name: rName.trim(),
                  event_bus_name: "default",
                  schedule_expression: "",
                  event_pattern: { source: [sourcePattern.trim()] },
                  target_type: targetQueue.trim() ? "sqs" : "log",
                  target_id: targetQueue.trim(),
                });
                setCreateOpen(false);
                setRName("");
                await loadRules();
              }}
            >
              Create rule
            </Button>
          </Box>
        }
      >
        <SpaceBetween size="m">
          <FormField label="Rule Name"><Input value={rName} onChange={({ detail }) => setRName(detail.value)} placeholder="route-order-events" /></FormField>
          <FormField label="Match Source"><Input value={sourcePattern} onChange={({ detail }) => setSourcePattern(detail.value)} /></FormField>
          <FormField label="Target SQS Queue Name (Optional)"><Input value={targetQueue} onChange={({ detail }) => setTargetQueue(detail.value)} /></FormField>
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}
