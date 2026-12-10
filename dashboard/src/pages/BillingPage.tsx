import { useState } from "react";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import ColumnLayout from "@cloudscape-design/components/column-layout";
import Container from "@cloudscape-design/components/container";
import FormField from "@cloudscape-design/components/form-field";
import Header from "@cloudscape-design/components/header";
import Input from "@cloudscape-design/components/input";
import SpaceBetween from "@cloudscape-design/components/space-between";
import StatusIndicator from "@cloudscape-design/components/status-indicator";
import Table from "@cloudscape-design/components/table";

import { ApiError, BillingReport, api } from "../api/client";

interface BillingPageProps {
  billing: BillingReport | null;
  selectedMonth: string;
  loading: boolean;
  onMonthChange: (month: string) => Promise<void>;
  onNotify: (type: "success" | "error", content: string) => void;
}

export function BillingPage({
  billing,
  selectedMonth,
  loading,
  onMonthChange,
  onNotify,
}: BillingPageProps) {
  const [monthInput, setMonthInput] = useState(selectedMonth || billing?.month || "");

  const currency = billing?.currency ?? "USD";
  const rateEntries = Object.entries(billing?.hourly_rates ?? {});
  const byTypeRows = Object.entries(billing?.by_type ?? {}).map(([instanceType, costUsd]) => ({
    instanceType,
    hourlyRate: billing?.hourly_rates?.[instanceType] ?? 0,
    costUsd,
  }));

  async function handleApplyMonth() {
    await onMonthChange(monthInput.trim());
  }

  async function handleCsvExport() {
    try {
      const blob = await api.downloadBillingCsv(monthInput.trim() || billing?.month);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `minicloud-billing-${monthInput.trim() || billing?.month || "current"}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      onNotify("success", "Downloaded monthly billing CSV report.");
    } catch (err) {
      onNotify("error", err instanceof ApiError ? err.message : "CSV export failed.");
    }
  }

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Metered compute usage computed dynamically from [started_at, ended_at] runtime intervals and the live pricing catalog."
        actions={
          <SpaceBetween direction="horizontal" size="xs">
            <Button iconName="refresh" loading={loading} onClick={handleApplyMonth}>
              Refresh
            </Button>
            <Button variant="primary" iconName="download" onClick={handleCsvExport}>
              Download CSV Report
            </Button>
          </SpaceBetween>
        }
      >
        Billing &amp; Cost Management
      </Header>

      <Container header={<Header variant="h2">Billing Period &amp; Summary</Header>}>
        <SpaceBetween size="m">
          <div style={{ maxWidth: 320 }}>
            <FormField label="Billing Month (UTC)" description="Format: YYYY-MM">
              <SpaceBetween direction="horizontal" size="xs">
                <Input
                  value={monthInput}
                  onChange={({ detail }) => setMonthInput(detail.value)}
                  placeholder="YYYY-MM"
                />
                <Button onClick={handleApplyMonth}>Load</Button>
              </SpaceBetween>
            </FormField>
          </div>

          <ColumnLayout columns={4} variant="text-grid">
            <div>
              <Box variant="awsui-key-label">Billing Month</Box>
              <Box fontSize="heading-l" fontWeight="bold">
                {billing?.month ?? "-"}
              </Box>
            </div>
            <div>
              <Box variant="awsui-key-label">Total Cost ({currency})</Box>
              <Box fontSize="heading-l" fontWeight="bold">
                ${billing ? billing.total_cost_usd.toFixed(6) : "0.000000"}
              </Box>
            </div>
            <div>
              <Box variant="awsui-key-label">Total Runtime</Box>
              <Box fontSize="heading-l" fontWeight="bold">
                {billing ? `${billing.total_seconds.toFixed(1)}s` : "0.0s"}
              </Box>
            </div>
            <div>
              <Box variant="awsui-key-label">Active Price Catalog ({currency})</Box>
              <Box variant="small">
                {rateEntries.length > 0
                  ? rateEntries.map(([name, rate]) => `${name} $${rate.toFixed(2)}/hr`).join(" · ")
                  : "-"}
              </Box>
            </div>
          </ColumnLayout>
        </SpaceBetween>
      </Container>

      <Table
        header={
          <Header variant="h2" counter={`(${byTypeRows.length})`}>
            Cost by Instance Type
          </Header>
        }
        items={byTypeRows}
        empty="No instance-type spend recorded for this billing period."
        columnDefinitions={[
          { id: "type", header: "Instance Type", cell: (r) => <strong>{r.instanceType}</strong> },
          {
            id: "rate",
            header: `Catalog Rate (${currency}/hr)`,
            cell: (r) => `$${r.hourlyRate.toFixed(2)}`,
          },
          {
            id: "cost",
            header: `Total Spend (${currency})`,
            cell: (r) => `$${r.costUsd.toFixed(6)}`,
          },
        ]}
      />

      <Table
        header={
          <Header variant="h2" counter={`(${billing?.by_instance.length ?? 0})`}>
            Cost Breakdown by Instance
          </Header>
        }
        loading={loading}
        items={billing?.by_instance ?? []}
        empty="No compute usage recorded for this billing month."
        columnDefinitions={[
          {
            id: "name",
            header: "Instance Name",
            cell: (item) => <strong>{item.instance_name}</strong>,
          },
          {
            id: "type",
            header: "Type",
            cell: (item) => item.instance_type,
          },
          {
            id: "rate",
            header: "Hourly Rate",
            cell: (item) => `$${item.hourly_rate_usd.toFixed(2)}/hr`,
          },
          {
            id: "duration",
            header: "Runtime (seconds)",
            cell: (item) => item.duration_seconds.toFixed(1),
          },
          {
            id: "cost",
            header: `Cost (${currency})`,
            cell: (item) => `$${item.cost_usd.toFixed(6)}`,
          },
          {
            id: "state",
            header: "Metering State",
            cell: (item) =>
              item.still_running ? (
                <StatusIndicator type="success">Running (accruing)</StatusIndicator>
              ) : (
                <StatusIndicator type="stopped">Stopped / Terminated</StatusIndicator>
              ),
          },
        ]}
      />
    </SpaceBetween>
  );
}
