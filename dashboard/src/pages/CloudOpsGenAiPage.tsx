import { useCallback, useEffect, useState } from "react";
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
import Tabs from "@cloudscape-design/components/tabs";
import Textarea from "@cloudscape-design/components/textarea";
import Toggle from "@cloudscape-design/components/toggle";

import {
  api,
  BedrockInvocationItem,
  CloudFormationStackItem,
  ComputeInstance,
  EcrImageItem,
  EcsServiceItem,
  formatDateTime,
  SsmCommandRunItem,
  SsmParameterItem,
} from "../api/client";

type OpsKind = "containers" | "cloudformation" | "ssm" | "bedrock";

const STARTER_CFN_TEMPLATE = JSON.stringify(
  {
    AWSTemplateFormatVersion: "2010-09-09",
    Description: "Event-driven microservice stack",
    Resources: {
      OrdersTable: { Type: "AWS::DynamoDB::Table", Properties: { TableName: "cfn-orders" } },
      EventsQueue: { Type: "AWS::SQS::Queue", Properties: { QueueName: "cfn-orders-queue" } },
      AlertsTopic: { Type: "AWS::SNS::Topic", Properties: { TopicName: "cfn-order-alerts" } },
    },
  },
  null,
  2
);

export function CloudOpsGenAiPage({
  kind,
  instances,
  onNotify,
}: {
  kind: OpsKind;
  instances: ComputeInstance[];
  onNotify: (type: "success" | "error" | "info", content: string) => void;
}) {
  if (kind === "containers") return <ContainersConsole onNotify={onNotify} />;
  if (kind === "cloudformation") return <CloudFormationConsole onNotify={onNotify} />;
  if (kind === "ssm") return <SsmConsole instances={instances} onNotify={onNotify} />;
  return <BedrockConsole onNotify={onNotify} />;
}

function ContainersConsole({ onNotify }: { onNotify: (t: "success" | "error" | "info", c: string) => void }) {
  const [services, setServices] = useState<EcsServiceItem[]>([]);
  const [images, setImages] = useState<EcrImageItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [orch, setOrch] = useState<"ECS" | "EKS">("ECS");
  const [cluster, setCluster] = useState("prod-cluster");
  const [svcName, setSvcName] = useState("");
  const [imageUri, setImageUri] = useState("nginxinc/nginx-unprivileged:alpine");
  const [desired, setDesired] = useState("2");

  const loadAll = useCallback(async () => {
    const [svcs, imgs] = await Promise.all([api.listEcsServices(), api.listEcrImages()]);
    setServices(svcs);
    setImages(imgs);
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Deploy multi-container Amazon ECS / EKS Fargate workloads on isolated tenant networks plus private ECR images."
        actions={<Button variant="primary" onClick={() => setCreateOpen(true)}>Create container service</Button>}
      >
        ECS, EKS, Fargate &amp; ECR
      </Header>
      <Tabs
        tabs={[
          {
            id: "services",
            label: `Container Services (${services.length})`,
            content: (
              <Table
                items={services}
                trackBy="id"
                empty={<Box textAlign="center">No ECS or EKS services deployed yet.</Box>}
                columnDefinitions={[
                  { id: "orch", header: "Orchestrator", cell: (s) => s.orchestrator },
                  { id: "cluster", header: "Cluster", cell: (s) => s.cluster_name },
                  { id: "name", header: "Service", cell: (s) => s.service_name, isRowHeader: true },
                  { id: "img", header: "Image", cell: (s) => <code>{s.image_uri}</code> },
                  { id: "cnt", header: "Running / Desired", cell: (s) => `${s.running_count} / ${s.desired_count}` },
                  { id: "st", header: "Status", cell: (s) => <StatusIndicator type={s.status === "ACTIVE" ? "success" : "in-progress"}>{s.status}</StatusIndicator> },
                  {
                    id: "del",
                    header: "Actions",
                    cell: (s) => <Button variant="inline-link" onClick={async () => { await api.deleteEcsService(s.id); onNotify("info", `Deleted ${s.service_name}`); await loadAll(); }}>Delete</Button>,
                  },
                ]}
              />
            ),
          },
          {
            id: "ecr",
            label: `ECR Image Repositories (${images.length})`,
            content: (
              <Table
                items={images}
                columnDefinitions={[
                  { id: "repo", header: "Repository / Name", cell: (i) => i.repository, isRowHeader: true },
                  { id: "uri", header: "Image URI", cell: (i) => <code>{i.uri}</code> },
                  { id: "src", header: "Source", cell: (i) => i.source },
                ]}
              />
            ),
          },
        ]}
      />
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Create ECS / EKS Service"
        footer={
          <Box float="right">
            <Button
              variant="primary"
              disabled={!svcName.trim()}
              onClick={async () => {
                await api.createEcsService({
                  orchestrator: orch,
                  cluster_name: cluster.trim() || "default",
                  service_name: svcName.trim(),
                  image_uri: imageUri.trim(),
                  desired_count: Math.max(1, Math.min(5, Number(desired) || 1)),
                });
                setCreateOpen(false);
                setSvcName("");
                onNotify("success", `Deployed ${svcName} containers.`);
                await loadAll();
              }}
            >
              Deploy service
            </Button>
          </Box>
        }
      >
        <SpaceBetween size="m">
          <FormField label="Orchestrator">
            <Select
              selectedOption={{ label: orch, value: orch }}
              onChange={({ detail }) => setOrch((detail.selectedOption.value as "ECS" | "EKS") ?? "ECS")}
              options={[{ label: "Amazon ECS / Fargate", value: "ECS" }, { label: "Amazon EKS", value: "EKS" }]}
            />
          </FormField>
          <FormField label="Cluster Name"><Input value={cluster} onChange={({ detail }) => setCluster(detail.value)} /></FormField>
          <FormField label="Service Name"><Input value={svcName} onChange={({ detail }) => setSvcName(detail.value)} placeholder="payments-worker" /></FormField>
          <FormField label="Image URI"><Input value={imageUri} onChange={({ detail }) => setImageUri(detail.value)} /></FormField>
          <FormField label="Desired Tasks (1-5)"><Input type="number" value={desired} onChange={({ detail }) => setDesired(detail.value)} /></FormField>
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}

function CloudFormationConsole({ onNotify }: { onNotify: (t: "success" | "error" | "info", c: string) => void }) {
  const [stacks, setStacks] = useState<CloudFormationStackItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [stackName, setStackName] = useState("");
  const [tplText, setTplText] = useState(STARTER_CFN_TEMPLATE);

  const loadStacks = useCallback(async () => {
    setStacks(await api.listCfnStacks());
  }, []);

  useEffect(() => {
    void loadStacks();
  }, [loadStacks]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Deploy AWS CloudFormation JSON templates that provision live DynamoDB, SQS, SNS, and KMS resources and clean up on stack deletion."
        actions={<Button variant="primary" onClick={() => setCreateOpen(true)}>Create stack</Button>}
      >
        AWS CloudFormation
      </Header>
      <Table
        items={stacks}
        trackBy="id"
        header={<Header counter={`(${stacks.length})`}>Stacks</Header>}
        empty={<Box textAlign="center">No CloudFormation stacks deployed yet.</Box>}
        columnDefinitions={[
          { id: "name", header: "Stack Name", cell: (s) => s.stack_name, isRowHeader: true },
          { id: "st", header: "Status", cell: (s) => <StatusIndicator type="success">{s.status}</StatusIndicator> },
          { id: "res", header: "Provisioned Resources", cell: (s) => <code>{s.created_resources.map((r) => `${r.logical_id}(${r.type})`).join(", ")}</code> },
          {
            id: "del",
            header: "Actions",
            cell: (s) => <Button variant="inline-link" onClick={async () => { await api.deleteCfnStack(s.id); onNotify("info", `Deleted stack ${s.stack_name} and rolled back child resources.`); await loadStacks(); }}>Delete Stack</Button>,
          },
        ]}
      />
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        size="large"
        header="Deploy CloudFormation Stack"
        footer={
          <Box float="right">
            <Button
              variant="primary"
              disabled={!stackName.trim()}
              onClick={async () => {
                try {
                  await api.deployCfnStack({ stack_name: stackName.trim(), template: JSON.parse(tplText) });
                  setCreateOpen(false);
                  setStackName("");
                  onNotify("success", `Deployed CloudFormation stack ${stackName}.`);
                  await loadStacks();
                } catch (e) {
                  onNotify("error", e instanceof Error ? e.message : "Invalid template JSON");
                }
              }}
            >
              Deploy stack
            </Button>
          </Box>
        }
      >
        <SpaceBetween size="m">
          <FormField label="Stack Name"><Input value={stackName} onChange={({ detail }) => setStackName(detail.value)} placeholder="core-microservices-stack" /></FormField>
          <FormField label="CloudFormation JSON Template"><Textarea rows={11} value={tplText} onChange={({ detail }) => setTplText(detail.value)} /></FormField>
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}

function SsmConsole({ instances, onNotify }: { instances: ComputeInstance[]; onNotify: (t: "success" | "error" | "info", c: string) => void }) {
  const [params, setParams] = useState<SsmParameterItem[]>([]);
  const [decrypt, setDecrypt] = useState(false);
  const [commands, setCommands] = useState<SsmCommandRunItem[]>([]);
  const [pName, setPName] = useState("/app/prod/feature_flag");
  const [pType, setPType] = useState<"String" | "SecureString">("SecureString");
  const [pVal, setPVal] = useState("enabled");
  const runningInstances = instances.filter((i) => i.status === "running");
  const [targetId, setTargetId] = useState(runningInstances[0]?.id ?? "");
  const [cmdText, setCmdText] = useState("uname -a && id");

  const loadAll = useCallback(async () => {
    const [ps, cs] = await Promise.all([api.listSsmParameters(decrypt), api.listSsmCommands()]);
    setParams(ps);
    setCommands(cs);
  }, [decrypt]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  return (
    <SpaceBetween size="l">
      <Header variant="h1" description="Manage KMS-encrypted Parameter Store hierarchies and execute live shell commands inside running EC2 containers.">
        AWS Systems Manager (SSM)
      </Header>
      <Tabs
        tabs={[
          {
            id: "params",
            label: `Parameter Store (${params.length})`,
            content: (
              <SpaceBetween size="m">
                <Container header={<Header actions={<Toggle checked={decrypt} onChange={({ detail }) => setDecrypt(detail.checked)}>Decrypt SecureStrings</Toggle>}>Put Parameter</Header>}>
                  <ColumnLayout columns={4}>
                    <Input value={pName} onChange={({ detail }) => setPName(detail.value)} placeholder="/app/db_url" />
                    <Select selectedOption={{ label: pType, value: pType }} onChange={({ detail }) => setPType((detail.selectedOption.value as typeof pType) ?? "String")} options={[{ label: "String", value: "String" }, { label: "SecureString", value: "SecureString" }]} />
                    <Input value={pVal} onChange={({ detail }) => setPVal(detail.value)} />
                    <Button variant="primary" onClick={async () => { await api.putSsmParameter({ name: pName, param_type: pType, value: pVal }); onNotify("success", `Saved ${pName}`); await loadAll(); }}>Put Parameter</Button>
                  </ColumnLayout>
                </Container>
                <Table
                  items={params}
                  columnDefinitions={[
                    { id: "name", header: "Parameter Name", cell: (p) => <code>{p.name}</code> },
                    { id: "type", header: "Type", cell: (p) => p.param_type },
                    { id: "val", header: "Value", cell: (p) => <code>{p.value}</code> },
                    { id: "ver", header: "Version", cell: (p) => `v${p.version}` },
                    { id: "del", header: "Actions", cell: (p) => <Button variant="inline-link" onClick={async () => { await api.deleteSsmParameter(p.id); await loadAll(); }}>Delete</Button> },
                  ]}
                />
              </SpaceBetween>
            ),
          },
          {
            id: "runcmd",
            label: `Run Command (${commands.length})`,
            content: (
              <SpaceBetween size="m">
                <Container header={<Header>Execute Remote Command on Running EC2 Instance</Header>}>
                  <ColumnLayout columns={3}>
                    <Select
                      selectedOption={runningInstances.find((i) => i.id === targetId) ? { label: runningInstances.find((i) => i.id === targetId)!.name, value: targetId } : null}
                      placeholder="Select running EC2 instance"
                      onChange={({ detail }) => setTargetId(detail.selectedOption.value ?? "")}
                      options={runningInstances.map((i) => ({ label: `${i.name} (${i.id.slice(0, 8)})`, value: i.id }))}
                    />
                    <Input value={cmdText} onChange={({ detail }) => setCmdText(detail.value)} />
                    <Button variant="primary" disabled={!targetId || !cmdText.trim()} onClick={async () => { await api.runSsmCommand(targetId, cmdText); onNotify("success", "Command executed."); await loadAll(); }}>
                      Run Command
                    </Button>
                  </ColumnLayout>
                </Container>
                <Table
                  items={commands}
                  columnDefinitions={[
                    { id: "cmd", header: "Command", cell: (c) => <code>{c.command_text}</code> },
                    { id: "st", header: "Status", cell: (c) => <StatusIndicator type={c.status === "Success" ? "success" : "error"}>{c.status}</StatusIndicator> },
                    { id: "out", header: "Stdout", cell: (c) => <code>{c.output}</code> },
                    { id: "time", header: "Time", cell: (c) => formatDateTime(c.created_at) },
                  ]}
                />
              </SpaceBetween>
            ),
          },
        ]}
      />
    </SpaceBetween>
  );
}

function BedrockConsole({ onNotify }: { onNotify: (t: "success" | "error" | "info", c: string) => void }) {
  const [history, setHistory] = useState<BedrockInvocationItem[]>([]);
  const [modelId, setModelId] = useState("anthropic.claude-3-5-sonnet-v2");
  const [sysPrompt, setSysPrompt] = useState("You are an AWS Certified Solutions Architect.");
  const [prompt, setPrompt] = useState("Design a multi-AZ serverless API architecture using API Gateway, Lambda, and DynamoDB.");
  const [busy, setBusy] = useState(false);

  const loadHistory = useCallback(async () => {
    setHistory(await api.listBedrockInvocations());
  }, []);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  return (
    <SpaceBetween size="l">
      <Header variant="h1" description="Foundation Model Playground with system guardrails, token metering, latency metrics, and CloudTrail auditing.">
        Amazon Bedrock Playground
      </Header>
      <ColumnLayout columns={2}>
        <Container
          header={
            <Header
              actions={
                <Button
                  variant="primary"
                  loading={busy}
                  disabled={!prompt.trim()}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      await api.invokeBedrockModel({ model_id: modelId, prompt, system_prompt: sysPrompt, temperature: 0.3 });
                      onNotify("success", `Invoked ${modelId}`);
                      await loadHistory();
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  Run Prompt
                </Button>
              }
            >
              Model Inference
            </Header>
          }
        >
          <SpaceBetween size="m">
            <FormField label="Foundation Model">
              <Select
                selectedOption={{ label: modelId, value: modelId }}
                onChange={({ detail }) => setModelId(detail.selectedOption.value ?? modelId)}
                options={[
                  { label: "anthropic.claude-3-5-sonnet-v2", value: "anthropic.claude-3-5-sonnet-v2" },
                  { label: "amazon.nova-pro-v1", value: "amazon.nova-pro-v1" },
                  { label: "meta.llama3-3-70b-instruct", value: "meta.llama3-3-70b-instruct" },
                ]}
              />
            </FormField>
            <FormField label="System Instruction / Guardrail"><Input value={sysPrompt} onChange={({ detail }) => setSysPrompt(detail.value)} /></FormField>
            <FormField label="Prompt"><Textarea rows={5} value={prompt} onChange={({ detail }) => setPrompt(detail.value)} /></FormField>
          </SpaceBetween>
        </Container>
        <Container header={<Header counter={`(${history.length})`}>Model Responses &amp; Token Telemetry</Header>}>
          <Table
            variant="embedded"
            items={history}
            empty={<Box color="text-body-secondary">Run a prompt to inspect Bedrock output and token metrics.</Box>}
            columnDefinitions={[
              { id: "model", header: "Model", cell: (h) => <code>{h.model_id}</code> },
              { id: "tok", header: "Tokens (In/Out)", cell: (h) => `${h.input_tokens} / ${h.output_tokens} (${h.latency_ms}ms)` },
              { id: "resp", header: "Response", cell: (h) => <div style={{ whiteSpace: "pre-wrap", fontSize: 12.5 }}>{h.response_text}</div> },
            ]}
          />
        </Container>
      </ColumnLayout>
    </SpaceBetween>
  );
}
