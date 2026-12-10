import Box from "@cloudscape-design/components/box";
import CopyToClipboard from "@cloudscape-design/components/copy-to-clipboard";
import HelpPanel from "@cloudscape-design/components/help-panel";
import SpaceBetween from "@cloudscape-design/components/space-between";

import { ComputeInstance, PlatformCatalog } from "../api/client";
import { ConsoleRoute } from "./ConsoleLayout";

interface HelpToolsPanelProps {
  route: ConsoleRoute;
  catalog: PlatformCatalog | null;
  selectedRegion: string;
  selectedInstance: ComputeInstance | null;
  bucketName: string | undefined;
}

export function HelpToolsPanel({
  route,
  catalog,
  selectedRegion,
  selectedInstance,
  bucketName,
}: HelpToolsPanelProps) {
  const origin = window.location.origin;
  const defaultType = catalog?.instance_types[0]?.name || "small";
  const defaultImage =
    catalog?.images.find((i) => i.is_default)?.image_uri ||
    catalog?.images[0]?.image_uri ||
    "nginxinc/nginx-unprivileged:alpine";

  if (route === "ec2" || route === "ec2-launch") {
    const launchCurl = `curl -X POST ${origin}/instances \\
  -H "Authorization: Bearer <TOKEN>" \\
  -H "Content-Type: application/json" \\
  -d '{"name":"web-01","instance_type":"${defaultType}","image":"${defaultImage}","region_code":"${selectedRegion}"}'`;

    const lifecycleCurl = selectedInstance
      ? `curl -X POST ${origin}/instances/${selectedInstance.id}/stop -H "Authorization: Bearer <TOKEN>"`
      : `curl ${origin}/instances -H "Authorization: Bearer <TOKEN>"`;

    return (
      <HelpPanel header={<h2>EC2 Compute API &amp; CLI</h2>}>
        <SpaceBetween size="m">
          <Box variant="p">
            EC2 provisioning is asynchronous. Launch, stop, start, and terminate calls return{" "}
            <code>202 Accepted</code> with a job ID executed by Celery workers.
          </Box>
          <Box variant="h4">Launch instance via REST API</Box>
          <pre style={{ fontSize: "0.78rem", overflowX: "auto", margin: 0 }}>{launchCurl}</pre>
          <CopyToClipboard
            copyButtonText="Copy launch command"
            copySuccessText="Copied"
            copyErrorText="Copy failed"
            textToCopy={launchCurl}
          />
          <Box variant="h4">
            {selectedInstance ? `Selected: ${selectedInstance.name}` : "List instances"}
          </Box>
          <pre style={{ fontSize: "0.78rem", overflowX: "auto", margin: 0 }}>{lifecycleCurl}</pre>
          <CopyToClipboard
            copyButtonText="Copy command"
            copySuccessText="Copied"
            copyErrorText="Copy failed"
            textToCopy={lifecycleCurl}
          />
        </SpaceBetween>
      </HelpPanel>
    );
  }

  if (route === "s3") {
    const s3Curl = `curl -X POST ${origin}/storage/objects \\
  -H "Authorization: Bearer <TOKEN>" \\
  -F "file=@./artifact.txt" \\
  -F "key=releases/artifact.txt"`;

    return (
      <HelpPanel header={<h2>S3 Object Storage API</h2>}>
        <SpaceBetween size="m">
          <Box variant="p">
            Objects are stored inside your isolated MinIO bucket{" "}
            <code>{bucketName || "<per-user-bucket>"}</code> and enforced against your storage
            quota.
          </Box>
          <pre style={{ fontSize: "0.78rem", overflowX: "auto", margin: 0 }}>{s3Curl}</pre>
          <CopyToClipboard
            copyButtonText="Copy upload curl"
            copySuccessText="Copied"
            copyErrorText="Copy failed"
            textToCopy={s3Curl}
          />
        </SpaceBetween>
      </HelpPanel>
    );
  }

  if (route === "billing") {
    const billingCurl = `curl "${origin}/billing/report?export=csv" -H "Authorization: Bearer <TOKEN>" -o billing.csv`;
    return (
      <HelpPanel header={<h2>Billing &amp; Cost Metering</h2>}>
        <SpaceBetween size="m">
          <Box variant="p">
            Metering intervals record exact <code>[started_at, ended_at]</code> timestamps in
            PostgreSQL and price runtime dynamically from the service catalog.
          </Box>
          <pre style={{ fontSize: "0.78rem", overflowX: "auto", margin: 0 }}>{billingCurl}</pre>
          <CopyToClipboard
            copyButtonText="Copy CSV export curl"
            copySuccessText="Copied"
            copyErrorText="Copy failed"
            textToCopy={billingCurl}
          />
        </SpaceBetween>
      </HelpPanel>
    );
  }

  if (route === "lambda" || route === "rds" || route === "vpc" || route === "cloudtrail") {
    const endpointMap: Record<string, string> = {
      lambda: "/lambda/functions",
      rds: "/rds/databases",
      vpc: "/vpc/networks",
      cloudtrail: "/cloudtrail/events",
    };
    const snippet = `curl ${origin}${endpointMap[route]} \\\n  -H "X-API-Key: <MCIA_KEY_ID>:<SECRET>"`;
    return (
      <HelpPanel header={<h2>{route.toUpperCase()} API Reference</h2>}>
        <SpaceBetween size="m">
          <Box variant="p">
            Authenticate via Bearer JWT or programmatic <code>X-API-Key</code> generated in IAM.
          </Box>
          <pre style={{ fontSize: "0.78rem", overflowX: "auto", margin: 0 }}>{snippet}</pre>
          <CopyToClipboard
            copyButtonText="Copy API curl"
            copySuccessText="Copied"
            copyErrorText="Copy failed"
            textToCopy={snippet}
          />
        </SpaceBetween>
      </HelpPanel>
    );
  }

  return (
    <HelpPanel header={<h2>Mini Cloud Console Guide</h2>}>
      <SpaceBetween size="m">
        <Box variant="p">
          Use the global search bar to jump to any of the 220+ AWS services, EC2 instances, S3
          objects, RDS databases, or Lambda functions.
        </Box>
        <ul>
          <li>
            <strong>Region:</strong> <code>{selectedRegion || "default"}</code>
          </li>
          <li>
            <strong>OpenAPI Docs:</strong> <a href="/docs">/docs</a>
          </li>
          <li>
            <strong>Catalog JSON:</strong> <a href="/catalog">/catalog</a>
          </li>
        </ul>
      </SpaceBetween>
    </HelpPanel>
  );
}
