import { useMemo, useState } from "react";
import Badge from "@cloudscape-design/components/badge";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import Cards from "@cloudscape-design/components/cards";
import Header from "@cloudscape-design/components/header";
import Select from "@cloudscape-design/components/select";
import SpaceBetween from "@cloudscape-design/components/space-between";
import TextFilter from "@cloudscape-design/components/text-filter";

import { AwsServiceItem } from "../api/client";
import { AwsCategoryIcon, AwsServiceIcon, AwsServiceKey } from "../components/AwsIcons";
import { ConsoleRoute, hrefToRoute } from "../components/ConsoleLayout";

interface AllServicesPageProps {
  awsServices: AwsServiceItem[];
  onNavigate: (route: ConsoleRoute) => void;
}

const DEEP_ICON_MAP: Record<string, AwsServiceKey> = {
  ec2: "ec2",
  s3: "s3",
  iam: "iam",
  cloudwatch: "cloudwatch",
  vpc: "vpc",
  rds: "rds",
  lambda: "lambda",
  cloudtrail: "cloudtrail",
  budgets: "billing",
  "cost-explorer": "billing",
};

export function AllServicesPage({ awsServices, onNavigate }: AllServicesPageProps) {
  const [filterText, setFilterText] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string>("ALL");

  const categories = useMemo(() => {
    const seen = new Set<string>();
    for (const s of awsServices) {
      seen.add(s.category);
    }
    return Array.from(seen);
  }, [awsServices]);

  const categoryOptions = useMemo(
    () => [
      { label: `All ${categories.length} AWS Categories (${awsServices.length} services)`, value: "ALL" },
      ...categories.map((cat) => {
        const count = awsServices.filter((s) => s.category === cat).length;
        return { label: `${cat} (${count})`, value: cat };
      }),
    ],
    [awsServices, categories]
  );

  const filteredServices = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    return awsServices.filter((s) => {
      if (selectedCategory !== "ALL" && s.category !== selectedCategory) return false;
      if (!q) return true;
      return (
        s.name.toLowerCase().includes(q) ||
        s.short_name.toLowerCase().includes(q) ||
        s.category.toLowerCase().includes(q) ||
        s.description.toLowerCase().includes(q) ||
        s.slug.toLowerCase().includes(q)
      );
    });
  }, [awsServices, filterText, selectedCategory]);

  const openService = (svc: AwsServiceItem) => {
    const target = hrefToRoute(svc.console_route);
    if (target) {
      onNavigate(target);
    } else {
      onNavigate(`service:${svc.slug}`);
    }
  };

  return (
    <SpaceBetween size="l">
      <Header
        variant="h1"
        description={`Browse every AWS service across ${categories.length} official categories loaded live from PostgreSQL.`}
        counter={`(${filteredServices.length}/${awsServices.length})`}
        actions={
          <SpaceBetween direction="horizontal" size="xs">
            <Button onClick={() => onNavigate("ec2-launch")} variant="primary">
              Launch EC2 Instance
            </Button>
          </SpaceBetween>
        }
      >
        All AWS Services Directory
      </Header>

      <Cards
        items={filteredServices}
        trackBy="slug"
        cardsPerRow={[
          { cards: 1 },
          { minWidth: 500, cards: 2 },
          { minWidth: 860, cards: 3 },
        ]}
        filter={
          <SpaceBetween direction="horizontal" size="m">
            <div style={{ minWidth: 320, flex: 1 }}>
              <TextFilter
                filteringText={filterText}
                filteringPlaceholder="Search 220 AWS services (e.g., Bedrock, EKS, DynamoDB, Athena)..."
                onChange={({ detail }) => setFilterText(detail.filteringText)}
              />
            </div>
            <div style={{ minWidth: 280 }}>
              <Select
                selectedOption={
                  categoryOptions.find((o) => o.value === selectedCategory) ?? categoryOptions[0]
                }
                onChange={({ detail }) =>
                  setSelectedCategory(detail.selectedOption.value ?? "ALL")
                }
                options={categoryOptions}
              />
            </div>
          </SpaceBetween>
        }
        empty={
          <Box textAlign="center" color="inherit">
            <b>No matching services</b>
            <Box padding={{ bottom: "s" }} color="inherit">
              Clear your filter or choose another AWS category.
            </Box>
            <Button
              onClick={() => {
                setFilterText("");
                setSelectedCategory("ALL");
              }}
            >
              Reset filters
            </Button>
          </Box>
        }
        cardDefinition={{
          header: (item) => (
            <SpaceBetween direction="horizontal" size="s" alignItems="center">
              {DEEP_ICON_MAP[item.slug] ? (
                <AwsServiceIcon service={DEEP_ICON_MAP[item.slug]} size={32} />
              ) : (
                <AwsCategoryIcon category={item.category} size={32} />
              )}
              <div>
                <Button variant="inline-link" onClick={() => openService(item)}>
                  {item.name}
                </Button>
                <div>
                  <Badge color={item.has_deep_console ? "blue" : "grey"}>
                    {item.has_deep_console ? "Live Console" : "IaC Workbench"}
                  </Badge>{" "}
                  <Box variant="small" color="text-body-secondary" display="inline">
                    {item.category}
                  </Box>
                </div>
              </div>
            </SpaceBetween>
          ),
          sections: [
            {
              id: "description",
              content: (item) => item.description,
            },
            {
              id: "actions",
              content: (item) => (
                <Button variant="normal" onClick={() => openService(item)}>
                  {item.has_deep_console ? `Open ${item.short_name} Console` : `Manage ${item.short_name}`}
                </Button>
              ),
            },
          ],
        }}
      />
    </SpaceBetween>
  );
}
