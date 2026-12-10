import { useCallback, useEffect, useMemo, useState } from "react";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import Header from "@cloudscape-design/components/header";
import Select from "@cloudscape-design/components/select";
import SpaceBetween from "@cloudscape-design/components/space-between";
import StatusIndicator from "@cloudscape-design/components/status-indicator";
import Table from "@cloudscape-design/components/table";
import TextFilter from "@cloudscape-design/components/text-filter";

import { api, AuditEventItem, formatDateTime } from "../api/client";
import { AwsServiceIcon } from "../components/AwsIcons";

interface CloudTrailPageProps {
  onNotify: (type: "success" | "error" | "info", content: string) => void;
}

export function CloudTrailPage({ onNotify }: CloudTrailPageProps) {
  const [events, setEvents] = useState<AuditEventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [sourceFilter, setSourceFilter] = useState("ALL");
  const [searchText, setSearchText] = useState("");

  const loadEvents = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listCloudTrailEvents({
        event_source: sourceFilter === "ALL" ? undefined : sourceFilter,
        limit: 100,
      });
      setEvents(data);
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Failed to load CloudTrail events");
    } finally {
      setLoading(false);
    }
  }, [sourceFilter, onNotify]);

  useEffect(() => {
    void loadEvents();
  }, [loadEvents]);

  const sourceOptions = useMemo(() => {
    const sources = Array.from(new Set(events.map((e) => e.event_source)));
    return [
      { label: "All Event Sources", value: "ALL" },
      ...sources.map((s) => ({ label: s, value: s })),
    ];
  }, [events]);

  const filtered = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    if (!q) return events;
    return events.filter(
      (e) =>
        e.event_name.toLowerCase().includes(q) ||
        e.event_source.toLowerCase().includes(q) ||
        e.actor_email.toLowerCase().includes(q) ||
        e.resource_type.toLowerCase().includes(q) ||
        (e.resource_id ?? "").toLowerCase().includes(q)
    );
  }, [events, searchText]);

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description="Immutable PostgreSQL audit log of API calls across Auth, EC2, S3, RDS, Lambda, IAM, and Workbench services."
        actions={
          <Button iconName="refresh" onClick={() => void loadEvents()} loading={loading}>
            Refresh
          </Button>
        }
      >
        <SpaceBetween direction="horizontal" size="s" alignItems="center">
          <AwsServiceIcon service="cloudtrail" size={36} />
          <span>AWS CloudTrail — Event History</span>
        </SpaceBetween>
      </Header>

      <Table
        loading={loading}
        items={filtered}
        trackBy="id"
        header={<Header counter={`(${filtered.length})`}>Audit Events</Header>}
        filter={
          <SpaceBetween direction="horizontal" size="m">
            <div style={{ minWidth: 280, flex: 1 }}>
              <TextFilter
                filteringText={searchText}
                filteringPlaceholder="Filter by event name, actor, resource..."
                onChange={({ detail }) => setSearchText(detail.filteringText)}
              />
            </div>
            <div style={{ minWidth: 220 }}>
              <Select
                selectedOption={
                  sourceOptions.find((o) => o.value === sourceFilter) ?? sourceOptions[0]
                }
                onChange={({ detail }) => setSourceFilter(detail.selectedOption.value ?? "ALL")}
                options={sourceOptions}
              />
            </div>
          </SpaceBetween>
        }
        empty={<Box textAlign="center">No CloudTrail events recorded yet.</Box>}
        columnDefinitions={[
          { id: "time", header: "Event time", cell: (e) => formatDateTime(e.created_at) },
          { id: "source", header: "Event source", cell: (e) => <code>{e.event_source}</code> },
          { id: "name", header: "Event name", cell: (e) => e.event_name, isRowHeader: true },
          { id: "actor", header: "Actor", cell: (e) => e.actor_email },
          { id: "resource", header: "Resource type", cell: (e) => e.resource_type },
          {
            id: "resId",
            header: "Resource ID",
            cell: (e) => (e.resource_id ? <code>{e.resource_id.slice(0, 14)}</code> : "-"),
          },
          {
            id: "status",
            header: "Outcome",
            cell: (e) => (
              <StatusIndicator type={e.status === "success" ? "success" : "error"}>
                {e.status}
              </StatusIndicator>
            ),
          },
          { id: "ip", header: "Source IP", cell: (e) => e.source_ip },
        ]}
      />
    </SpaceBetween>
  );
}
