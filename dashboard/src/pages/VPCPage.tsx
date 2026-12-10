import { useCallback, useEffect, useState } from "react";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import ColumnLayout from "@cloudscape-design/components/column-layout";
import Container from "@cloudscape-design/components/container";
import CopyToClipboard from "@cloudscape-design/components/copy-to-clipboard";
import Header from "@cloudscape-design/components/header";
import SpaceBetween from "@cloudscape-design/components/space-between";
import StatusIndicator from "@cloudscape-design/components/status-indicator";
import Table from "@cloudscape-design/components/table";

import { api, VpcNetworkOverview } from "../api/client";
import { AwsServiceIcon } from "../components/AwsIcons";
import { ConsoleRoute } from "../components/ConsoleLayout";

interface VPCPageProps {
  onNavigate: (route: ConsoleRoute) => void;
  onNotify: (type: "success" | "error" | "info", content: string) => void;
}

export function VPCPage({ onNavigate, onNotify }: VPCPageProps) {
  const [vpc, setVpc] = useState<VpcNetworkOverview | null>(null);
  const [loading, setLoading] = useState(true);

  const loadVpc = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.getVpcOverview();
      setVpc(data);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to load VPC details");
    } finally {
      setLoading(false);
    }
  }, [onNotify]);

  useEffect(() => {
    void loadVpc();
  }, [loadVpc]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Tenant-scoped Docker bridge isolation and Nginx reverse proxy ingress."
        actions={
          <SpaceBetween direction="horizontal" size="xs">
            <Button onClick={() => onNavigate("ec2-launch")}>Launch EC2 in VPC</Button>
            <Button onClick={() => onNavigate("rds")}>Create RDS in VPC</Button>
            <Button iconName="refresh" onClick={() => void loadVpc()} loading={loading}>
              Refresh
            </Button>
          </SpaceBetween>
        }
      >
        <SpaceBetween direction="horizontal" size="s" alignItems="center">
          <AwsServiceIcon service="vpc" size={36} />
          <span>Amazon VPC &amp; Tenant Networking</span>
        </SpaceBetween>
      </Header>

      <Container header={<Header variant="h2">Tenant VPC Details</Header>}>
        {vpc ? (
          <ColumnLayout columns={4} variant="text-grid">
            <div>
              <Box variant="awsui-key-label">VPC ID</Box>
              <CopyToClipboard
                variant="inline"
                copyButtonText="Copy"
                copySuccessText="Copied"
                copyErrorText="Failed"
                textToCopy={vpc.vpc_id}
              />
            </div>
            <div>
              <Box variant="awsui-key-label">Docker Bridge Network</Box>
              <code>{vpc.network_name}</code>
            </div>
            <div>
              <Box variant="awsui-key-label">Networking Mode</Box>
              <div>{vpc.cidr_mode}</div>
            </div>
            <div>
              <Box variant="awsui-key-label">Isolation Policy</Box>
              <StatusIndicator type="success">{vpc.isolation_policy}</StatusIndicator>
            </div>
          </ColumnLayout>
        ) : (
          <Box color="text-body-secondary">Loading VPC configuration...</Box>
        )}
      </Container>

      <Table
        loading={loading}
        items={vpc?.attached_resources ?? []}
        trackBy="id"
        header={
          <Header counter={`(${vpc?.attached_resources.length ?? 0})`}>
            Attached Compute &amp; Database Interfaces
          </Header>
        }
        empty={
          <Box textAlign="center" color="inherit">
            <b>No active interfaces in your VPC</b>
            <Box padding={{ bottom: "s" }} color="inherit">
              Launch an EC2 instance or RDS database to attach containers to {vpc?.network_name}.
            </Box>
            <Button variant="primary" onClick={() => onNavigate("ec2-launch")}>
              Launch EC2 Instance
            </Button>
          </Box>
        }
        columnDefinitions={[
          { id: "type", header: "Service Type", cell: (r) => r.resource_type },
          { id: "name", header: "Resource Name", cell: (r) => r.name, isRowHeader: true },
          { id: "id", header: "Resource ID", cell: (r) => <code>{r.id.slice(0, 12)}</code> },
          {
            id: "status",
            header: "State",
            cell: (r) => (
              <StatusIndicator type={r.status === "running" ? "success" : "in-progress"}>
                {r.status}
              </StatusIndicator>
            ),
          },
          {
            id: "endpoint",
            header: "Endpoint / Route",
            cell: (r) => (r.endpoint ? <code>{r.endpoint}</code> : "-"),
          },
        ]}
      />
    </SpaceBetween>
  );
}
