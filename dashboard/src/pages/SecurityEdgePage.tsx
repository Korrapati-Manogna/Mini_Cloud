import { useCallback, useEffect, useState } from "react";
import Alert from "@cloudscape-design/components/alert";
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

import {
  api,
  ApiGatewayItem,
  CloudFrontItem,
  formatDateTime,
  KmsKeyItem,
  Route53ZoneItem,
  SecretItem,
} from "../api/client";

type EdgeKind = "kms" | "secrets-manager" | "api-gateway" | "route53" | "cloudfront";

export function SecurityEdgePage({
  kind,
  onNotify,
}: {
  kind: EdgeKind;
  onNotify: (type: "success" | "error" | "info", content: string) => void;
}) {
  if (kind === "kms") return <KmsConsole onNotify={onNotify} />;
  if (kind === "secrets-manager") return <SecretsConsole onNotify={onNotify} />;
  if (kind === "api-gateway") return <ApiGwConsole onNotify={onNotify} />;
  if (kind === "route53") return <Route53Console onNotify={onNotify} />;
  return <CloudFrontConsole onNotify={onNotify} />;
}

function KmsConsole({ onNotify }: { onNotify: (t: "success" | "error" | "info", c: string) => void }) {
  const [keys, setKeys] = useState<KmsKeyItem[]>([]);
  const [sel, setSel] = useState<KmsKeyItem | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [alias, setAlias] = useState("alias/app-cmk");
  const [plain, setPlain] = useState("sensitive-payload");
  const [cipher, setCipher] = useState("");

  const loadKeys = useCallback(async () => {
    const data = await api.listKmsKeys();
    setKeys(data);
    setSel((p) => (p ? data.find((k) => k.id === p.id) ?? data[0] ?? null : data[0] ?? null));
  }, []);

  useEffect(() => {
    void loadKeys();
  }, [loadKeys]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Real cryptographic Fernet/AES symmetric Customer Managed Keys for envelope encryption and rotation."
        actions={<Button variant="primary" onClick={() => setCreateOpen(true)}>Create key</Button>}
      >
        AWS Key Management Service (KMS)
      </Header>
      <Table
        items={keys}
        selectedItems={sel ? [sel] : []}
        onSelectionChange={({ detail }) => setSel(detail.selectedItems[0] ?? null)}
        selectionType="single"
        trackBy="id"
        header={
          <Header
            counter={`(${keys.length})`}
            actions={
              <SpaceBetween direction="horizontal" size="xs">
                <Button disabled={!sel} onClick={async () => { if (sel) { await api.rotateKmsKey(sel.id); onNotify("success", "Enabled annual key rotation."); await loadKeys(); } }}>Enable Rotation</Button>
                <Button disabled={!sel} onClick={async () => { if (sel) { await api.deleteKmsKey(sel.id); setSel(null); await loadKeys(); } }}>Delete</Button>
              </SpaceBetween>
            }
          >
            Customer Managed Keys
          </Header>
        }
        empty={<Box textAlign="center">No KMS keys created yet.</Box>}
        columnDefinitions={[
          { id: "alias", header: "Alias", cell: (k) => k.alias, isRowHeader: true },
          { id: "state", header: "State", cell: (k) => <StatusIndicator type="success">{k.key_state}</StatusIndicator> },
          { id: "rot", header: "Rotation", cell: (k) => (k.rotation_enabled ? "Enabled" : "Manual") },
          { id: "arn", header: "ARN", cell: (k) => <CopyToClipboard variant="inline" copyButtonText="ARN" copySuccessText="Copied" copyErrorText="Err" textToCopy={k.arn} /> },
        ]}
      />
      {sel && (
        <Container header={<Header>Encrypt / Decrypt Playground ({sel.alias})</Header>}>
          <ColumnLayout columns={2}>
            <SpaceBetween size="s">
              <FormField label="Plaintext"><Textarea rows={3} value={plain} onChange={({ detail }) => setPlain(detail.value)} /></FormField>
              <Button variant="primary" onClick={async () => { const res = await api.encryptKms(sel.id, plain); setCipher(res.ciphertext); onNotify("success", "Encrypted payload using KMS CMK."); }}>
                Encrypt
              </Button>
            </SpaceBetween>
            <SpaceBetween size="s">
              <FormField label="Ciphertext"><Textarea rows={3} value={cipher} onChange={({ detail }) => setCipher(detail.value)} /></FormField>
              <Button onClick={async () => { try { const res = await api.decryptKms(sel.id, cipher); setPlain(res.plaintext); onNotify("success", "Decrypted ciphertext cleanly."); } catch (e) { onNotify("error", e instanceof Error ? e.message : "Failed"); } }}>
                Decrypt
              </Button>
            </SpaceBetween>
          </ColumnLayout>
        </Container>
      )}
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Create KMS Key"
        footer={
          <Box float="right">
            <Button variant="primary" disabled={!alias.trim()} onClick={async () => { await api.createKmsKey(alias.trim(), "App encryption key"); setCreateOpen(false); await loadKeys(); }}>
              Create key
            </Button>
          </Box>
        }
      >
        <FormField label="Key Alias"><Input value={alias} onChange={({ detail }) => setAlias(detail.value)} /></FormField>
      </Modal>
    </SpaceBetween>
  );
}

function SecretsConsole({ onNotify }: { onNotify: (t: "success" | "error" | "info", c: string) => void }) {
  const [secrets, setSecrets] = useState<SecretItem[]>([]);
  const [revealed, setRevealed] = useState<{ name: string; value: string; version: string } | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState("");
  const [val, setVal] = useState("");

  const loadSecrets = useCallback(async () => {
    setSecrets(await api.listSecrets());
  }, []);

  useEffect(() => {
    void loadSecrets();
  }, [loadSecrets]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Encrypted secrets vault protected at rest via KMS with versioned rotation and CloudTrail auditing."
        actions={<Button variant="primary" onClick={() => setCreateOpen(true)}>Store a new secret</Button>}
      >
        AWS Secrets Manager
      </Header>
      {revealed && (
        <Alert type="info" dismissible onDismiss={() => setRevealed(null)} header={`Revealed Secret: ${revealed.name} (${revealed.version})`}>
          <CopyToClipboard variant="inline" copyButtonText="Copy Secret Value" copySuccessText="Copied" copyErrorText="Err" textToCopy={revealed.value} />
        </Alert>
      )}
      <Table
        items={secrets}
        trackBy="id"
        header={<Header counter={`(${secrets.length})`}>Secrets</Header>}
        empty={<Box textAlign="center">No secrets stored yet.</Box>}
        columnDefinitions={[
          { id: "name", header: "Secret Name", cell: (s) => s.name, isRowHeader: true },
          { id: "ver", header: "Version", cell: (s) => <code>{s.version_id}</code> },
          { id: "rot", header: "Rotations", cell: (s) => s.rotation_count },
          { id: "arn", header: "ARN", cell: (s) => <CopyToClipboard variant="inline" copyButtonText="ARN" copySuccessText="Copied" copyErrorText="Err" textToCopy={s.arn} /> },
          {
            id: "act",
            header: "Actions",
            cell: (s) => (
              <SpaceBetween direction="horizontal" size="xs">
                <Button variant="inline-link" onClick={async () => { const res = await api.getSecretValue(s.id); setRevealed({ name: res.name, value: res.secret_value, version: res.version_id }); }}>Reveal Value</Button>
                <Button variant="inline-link" onClick={async () => { await api.rotateSecret(s.id); onNotify("success", `Rotated secret ${s.name}`); await loadSecrets(); }}>Rotate</Button>
                <Button variant="inline-link" onClick={async () => { await api.deleteSecret(s.id); await loadSecrets(); }}>Delete</Button>
              </SpaceBetween>
            ),
          },
        ]}
      />
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Store Secret"
        footer={
          <Box float="right">
            <Button
              variant="primary"
              disabled={!name.trim() || !val}
              onClick={async () => {
                await api.createSecret({ name: name.trim(), description: "Encrypted secret", secret_value: val });
                setCreateOpen(false);
                setName("");
                setVal("");
                await loadSecrets();
              }}
            >
              Store secret
            </Button>
          </Box>
        }
      >
        <SpaceBetween size="m">
          <FormField label="Secret Name"><Input value={name} onChange={({ detail }) => setName(detail.value)} placeholder="prod/stripe/api_key" /></FormField>
          <FormField label="Secret Value"><Input type="password" value={val} onChange={({ detail }) => setVal(detail.value)} /></FormField>
        </SpaceBetween>
      </Modal>
    </SpaceBetween>
  );
}

function ApiGwConsole({ onNotify }: { onNotify: (t: "success" | "error" | "info", c: string) => void }) {
  const [apis, setApis] = useState<ApiGatewayItem[]>([]);
  const [sel, setSel] = useState<ApiGatewayItem | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [apiName, setApiName] = useState("");
  const [path, setPath] = useState("/hello");
  const [targetType, setTargetType] = useState<"mock" | "lambda">("mock");
  const [targetRef, setTargetRef] = useState("");
  const [testResp, setTestResp] = useState("");

  const loadApis = useCallback(async () => {
    const data = await api.listApiGateways();
    setApis(data);
    setSel((p) => (p ? data.find((a) => a.id === p.id) ?? data[0] ?? null : data[0] ?? null));
  }, []);

  useEffect(() => {
    void loadApis();
  }, [loadApis]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Build REST/HTTP APIs with live proxy routes dispatching directly into Lambda functions or JSON templates."
        actions={<Button variant="primary" onClick={() => setCreateOpen(true)}>Create API</Button>}
      >
        Amazon API Gateway
      </Header>
      <Table
        items={apis}
        selectedItems={sel ? [sel] : []}
        onSelectionChange={({ detail }) => setSel(detail.selectedItems[0] ?? null)}
        selectionType="single"
        trackBy="id"
        header={<Header counter={`(${apis.length})`}>APIs</Header>}
        empty={<Box textAlign="center">No API Gateways created yet.</Box>}
        columnDefinitions={[
          { id: "name", header: "API Name", cell: (a) => a.name, isRowHeader: true },
          { id: "proto", header: "Protocol", cell: (a) => a.protocol },
          { id: "stage", header: "Stage", cell: (a) => a.stage_name },
          { id: "base", header: "Invoke URL Path", cell: (a) => <code>{a.invoke_base_path}</code> },
        ]}
      />
      {sel && (
        <Container header={<Header counter={`(${sel.routes.length})`}>Routes &amp; Live Proxy Tester ({sel.name})</Header>}>
          <SpaceBetween size="m">
            <ColumnLayout columns={4}>
              <Input value={path} onChange={({ detail }) => setPath(detail.value)} placeholder="/orders" />
              <Select
                selectedOption={{ label: targetType.toUpperCase(), value: targetType }}
                onChange={({ detail }) => setTargetType((detail.selectedOption.value as "mock" | "lambda") ?? "mock")}
                options={[
                  { label: "MOCK JSON", value: "mock" },
                  { label: "LAMBDA FUNCTION", value: "lambda" },
                ]}
              />
              <Input value={targetRef} onChange={({ detail }) => setTargetRef(detail.value)} placeholder="Lambda fn name (if lambda)" />
              <Button
                variant="primary"
                onClick={async () => {
                  await api.addApiGatewayRoute(sel.id, {
                    method: "GET",
                    path,
                    target_type: targetType,
                    target_ref: targetRef,
                    response_template: { message: `OK from ${sel.name}`, route: path },
                  });
                  onNotify("success", `Added GET ${path}`);
                  await loadApis();
                }}
              >
                Add GET Route
              </Button>
            </ColumnLayout>
            <Table
              variant="embedded"
              items={sel.routes}
              columnDefinitions={[
                { id: "m", header: "Method", cell: (r) => r.method },
                { id: "p", header: "Path", cell: (r) => <code>{r.path}</code> },
                { id: "t", header: "Integration", cell: (r) => `${r.target_type} ${r.target_ref}` },
                {
                  id: "test",
                  header: "Invoke",
                  cell: (r) => (
                    <Button
                      onClick={async () => {
                        const res = await fetch(`${sel.invoke_base_path}${r.path}`);
                        setTestResp(await res.text());
                      }}
                    >
                      Test Live Request
                    </Button>
                  ),
                },
              ]}
            />
            {testResp && (
              <pre style={{ margin: 0, padding: 12, borderRadius: 6, background: "#0f141a", color: "#e6edf3" }}>{testResp}</pre>
            )}
          </SpaceBetween>
        </Container>
      )}
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Create API Gateway"
        footer={
          <Box float="right">
            <Button variant="primary" disabled={!apiName.trim()} onClick={async () => { await api.createApiGateway({ name: apiName.trim(), protocol: "HTTP", stage_name: "prod", description: "Live REST API" }); setCreateOpen(false); setApiName(""); await loadApis(); }}>
              Create API
            </Button>
          </Box>
        }
      >
        <FormField label="API Name"><Input value={apiName} onChange={({ detail }) => setApiName(detail.value)} placeholder="checkout-api" /></FormField>
      </Modal>
    </SpaceBetween>
  );
}

function Route53Console({ onNotify }: { onNotify: (t: "success" | "error" | "info", c: string) => void }) {
  const [zones, setZones] = useState<Route53ZoneItem[]>([]);
  const [sel, setSel] = useState<Route53ZoneItem | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [domain, setDomain] = useState("");
  const [recName, setRecName] = useState("api.example.internal");
  const [recVal, setRecVal] = useState("10.0.1.10");

  const loadZones = useCallback(async () => {
    const data = await api.listRoute53Zones();
    setZones(data);
    setSel((p) => (p ? data.find((z) => z.id === p.id) ?? data[0] ?? null : data[0] ?? null));
  }, []);

  useEffect(() => {
    void loadZones();
  }, [loadZones]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Manage authoritative DNS Hosted Zones and A, CNAME, TXT, and MX record sets."
        actions={<Button variant="primary" onClick={() => setCreateOpen(true)}>Create hosted zone</Button>}
      >
        Amazon Route 53
      </Header>
      <Table
        items={zones}
        selectedItems={sel ? [sel] : []}
        onSelectionChange={({ detail }) => setSel(detail.selectedItems[0] ?? null)}
        selectionType="single"
        trackBy="id"
        header={<Header counter={`(${zones.length})`}>Hosted Zones</Header>}
        empty={<Box textAlign="center">No Route 53 hosted zones created yet.</Box>}
        columnDefinitions={[
          { id: "dom", header: "Domain Name", cell: (z) => z.domain_name, isRowHeader: true },
          { id: "cnt", header: "Records", cell: (z) => z.records.length },
          { id: "arn", header: "ARN", cell: (z) => <CopyToClipboard variant="inline" copyButtonText="ARN" copySuccessText="Copied" copyErrorText="Err" textToCopy={z.arn} /> },
        ]}
      />
      {sel && (
        <Container header={<Header counter={`(${sel.records.length})`}>DNS Records ({sel.domain_name})</Header>}>
          <SpaceBetween size="m">
            <ColumnLayout columns={3}>
              <Input value={recName} onChange={({ detail }) => setRecName(detail.value)} placeholder="api.domain.local" />
              <Input value={recVal} onChange={({ detail }) => setRecVal(detail.value)} placeholder="10.0.1.10" />
              <Button variant="primary" onClick={async () => { await api.addRoute53Record(sel.id, { record_name: recName, record_type: "A", ttl: 300, values: [recVal] }); onNotify("success", "Added DNS A record."); await loadZones(); }}>
                Create A Record
              </Button>
            </ColumnLayout>
            <Table
              variant="embedded"
              items={sel.records}
              columnDefinitions={[
                { id: "name", header: "Record Name", cell: (r) => r.record_name },
                { id: "type", header: "Type", cell: (r) => r.record_type },
                { id: "ttl", header: "TTL", cell: (r) => `${r.ttl}s` },
                { id: "val", header: "Values", cell: (r) => <code>{r.values.join(", ")}</code> },
              ]}
            />
          </SpaceBetween>
        </Container>
      )}
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Create Hosted Zone"
        footer={
          <Box float="right">
            <Button variant="primary" disabled={!domain.trim()} onClick={async () => { await api.createRoute53Zone({ domain_name: domain.trim(), is_private: true, comment: "Internal VPC zone" }); setCreateOpen(false); setDomain(""); await loadZones(); }}>
              Create hosted zone
            </Button>
          </Box>
        }
      >
        <FormField label="Domain Name"><Input value={domain} onChange={({ detail }) => setDomain(detail.value)} placeholder="example.internal" /></FormField>
      </Modal>
    </SpaceBetween>
  );
}

function CloudFrontConsole({ onNotify }: { onNotify: (t: "success" | "error" | "info", c: string) => void }) {
  const [dists, setDists] = useState<CloudFrontItem[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [origin, setOrigin] = useState("minicloud-bucket.s3.local");

  const loadDists = useCallback(async () => {
    setDists(await api.listCloudFrontDists());
  }, []);

  useEffect(() => {
    void loadDists();
  }, [loadDists]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Global edge CDN distributions fronting your S3 buckets, EC2 origins, and API Gateways."
        actions={<Button variant="primary" onClick={() => setCreateOpen(true)}>Create distribution</Button>}
      >
        Amazon CloudFront
      </Header>
      <Table
        items={dists}
        trackBy="id"
        header={<Header counter={`(${dists.length})`}>Distributions</Header>}
        empty={<Box textAlign="center">No CloudFront distributions yet.</Box>}
        columnDefinitions={[
          { id: "dom", header: "CDN Domain", cell: (d) => <code>{d.domain_name}</code>, isRowHeader: true },
          { id: "orig", header: "Origin", cell: (d) => d.origin_domain },
          { id: "inv", header: "Invalidations", cell: (d) => d.invalidation_count },
          { id: "last", header: "Last Invalidated", cell: (d) => formatDateTime(d.last_invalidated_at) },
          {
            id: "act",
            header: "Actions",
            cell: (d) => (
              <SpaceBetween direction="horizontal" size="xs">
                <Button variant="inline-link" onClick={async () => { await api.invalidateCloudFront(d.id); onNotify("success", "Invalidated /* edge cache."); await loadDists(); }}>Invalidate Cache</Button>
                <Button variant="inline-link" onClick={async () => { await api.deleteCloudFrontDist(d.id); await loadDists(); }}>Delete</Button>
              </SpaceBetween>
            ),
          },
        ]}
      />
      <Modal
        visible={createOpen}
        onDismiss={() => setCreateOpen(false)}
        header="Create CloudFront Distribution"
        footer={
          <Box float="right">
            <Button variant="primary" disabled={!origin.trim()} onClick={async () => { await api.createCloudFrontDist({ origin_domain: origin.trim(), origin_type: "s3", price_class: "PriceClass_100" }); setCreateOpen(false); await loadDists(); }}>
              Create distribution
            </Button>
          </Box>
        }
      >
        <FormField label="Origin Domain"><Input value={origin} onChange={({ detail }) => setOrigin(detail.value)} /></FormField>
      </Modal>
    </SpaceBetween>
  );
}
