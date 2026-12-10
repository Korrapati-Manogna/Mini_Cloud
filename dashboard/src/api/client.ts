export interface User {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface AdminUserSummary {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
  max_instances: number;
  max_storage_mb: number;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface QuotaUsage {
  max_instances: number;
  active_instances: number;
  max_storage_mb: number;
  used_storage_bytes: number;
}

export interface ComputeInstance {
  id: string;
  user_id: string;
  name: string;
  instance_type: string;
  image: string;
  container_id: string | null;
  network_name: string | null;
  url: string | null;
  region_code: string | null;
  status: string;
  cpu_limit: number;
  memory_limit_mb: number;
  created_at: string;
  terminated_at: string | null;
}

export interface InstanceListResponse {
  items: ComputeInstance[];
  total: number;
}

export interface ProvisionJob {
  id: string;
  user_id: string;
  instance_id: string | null;
  action: "launch" | "stop" | "start" | "terminate" | string;
  status: "pending" | "running" | "succeeded" | "failed" | string;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface StorageObjectInfo {
  key: string;
  size_bytes: number;
  last_modified: string | null;
  etag: string | null;
}

export interface StorageListResponse {
  bucket_name: string;
  used_bytes: number;
  max_storage_mb: number;
  items: StorageObjectInfo[];
}

export interface BucketResponse {
  bucket_name: string;
  created: boolean;
}

export interface InstanceUsageSummary {
  instance_id: string;
  instance_name: string;
  instance_type: string;
  hourly_rate_usd: number;
  duration_seconds: number;
  cost_usd: number;
  still_running: boolean;
}

export interface BillingReport {
  month: string;
  currency: string;
  hourly_rates: Record<string, number>;
  total_seconds: number;
  total_cost_usd: number;
  by_type: Record<string, number>;
  by_instance: InstanceUsageSummary[];
}

export interface HealthResponse {
  status: string;
  replica: string;
}

export interface ReadyResponse {
  status: string;
  primary_db: boolean;
  read_db: boolean;
  redis: boolean;
  replica: string;
}

export interface RegionItem {
  code: string;
  name: string;
  availability_zone: string;
  endpoint_suffix: string;
  is_default: boolean;
  is_active: boolean;
}

export interface InstanceTypeCatalogItem {
  name: string;
  display_name: string;
  cpu_limit: number;
  memory_limit_mb: number;
  hourly_rate_usd: number;
  description: string;
  sort_order: number;
  is_active: boolean;
}

export interface ContainerImageItem {
  id: string;
  image_uri: string;
  display_name: string;
  description: string;
  default_command: string | null;
  is_default: boolean;
  is_active: boolean;
}

export interface PlatformDefaults {
  app_name: string;
  environment: string;
  currency: string;
  default_max_instances: number;
  default_max_storage_mb: number;
  access_token_expire_minutes: number;
  refresh_token_expire_days: number;
  rate_limit_requests: number;
  rate_limit_window_seconds: number;
  instance_name_pattern: string;
  docker_network_prefix: string;
  minio_bucket_prefix: string;
  instance_domain_suffix: string;
  telemetry_url?: string;
  grafana_url: string;
  prometheus_url: string;
}

export interface AwsServiceItem {
  slug: string;
  name: string;
  short_name: string;
  category: string;
  description: string;
  console_route: string;
  has_deep_console: boolean;
  primitive_type: string;
  blueprint?: AwsServiceBlueprint;
}

export interface AwsServiceCatalogResponse {
  total: number;
  categories: string[];
  items: AwsServiceItem[];
}

export interface ServiceResourceItem {
  id: string;
  service_slug: string;
  name: string;
  region_code: string;
  status: string;
  arn: string;
  config: Record<string, unknown>;
  tags: Record<string, string>;
  created_at: string;
}

export interface DynamoTableItem {
  id: string;
  name: string;
  partition_key: string;
  partition_key_type: "S" | "N";
  sort_key: string | null;
  sort_key_type: "S" | "N" | null;
  billing_mode: string;
  read_capacity: number;
  write_capacity: number;
  status: string;
  arn: string;
  created_at: string;
}

export interface DynamoRowItem {
  id: string;
  table_id: string;
  pk_value: string;
  sk_value: string;
  item: Record<string, unknown>;
  updated_at: string;
}

export interface SqsQueueItem {
  id: string;
  name: string;
  is_fifo: boolean;
  visibility_timeout_sec: number;
  retention_days: number;
  arn: string;
  url: string;
  message_count: number;
  created_at: string;
}

export interface SqsMessageItem {
  id: string;
  queue_id: string;
  body: string;
  attributes: Record<string, unknown>;
  message_group_id: string;
  receipt_handle: string;
  created_at: string;
}

export interface SnsTopicItem {
  id: string;
  name: string;
  display_name: string;
  is_fifo: boolean;
  arn: string;
  created_at: string;
}

export interface SnsSubscriptionItem {
  id: string;
  topic_id: string;
  protocol: "lambda" | "sqs" | "http" | "email";
  endpoint: string;
  status: string;
  arn: string;
  created_at: string;
}

export interface StepMachineItem {
  id: string;
  name: string;
  machine_type: "STANDARD" | "EXPRESS";
  definition: Record<string, unknown>;
  arn: string;
  created_at: string;
}

export interface StepExecutionItem {
  id: string;
  machine_id: string;
  name: string;
  status: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  trace: { state: string; type: string; status: string }[];
  duration_ms: number;
  created_at: string;
}

export interface EventBridgeRuleItem {
  id: string;
  name: string;
  event_bus_name: string;
  schedule_expression: string;
  event_pattern: Record<string, unknown>;
  target_type: "lambda" | "sqs" | "sns" | "log";
  target_id: string;
  state: string;
  invocations_count: number;
  arn: string;
  created_at: string;
}

export interface KmsKeyItem {
  id: string;
  alias: string;
  description: string;
  key_spec: string;
  key_state: string;
  rotation_enabled: boolean;
  arn: string;
  created_at: string;
}

export interface SecretItem {
  id: string;
  name: string;
  description: string;
  kms_key_id: string | null;
  version_id: string;
  rotation_count: number;
  last_rotated_at: string | null;
  arn: string;
  created_at: string;
}

export interface ApiGatewayRouteItem {
  id: string;
  api_id: string;
  method: string;
  path: string;
  target_type: string;
  target_ref: string;
  response_template: Record<string, unknown>;
  created_at: string;
}

export interface ApiGatewayItem {
  id: string;
  name: string;
  protocol: string;
  stage_name: string;
  description: string;
  arn: string;
  invoke_base_path: string;
  routes: ApiGatewayRouteItem[];
  created_at: string;
}

export interface Route53RecordItem {
  id: string;
  zone_id: string;
  record_name: string;
  record_type: string;
  ttl: number;
  values: string[];
  created_at: string;
}

export interface Route53ZoneItem {
  id: string;
  domain_name: string;
  is_private: boolean;
  comment: string;
  arn: string;
  records: Route53RecordItem[];
  created_at: string;
}

export interface CloudFrontItem {
  id: string;
  domain_name: string;
  origin_domain: string;
  origin_type: string;
  price_class: string;
  enabled: boolean;
  invalidation_count: number;
  last_invalidated_at: string | null;
  arn: string;
  created_at: string;
}

export interface EcsServiceItem {
  id: string;
  orchestrator: string;
  cluster_name: string;
  service_name: string;
  image_uri: string;
  desired_count: number;
  running_count: number;
  cpu_limit: number;
  memory_limit_mb: number;
  container_ids: string[];
  status: string;
  arn: string;
  created_at: string;
}

export interface EcrImageItem {
  repository: string;
  uri: string;
  source: string;
}

export interface CloudFormationStackItem {
  id: string;
  stack_name: string;
  template: Record<string, unknown>;
  parameters: Record<string, unknown>;
  outputs: Record<string, string>;
  created_resources: { logical_id: string; type: string; id: string; kind: string }[];
  status: string;
  arn: string;
  created_at: string;
}

export interface SsmParameterItem {
  id: string;
  name: string;
  param_type: string;
  value: string;
  version: number;
  arn: string;
  updated_at: string;
}

export interface SsmCommandRunItem {
  id: string;
  instance_id: string | null;
  command_text: string;
  status: string;
  output: string;
  created_at: string;
}

export interface BedrockInvocationItem {
  id: string;
  model_id: string;
  prompt: string;
  system_prompt: string;
  temperature: number;
  max_tokens: number;
  response_text: string;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  created_at: string;
}

export interface AuditEventItem {
  id: string;
  actor_email: string;
  event_source: string;
  event_name: string;
  resource_type: string;
  resource_id: string | null;
  source_ip: string;
  request_id: string | null;
  status: string;
  details_json: string;
  created_at: string;
}

export interface IamAccessKeyItem {
  id: string;
  access_key_id: string;
  description: string;
  is_active: boolean;
  last_used_at: string | null;
  created_at: string;
}

export interface IamAccessKeyCreated extends IamAccessKeyItem {
  secret_access_key: string;
}

export interface Ec2SnapshotItem {
  id: string;
  instance_id: string;
  name: string;
  image_tag: string;
  status: string;
  size_mb: number;
  created_at: string;
}

export interface ContainerLogsResponse {
  instance_id: string;
  container_id: string;
  logs: string;
}

export interface PresignedUrlResponse {
  key: string;
  url: string;
  expires_in_seconds: number;
}

export interface S3BackupItem {
  id: string;
  bucket_name: string;
  name: string;
  object_count: number;
  total_bytes: number;
  created_at: string;
}

export interface VpcAttachedResourceItem {
  resource_type: string;
  id: string;
  name: string;
  status: string;
  endpoint: string | null;
}

export interface VpcNetworkOverview {
  vpc_id: string;
  network_name: string;
  cidr_mode: string;
  isolation_policy: string;
  attached_resources: VpcAttachedResourceItem[];
}

export interface RdsDatabaseItem {
  id: string;
  name: string;
  engine: "postgres" | "redis";
  instance_type: string;
  db_name: string;
  username: string;
  container_id: string | null;
  network_name: string;
  endpoint: string | null;
  port: number;
  status: string;
  created_at: string;
}

export interface LambdaFunctionItem {
  id: string;
  name: string;
  runtime: "python3.12" | "nodejs22";
  handler: string;
  code: string;
  memory_mb: number;
  timeout_sec: number;
  created_at: string;
}

export interface LambdaInvocationItem {
  id: string;
  function_id: string;
  status: string;
  duration_ms: number;
  output: string;
  error_message: string | null;
  created_at: string;
}

export interface CloudWatchAlarmItem {
  id: string;
  name: string;
  metric_name:
    | "active_instances"
    | "failed_jobs"
    | "rds_databases"
    | "lambda_invocations"
    | "dynamo_tables"
    | "sqs_messages"
    | "ecs_services"
    | "bedrock_invocations";
  comparison: "gt" | "gte" | "lt";
  threshold: number;
  state: string;
  last_value: number | null;
  last_evaluated_at: string | null;
  created_at: string;
}

export interface AwsBlueprintField {
  name: string;
  label: string;
  type: "text" | "number" | "select" | "boolean" | "json";
  default_value: string | number | boolean;
  options: string[];
  helper: string;
  required: boolean;
}

export interface AwsBlueprintAction {
  id: string;
  label: string;
  target_status: string;
  event_name: string;
}

export interface AwsBlueprintTab {
  id: string;
  label: string;
  kind: string;
}

export interface AwsServiceBlueprint {
  service_slug: string;
  name: string;
  short_name: string;
  category: string;
  console_route: string;
  has_deep_console: boolean;
  global_service: boolean;
  arn_pattern: string;
  resource_type: string;
  resource_label: string;
  tabs: AwsBlueprintTab[];
  fields: AwsBlueprintField[];
  actions: AwsBlueprintAction[];
  metrics: { namespace: string; metric_names: string[] };
  cli_commands: string[];
  terraform_type: string;
  cloudformation_type: string;
}

export interface PlatformCatalog {
  defaults: PlatformDefaults;
  regions: RegionItem[];
  instance_types: InstanceTypeCatalogItem[];
  images: ContainerImageItem[];
}

export interface TelemetrySummary {
  replica: string;
  active_instances_total: number;
  active_instances_by_type: Record<string, number>;
  celery_queue_length: number;
  jobs_by_status: Record<string, number>;
  total_users: number;
  telemetry_url?: string;
  grafana_url: string;
  prometheus_url: string;
}

export interface AwsServiceItem {
  slug: string;
  name: string;
  short_name: string;
  category: string;
  description: string;
  console_route: string;
  has_deep_console: boolean;
  primitive_type: string;
  blueprint?: AwsServiceBlueprint;
}

export interface AwsServiceCatalogResponse {
  total: number;
  categories: string[];
  items: AwsServiceItem[];
}

export interface ServiceResourceItem {
  id: string;
  service_slug: string;
  name: string;
  region_code: string;
  status: string;
  arn: string;
  config: Record<string, unknown>;
  tags: Record<string, string>;
  created_at: string;
}

export interface DynamoTableItem {
  id: string;
  name: string;
  partition_key: string;
  partition_key_type: "S" | "N";
  sort_key: string | null;
  sort_key_type: "S" | "N" | null;
  billing_mode: string;
  read_capacity: number;
  write_capacity: number;
  status: string;
  arn: string;
  created_at: string;
}

export interface DynamoRowItem {
  id: string;
  table_id: string;
  pk_value: string;
  sk_value: string;
  item: Record<string, unknown>;
  updated_at: string;
}

export interface SqsQueueItem {
  id: string;
  name: string;
  is_fifo: boolean;
  visibility_timeout_sec: number;
  retention_days: number;
  arn: string;
  url: string;
  message_count: number;
  created_at: string;
}

export interface SqsMessageItem {
  id: string;
  queue_id: string;
  body: string;
  attributes: Record<string, unknown>;
  message_group_id: string;
  receipt_handle: string;
  created_at: string;
}

export interface SnsTopicItem {
  id: string;
  name: string;
  display_name: string;
  is_fifo: boolean;
  arn: string;
  created_at: string;
}

export interface SnsSubscriptionItem {
  id: string;
  topic_id: string;
  protocol: "lambda" | "sqs" | "http" | "email";
  endpoint: string;
  status: string;
  arn: string;
  created_at: string;
}

export interface StepMachineItem {
  id: string;
  name: string;
  machine_type: "STANDARD" | "EXPRESS";
  definition: Record<string, unknown>;
  arn: string;
  created_at: string;
}

export interface StepExecutionItem {
  id: string;
  machine_id: string;
  name: string;
  status: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  trace: { state: string; type: string; status: string }[];
  duration_ms: number;
  created_at: string;
}

export interface EventBridgeRuleItem {
  id: string;
  name: string;
  event_bus_name: string;
  schedule_expression: string;
  event_pattern: Record<string, unknown>;
  target_type: "lambda" | "sqs" | "sns" | "log";
  target_id: string;
  state: string;
  invocations_count: number;
  arn: string;
  created_at: string;
}

export interface KmsKeyItem {
  id: string;
  alias: string;
  description: string;
  key_spec: string;
  key_state: string;
  rotation_enabled: boolean;
  arn: string;
  created_at: string;
}

export interface SecretItem {
  id: string;
  name: string;
  description: string;
  kms_key_id: string | null;
  version_id: string;
  rotation_count: number;
  last_rotated_at: string | null;
  arn: string;
  created_at: string;
}

export interface ApiGatewayRouteItem {
  id: string;
  api_id: string;
  method: string;
  path: string;
  target_type: string;
  target_ref: string;
  response_template: Record<string, unknown>;
  created_at: string;
}

export interface ApiGatewayItem {
  id: string;
  name: string;
  protocol: string;
  stage_name: string;
  description: string;
  arn: string;
  invoke_base_path: string;
  routes: ApiGatewayRouteItem[];
  created_at: string;
}

export interface Route53RecordItem {
  id: string;
  zone_id: string;
  record_name: string;
  record_type: string;
  ttl: number;
  values: string[];
  created_at: string;
}

export interface Route53ZoneItem {
  id: string;
  domain_name: string;
  is_private: boolean;
  comment: string;
  arn: string;
  records: Route53RecordItem[];
  created_at: string;
}

export interface CloudFrontItem {
  id: string;
  domain_name: string;
  origin_domain: string;
  origin_type: string;
  price_class: string;
  enabled: boolean;
  invalidation_count: number;
  last_invalidated_at: string | null;
  arn: string;
  created_at: string;
}

export interface EcsServiceItem {
  id: string;
  orchestrator: string;
  cluster_name: string;
  service_name: string;
  image_uri: string;
  desired_count: number;
  running_count: number;
  cpu_limit: number;
  memory_limit_mb: number;
  container_ids: string[];
  status: string;
  arn: string;
  created_at: string;
}

export interface EcrImageItem {
  repository: string;
  uri: string;
  source: string;
}

export interface CloudFormationStackItem {
  id: string;
  stack_name: string;
  template: Record<string, unknown>;
  parameters: Record<string, unknown>;
  outputs: Record<string, string>;
  created_resources: { logical_id: string; type: string; id: string; kind: string }[];
  status: string;
  arn: string;
  created_at: string;
}

export interface SsmParameterItem {
  id: string;
  name: string;
  param_type: string;
  value: string;
  version: number;
  arn: string;
  updated_at: string;
}

export interface SsmCommandRunItem {
  id: string;
  instance_id: string | null;
  command_text: string;
  status: string;
  output: string;
  created_at: string;
}

export interface BedrockInvocationItem {
  id: string;
  model_id: string;
  prompt: string;
  system_prompt: string;
  temperature: number;
  max_tokens: number;
  response_text: string;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  created_at: string;
}

export interface AuditEventItem {
  id: string;
  actor_email: string;
  event_source: string;
  event_name: string;
  resource_type: string;
  resource_id: string | null;
  source_ip: string;
  request_id: string | null;
  status: string;
  details_json: string;
  created_at: string;
}

export interface IamAccessKeyItem {
  id: string;
  access_key_id: string;
  description: string;
  is_active: boolean;
  last_used_at: string | null;
  created_at: string;
}

export interface IamAccessKeyCreated extends IamAccessKeyItem {
  secret_access_key: string;
}

export interface Ec2SnapshotItem {
  id: string;
  instance_id: string;
  name: string;
  image_tag: string;
  status: string;
  size_mb: number;
  created_at: string;
}

export interface ContainerLogsResponse {
  instance_id: string;
  container_id: string;
  logs: string;
}

export interface PresignedUrlResponse {
  key: string;
  url: string;
  expires_in_seconds: number;
}

export interface S3BackupItem {
  id: string;
  bucket_name: string;
  name: string;
  object_count: number;
  total_bytes: number;
  created_at: string;
}

export interface VpcAttachedResourceItem {
  resource_type: string;
  id: string;
  name: string;
  status: string;
  endpoint: string | null;
}

export interface VpcNetworkOverview {
  vpc_id: string;
  network_name: string;
  cidr_mode: string;
  isolation_policy: string;
  attached_resources: VpcAttachedResourceItem[];
}

export interface RdsDatabaseItem {
  id: string;
  name: string;
  engine: "postgres" | "redis";
  instance_type: string;
  db_name: string;
  username: string;
  container_id: string | null;
  network_name: string;
  endpoint: string | null;
  port: number;
  status: string;
  created_at: string;
}

export interface LambdaFunctionItem {
  id: string;
  name: string;
  runtime: "python3.12" | "nodejs22";
  handler: string;
  code: string;
  memory_mb: number;
  timeout_sec: number;
  created_at: string;
}

export interface LambdaInvocationItem {
  id: string;
  function_id: string;
  status: string;
  duration_ms: number;
  output: string;
  error_message: string | null;
  created_at: string;
}

export interface CloudWatchAlarmItem {
  id: string;
  name: string;
  metric_name:
    | "active_instances"
    | "failed_jobs"
    | "rds_databases"
    | "lambda_invocations"
    | "dynamo_tables"
    | "sqs_messages"
    | "ecs_services"
    | "bedrock_invocations";
  comparison: "gt" | "gte" | "lt";
  threshold: number;
  state: string;
  last_value: number | null;
  last_evaluated_at: string | null;
  created_at: string;
}

export interface AwsBlueprintField {
  name: string;
  label: string;
  type: "text" | "number" | "select" | "boolean" | "json";
  default_value: string | number | boolean;
  options: string[];
  helper: string;
  required: boolean;
}

export interface AwsBlueprintAction {
  id: string;
  label: string;
  target_status: string;
  event_name: string;
}

export interface AwsBlueprintTab {
  id: string;
  label: string;
  kind: string;
}

export interface AwsServiceBlueprint {
  service_slug: string;
  name: string;
  short_name: string;
  category: string;
  console_route: string;
  has_deep_console: boolean;
  global_service: boolean;
  arn_pattern: string;
  resource_type: string;
  resource_label: string;
  tabs: AwsBlueprintTab[];
  fields: AwsBlueprintField[];
  actions: AwsBlueprintAction[];
  metrics: { namespace: string; metric_names: string[] };
  cli_commands: string[];
  terraform_type: string;
  cloudformation_type: string;
}

export class ApiError extends Error {
  status: number;
  errorCode?: string;
  retryAfter?: string | null;

  constructor(message: string, status: number, errorCode?: string, retryAfter?: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.errorCode = errorCode;
    this.retryAfter = retryAfter;
  }
}

const ACCESS_KEY = "minicloud_access_token";
const REFRESH_KEY = "minicloud_refresh_token";

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_KEY);
}

export function setTokens(tokens: TokenResponse): void {
  localStorage.setItem(ACCESS_KEY, tokens.access_token);
  localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

async function tryRefreshToken(): Promise<boolean> {
  const refreshToken = localStorage.getItem(REFRESH_KEY);
  if (!refreshToken) return false;
  try {
    const res = await fetch("/auth/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) {
      clearTokens();
      return false;
    }
    const tokens = (await res.json()) as TokenResponse;
    setTokens(tokens);
    return true;
  } catch {
    return false;
  }
}

async function rawFetch(
  path: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<Response> {
  const isFormData = options.body instanceof FormData;
  const headers: Record<string, string> = isFormData
    ? {}
    : { "Content-Type": "application/json" };

  if (options.headers) {
    Object.assign(headers, options.headers as Record<string, string>);
  }

  const token = getAccessToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(path, { ...options, headers });
  if (response.status === 401 && retryOn401 && localStorage.getItem(REFRESH_KEY)) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      return rawFetch(path, options, false);
    }
  }
  return response;
}

async function requestJson<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await rawFetch(path, options);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    let errorCode: string | undefined;
    try {
      const payload = (await res.json()) as { detail?: string; error_code?: string };
      if (payload.detail) detail = payload.detail;
      errorCode = payload.error_code;
    } catch {
      // keep generic error detail
    }
    throw new ApiError(detail, res.status, errorCode, res.headers.get("Retry-After"));
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  getCatalog(includeInactive = false): Promise<PlatformCatalog> {
    const suffix = includeInactive ? "?include_inactive=true" : "";
    return requestJson<PlatformCatalog>(`/catalog${suffix}`);
  },

  getTelemetry(): Promise<TelemetrySummary> {
    return requestJson<TelemetrySummary>("/platform/telemetry");
  },

  createRegion(payload: {
    code: string;
    name: string;
    availability_zone: string;
    endpoint_suffix: string;
    is_default: boolean;
  }): Promise<RegionItem> {
    return requestJson<RegionItem>("/catalog/regions", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  createInstanceType(payload: {
    name: string;
    display_name: string;
    cpu_limit: number;
    memory_limit_mb: number;
    hourly_rate_usd: number;
    description: string;
    sort_order: number;
  }): Promise<InstanceTypeCatalogItem> {
    return requestJson<InstanceTypeCatalogItem>("/catalog/instance-types", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateInstanceType(
    name: string,
    payload: Partial<Omit<InstanceTypeCatalogItem, "name" | "sort_order">>
  ): Promise<InstanceTypeCatalogItem> {
    return requestJson<InstanceTypeCatalogItem>(`/catalog/instance-types/${name}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  createContainerImage(payload: {
    image_uri: string;
    display_name: string;
    description: string;
    default_command?: string | null;
    is_default: boolean;
  }): Promise<ContainerImageItem> {
    return requestJson<ContainerImageItem>("/catalog/images", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  deactivateContainerImage(imageId: string): Promise<void> {
    return requestJson<void>(`/catalog/images/${imageId}`, { method: "DELETE" });
  },

  signup(email: string, password: string): Promise<User> {
    return requestJson<User>("/auth/signup", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },

  async login(email: string, password: string): Promise<TokenResponse> {
    const tokens = await requestJson<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setTokens(tokens);
    return tokens;
  },

  me(): Promise<User> {
    return requestJson<User>("/auth/me");
  },

  getQuota(): Promise<QuotaUsage> {
    return requestJson<QuotaUsage>("/auth/quota");
  },

  listUsers(): Promise<AdminUserSummary[]> {
    return requestJson<AdminUserSummary[]>("/auth/users");
  },

  updateUserIam(
    userId: string,
    payload: { role?: "user" | "admin"; is_active?: boolean }
  ): Promise<User> {
    return requestJson<User>(`/auth/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  updateUserQuota(
    userId: string,
    payload: { max_instances?: number; max_storage_mb?: number }
  ): Promise<QuotaUsage> {
    return requestJson<QuotaUsage>(`/auth/users/${userId}/quota`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  listInstances(includeAll = false): Promise<InstanceListResponse> {
    const suffix = includeAll ? "?include_all=true" : "";
    return requestJson<InstanceListResponse>(`/instances${suffix}`);
  },

  launchInstance(payload: {
    name: string;
    instance_type: string;
    image?: string;
    region_code?: string;
  }): Promise<ProvisionJob> {
    return requestJson<ProvisionJob>("/instances", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  stopInstance(id: string): Promise<ProvisionJob> {
    return requestJson<ProvisionJob>(`/instances/${id}/stop`, { method: "POST" });
  },

  startInstance(id: string): Promise<ProvisionJob> {
    return requestJson<ProvisionJob>(`/instances/${id}/start`, { method: "POST" });
  },

  terminateInstance(id: string): Promise<ProvisionJob> {
    return requestJson<ProvisionJob>(`/instances/${id}`, { method: "DELETE" });
  },

  rebootInstance(id: string): Promise<ProvisionJob> {
    return requestJson<ProvisionJob>(`/instances/${id}/reboot`, { method: "POST" });
  },

  getInstanceLogs(id: string, tail = 100): Promise<ContainerLogsResponse> {
    return requestJson<ContainerLogsResponse>(`/instances/${id}/logs?tail=${tail}`);
  },

  createInstanceSnapshot(id: string, name: string): Promise<Ec2SnapshotItem> {
    return requestJson<Ec2SnapshotItem>(`/instances/${id}/snapshots`, {
      method: "POST",
      body: JSON.stringify({ name }),
    });
  },

  listSnapshots(): Promise<Ec2SnapshotItem[]> {
    return requestJson<Ec2SnapshotItem[]>("/instances/snapshots");
  },

  listAwsServices(params?: { category?: string; q?: string }): Promise<AwsServiceCatalogResponse> {
    const sp = new URLSearchParams();
    if (params?.category) sp.set("category", params.category);
    if (params?.q) sp.set("q", params.q);
    const qs = sp.toString();
    return requestJson<AwsServiceCatalogResponse>(`/aws-services${qs ? `?${qs}` : ""}`);
  },

  listServiceResources(slug: string): Promise<ServiceResourceItem[]> {
    return requestJson<ServiceResourceItem[]>(
      `/aws-services/${encodeURIComponent(slug)}/resources`
    );
  },

  createServiceResource(
    slug: string,
    payload: {
      name: string;
      region_code: string;
      config: Record<string, unknown>;
      tags: Record<string, string>;
    }
  ): Promise<ServiceResourceItem> {
    return requestJson<ServiceResourceItem>(
      `/aws-services/${encodeURIComponent(slug)}/resources`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  deleteServiceResource(slug: string, resourceId: string): Promise<void> {
    return requestJson<void>(
      `/aws-services/${encodeURIComponent(slug)}/resources/${resourceId}`,
      { method: "DELETE" }
    );
  },

  listIamKeys(): Promise<IamAccessKeyItem[]> {
    return requestJson<IamAccessKeyItem[]>("/auth/keys");
  },

  createIamKey(description: string): Promise<IamAccessKeyCreated> {
    return requestJson<IamAccessKeyCreated>("/auth/keys", {
      method: "POST",
      body: JSON.stringify({ description }),
    });
  },

  deleteIamKey(keyId: string): Promise<void> {
    return requestJson<void>(`/auth/keys/${keyId}`, { method: "DELETE" });
  },

  getVpcOverview(): Promise<VpcNetworkOverview> {
    return requestJson<VpcNetworkOverview>("/vpc/networks");
  },

  listRdsDatabases(): Promise<RdsDatabaseItem[]> {
    return requestJson<RdsDatabaseItem[]>("/rds/databases");
  },

  createRdsDatabase(payload: {
    name: string;
    engine: "postgres" | "redis";
    instance_type: string;
    db_name: string;
    username: string;
    password: string;
  }): Promise<RdsDatabaseItem> {
    return requestJson<RdsDatabaseItem>("/rds/databases", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  deleteRdsDatabase(dbId: string): Promise<void> {
    return requestJson<void>(`/rds/databases/${dbId}`, { method: "DELETE" });
  },

  listLambdaFunctions(): Promise<LambdaFunctionItem[]> {
    return requestJson<LambdaFunctionItem[]>("/lambda/functions");
  },

  createLambdaFunction(payload: {
    name: string;
    runtime: "python3.12" | "nodejs22";
    handler: string;
    code: string;
    memory_mb: number;
    timeout_sec: number;
  }): Promise<LambdaFunctionItem> {
    return requestJson<LambdaFunctionItem>("/lambda/functions", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  invokeLambdaFunction(fnId: string, payload: Record<string, unknown>): Promise<LambdaInvocationItem> {
    return requestJson<LambdaInvocationItem>(`/lambda/functions/${fnId}/invoke`, {
      method: "POST",
      body: JSON.stringify({ payload }),
    });
  },

  listLambdaInvocations(fnId: string): Promise<LambdaInvocationItem[]> {
    return requestJson<LambdaInvocationItem[]>(`/lambda/functions/${fnId}/invocations`);
  },

  deleteLambdaFunction(fnId: string): Promise<void> {
    return requestJson<void>(`/lambda/functions/${fnId}`, { method: "DELETE" });
  },

  listCloudTrailEvents(params?: { event_source?: string; limit?: number }): Promise<AuditEventItem[]> {
    const sp = new URLSearchParams();
    if (params?.event_source) sp.set("event_source", params.event_source);
    if (params?.limit) sp.set("limit", String(params.limit));
    const qs = sp.toString();
    return requestJson<AuditEventItem[]>(`/cloudtrail/events${qs ? `?${qs}` : ""}`);
  },

  listCloudWatchAlarms(): Promise<CloudWatchAlarmItem[]> {
    return requestJson<CloudWatchAlarmItem[]>("/cloudwatch/alarms");
  },

  createCloudWatchAlarm(payload: {
    name: string;
    metric_name: CloudWatchAlarmItem["metric_name"];
    comparison: "gt" | "gte" | "lt";
    threshold: number;
  }): Promise<CloudWatchAlarmItem> {
    return requestJson<CloudWatchAlarmItem>("/cloudwatch/alarms", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  evaluateCloudWatchAlarms(): Promise<CloudWatchAlarmItem[]> {
    return requestJson<CloudWatchAlarmItem[]>("/cloudwatch/alarms/evaluate", { method: "POST" });
  },

  deleteCloudWatchAlarm(alarmId: string): Promise<void> {
    return requestJson<void>(`/cloudwatch/alarms/${alarmId}`, { method: "DELETE" });
  },

  listJobs(): Promise<ProvisionJob[]> {
    return requestJson<ProvisionJob[]>("/jobs");
  },

  getJob(id: string): Promise<ProvisionJob> {
    return requestJson<ProvisionJob>(`/jobs/${id}`);
  },

  createBucket(): Promise<BucketResponse> {
    return requestJson<BucketResponse>("/storage/bucket", { method: "POST" });
  },

  listObjects(): Promise<StorageListResponse> {
    return requestJson<StorageListResponse>("/storage/objects");
  },

  uploadObject(file: File, customKey?: string): Promise<StorageObjectInfo> {
    const formData = new FormData();
    formData.append("file", file);
    if (customKey && customKey.trim()) {
      formData.append("key", customKey.trim());
    }
    return requestJson<StorageObjectInfo>("/storage/objects", {
      method: "POST",
      body: formData,
    });
  },

  async downloadObject(key: string): Promise<Blob> {
    const encoded = key.split("/").map(encodeURIComponent).join("/");
    const res = await rawFetch(`/storage/objects/${encoded}`);
    if (!res.ok) {
      throw new ApiError("Failed to download object", res.status);
    }
    return res.blob();
  },

  deleteObject(key: string): Promise<void> {
    const encoded = key.split("/").map(encodeURIComponent).join("/");
    return requestJson<void>(`/storage/objects/${encoded}`, { method: "DELETE" });
  },

  presignObject(key: string, expires = 3600): Promise<PresignedUrlResponse> {
    const sp = new URLSearchParams({ key, expires: String(expires) });
    return requestJson<PresignedUrlResponse>(`/storage/presign?${sp.toString()}`);
  },

  listStorageBackups(): Promise<S3BackupItem[]> {
    return requestJson<S3BackupItem[]>("/storage/backups");
  },

  createStorageBackup(name: string): Promise<S3BackupItem> {
    return requestJson<S3BackupItem>("/storage/backups", {
      method: "POST",
      body: JSON.stringify({ name }),
    });
  },

  getBillingUsage(month?: string): Promise<BillingReport> {
    const query = month ? `?month=${encodeURIComponent(month)}` : "";
    return requestJson<BillingReport>(`/billing/usage${query}`);
  },

  async downloadBillingCsv(month?: string): Promise<Blob> {
    const params = new URLSearchParams({ export: "csv" });
    if (month) params.set("month", month);
    const res = await rawFetch(`/billing/report?${params.toString()}`);
    if (!res.ok) {
      throw new ApiError("Failed to export billing CSV", res.status);
    }
    return res.blob();
  },

  async healthz(): Promise<HealthResponse> {
    return requestJson<HealthResponse>("/healthz");
  },

  async readyz(): Promise<ReadyResponse> {
    const res = await rawFetch("/readyz");
    return (await res.json()) as ReadyResponse;
  },

  runServiceResourceAction(
    slug: string,
    resourceId: string,
    actionId: string,
    parameters: Record<string, string | number | boolean> = {}
  ): Promise<ServiceResourceItem> {
    return requestJson<ServiceResourceItem>(
      `/aws-services/${encodeURIComponent(slug)}/resources/${resourceId}/action`,
      { method: "POST", body: JSON.stringify({ action_id: actionId, parameters }) }
    );
  },

  // Phase 8 Multi-Engine APIs
  listDynamoTables(): Promise<DynamoTableItem[]> {
    return requestJson<DynamoTableItem[]>("/dynamodb/tables");
  },
  createDynamoTable(payload: {
    name: string;
    partition_key: string;
    partition_key_type: "S" | "N";
    sort_key?: string | null;
    sort_key_type?: "S" | "N" | null;
    billing_mode: string;
  }): Promise<DynamoTableItem> {
    return requestJson<DynamoTableItem>("/dynamodb/tables", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  deleteDynamoTable(id: string): Promise<void> {
    return requestJson<void>(`/dynamodb/tables/${id}`, { method: "DELETE" });
  },
  listDynamoItems(tableId: string, pk?: string): Promise<DynamoRowItem[]> {
    const q = pk ? `?pk=${encodeURIComponent(pk)}` : "";
    return requestJson<DynamoRowItem[]>(`/dynamodb/tables/${tableId}/items${q}`);
  },
  putDynamoItem(tableId: string, item: Record<string, unknown>): Promise<DynamoRowItem> {
    return requestJson<DynamoRowItem>(`/dynamodb/tables/${tableId}/items`, {
      method: "POST",
      body: JSON.stringify({ item }),
    });
  },
  deleteDynamoItem(tableId: string, itemId: string): Promise<void> {
    return requestJson<void>(`/dynamodb/tables/${tableId}/items/${itemId}`, { method: "DELETE" });
  },

  listSqsQueues(): Promise<SqsQueueItem[]> {
    return requestJson<SqsQueueItem[]>("/sqs/queues");
  },
  createSqsQueue(payload: {
    name: string;
    is_fifo: boolean;
    visibility_timeout_sec: number;
  }): Promise<SqsQueueItem> {
    return requestJson<SqsQueueItem>("/sqs/queues", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  sendSqsMessage(queueId: string, body: string): Promise<SqsMessageItem> {
    return requestJson<SqsMessageItem>(`/sqs/queues/${queueId}/messages`, {
      method: "POST",
      body: JSON.stringify({ body }),
    });
  },
  receiveSqsMessages(queueId: string, deleteOnRead = false): Promise<SqsMessageItem[]> {
    return requestJson<SqsMessageItem[]>(
      `/sqs/queues/${queueId}/receive?max_messages=10&delete_on_read=${String(deleteOnRead)}`,
      { method: "POST" }
    );
  },
  purgeSqsQueue(queueId: string): Promise<void> {
    return requestJson<void>(`/sqs/queues/${queueId}/purge`, { method: "POST" });
  },
  deleteSqsQueue(queueId: string): Promise<void> {
    return requestJson<void>(`/sqs/queues/${queueId}`, { method: "DELETE" });
  },

  listSnsTopics(): Promise<SnsTopicItem[]> {
    return requestJson<SnsTopicItem[]>("/sns/topics");
  },
  createSnsTopic(payload: { name: string; display_name: string; is_fifo: boolean }): Promise<SnsTopicItem> {
    return requestJson<SnsTopicItem>("/sns/topics", { method: "POST", body: JSON.stringify(payload) });
  },
  listSnsSubscriptions(topicId: string): Promise<SnsSubscriptionItem[]> {
    return requestJson<SnsSubscriptionItem[]>(`/sns/topics/${topicId}/subscriptions`);
  },
  subscribeSnsTopic(
    topicId: string,
    payload: { protocol: "lambda" | "sqs" | "http" | "email"; endpoint: string }
  ): Promise<SnsSubscriptionItem> {
    return requestJson<SnsSubscriptionItem>(`/sns/topics/${topicId}/subscriptions`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  publishSnsMessage(topicId: string, subject: string, message: string): Promise<Record<string, unknown>> {
    return requestJson<Record<string, unknown>>(`/sns/topics/${topicId}/publish`, {
      method: "POST",
      body: JSON.stringify({ subject, message }),
    });
  },
  deleteSnsTopic(topicId: string): Promise<void> {
    return requestJson<void>(`/sns/topics/${topicId}`, { method: "DELETE" });
  },

  listStepMachines(): Promise<StepMachineItem[]> {
    return requestJson<StepMachineItem[]>("/step-functions/machines");
  },
  createStepMachine(payload: {
    name: string;
    machine_type: "STANDARD" | "EXPRESS";
    definition: Record<string, unknown>;
  }): Promise<StepMachineItem> {
    return requestJson<StepMachineItem>("/step-functions/machines", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  listStepExecutions(machineId: string): Promise<StepExecutionItem[]> {
    return requestJson<StepExecutionItem[]>(`/step-functions/machines/${machineId}/executions`);
  },
  startStepExecution(
    machineId: string,
    name: string,
    input: Record<string, unknown>
  ): Promise<StepExecutionItem> {
    return requestJson<StepExecutionItem>(`/step-functions/machines/${machineId}/executions`, {
      method: "POST",
      body: JSON.stringify({ name, input }),
    });
  },
  deleteStepMachine(machineId: string): Promise<void> {
    return requestJson<void>(`/step-functions/machines/${machineId}`, { method: "DELETE" });
  },

  listEventRules(): Promise<EventBridgeRuleItem[]> {
    return requestJson<EventBridgeRuleItem[]>("/eventbridge/rules");
  },
  createEventRule(payload: {
    name: string;
    event_bus_name: string;
    schedule_expression: string;
    event_pattern: Record<string, unknown>;
    target_type: "lambda" | "sqs" | "sns" | "log";
    target_id: string;
  }): Promise<EventBridgeRuleItem> {
    return requestJson<EventBridgeRuleItem>("/eventbridge/rules", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  putEventBridgeEvent(payload: {
    source: string;
    detail_type: string;
    detail: Record<string, unknown>;
  }): Promise<{ event_id: string; matched_rules: string[] }> {
    return requestJson<{ event_id: string; matched_rules: string[] }>("/eventbridge/events", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  deleteEventRule(id: string): Promise<void> {
    return requestJson<void>(`/eventbridge/rules/${id}`, { method: "DELETE" });
  },

  listKmsKeys(): Promise<KmsKeyItem[]> {
    return requestJson<KmsKeyItem[]>("/kms/keys");
  },
  createKmsKey(alias: string, description: string): Promise<KmsKeyItem> {
    return requestJson<KmsKeyItem>("/kms/keys", {
      method: "POST",
      body: JSON.stringify({ alias, description }),
    });
  },
  encryptKms(keyId: string, plaintext: string): Promise<{ key_id: string; ciphertext: string }> {
    return requestJson<{ key_id: string; ciphertext: string }>(`/kms/keys/${keyId}/encrypt`, {
      method: "POST",
      body: JSON.stringify({ plaintext }),
    });
  },
  decryptKms(keyId: string, ciphertext: string): Promise<{ key_id: string; plaintext: string }> {
    return requestJson<{ key_id: string; plaintext: string }>(`/kms/keys/${keyId}/decrypt`, {
      method: "POST",
      body: JSON.stringify({ ciphertext }),
    });
  },
  rotateKmsKey(keyId: string): Promise<KmsKeyItem> {
    return requestJson<KmsKeyItem>(`/kms/keys/${keyId}/rotate`, { method: "POST" });
  },
  deleteKmsKey(keyId: string): Promise<void> {
    return requestJson<void>(`/kms/keys/${keyId}`, { method: "DELETE" });
  },

  listSecrets(): Promise<SecretItem[]> {
    return requestJson<SecretItem[]>("/secrets");
  },
  createSecret(payload: {
    name: string;
    description: string;
    secret_value: string;
    kms_key_id?: string | null;
  }): Promise<SecretItem> {
    return requestJson<SecretItem>("/secrets", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  getSecretValue(secretId: string): Promise<{ id: string; name: string; version_id: string; secret_value: string; arn: string }> {
    return requestJson(`/secrets/${secretId}/value`);
  },
  rotateSecret(secretId: string, newValue?: string): Promise<SecretItem> {
    return requestJson<SecretItem>(`/secrets/${secretId}/rotate`, {
      method: "POST",
      body: JSON.stringify({ new_value: newValue || null }),
    });
  },
  deleteSecret(secretId: string): Promise<void> {
    return requestJson<void>(`/secrets/${secretId}`, { method: "DELETE" });
  },

  listApiGateways(): Promise<ApiGatewayItem[]> {
    return requestJson<ApiGatewayItem[]>("/apigw/apis");
  },
  createApiGateway(payload: {
    name: string;
    protocol: "HTTP" | "REST";
    stage_name: string;
    description: string;
  }): Promise<ApiGatewayItem> {
    return requestJson<ApiGatewayItem>("/apigw/apis", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  addApiGatewayRoute(
    apiId: string,
    payload: {
      method: "GET" | "POST" | "PUT" | "DELETE";
      path: string;
      target_type: "lambda" | "mock" | "sqs";
      target_ref: string;
      response_template: Record<string, unknown>;
    }
  ): Promise<ApiGatewayRouteItem> {
    return requestJson<ApiGatewayRouteItem>(`/apigw/apis/${apiId}/routes`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  deleteApiGateway(apiId: string): Promise<void> {
    return requestJson<void>(`/apigw/apis/${apiId}`, { method: "DELETE" });
  },

  listRoute53Zones(): Promise<Route53ZoneItem[]> {
    return requestJson<Route53ZoneItem[]>("/route53/zones");
  },
  createRoute53Zone(payload: {
    domain_name: string;
    is_private: boolean;
    comment: string;
  }): Promise<Route53ZoneItem> {
    return requestJson<Route53ZoneItem>("/route53/zones", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  addRoute53Record(
    zoneId: string,
    payload: { record_name: string; record_type: "A" | "CNAME" | "TXT" | "MX" | "SRV"; ttl: number; values: string[] }
  ): Promise<Route53RecordItem> {
    return requestJson<Route53RecordItem>(`/route53/zones/${zoneId}/records`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  deleteRoute53Zone(zoneId: string): Promise<void> {
    return requestJson<void>(`/route53/zones/${zoneId}`, { method: "DELETE" });
  },

  listCloudFrontDists(): Promise<CloudFrontItem[]> {
    return requestJson<CloudFrontItem[]>("/cloudfront/distributions");
  },
  createCloudFrontDist(payload: {
    origin_domain: string;
    origin_type: "s3" | "ec2" | "apigw";
    price_class: "PriceClass_100" | "PriceClass_200" | "PriceClass_All";
  }): Promise<CloudFrontItem> {
    return requestJson<CloudFrontItem>("/cloudfront/distributions", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  invalidateCloudFront(distId: string): Promise<CloudFrontItem> {
    return requestJson<CloudFrontItem>(`/cloudfront/distributions/${distId}/invalidate`, {
      method: "POST",
    });
  },
  deleteCloudFrontDist(distId: string): Promise<void> {
    return requestJson<void>(`/cloudfront/distributions/${distId}`, { method: "DELETE" });
  },

  listEcsServices(): Promise<EcsServiceItem[]> {
    return requestJson<EcsServiceItem[]>("/containers/services");
  },
  createEcsService(payload: {
    orchestrator: "ECS" | "EKS";
    cluster_name: string;
    service_name: string;
    image_uri: string;
    desired_count: number;
  }): Promise<EcsServiceItem> {
    return requestJson<EcsServiceItem>("/containers/services", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  listEcrImages(): Promise<EcrImageItem[]> {
    return requestJson<EcrImageItem[]>("/containers/ecr/images");
  },
  deleteEcsService(id: string): Promise<void> {
    return requestJson<void>(`/containers/services/${id}`, { method: "DELETE" });
  },

  listCfnStacks(): Promise<CloudFormationStackItem[]> {
    return requestJson<CloudFormationStackItem[]>("/cloudformation/stacks");
  },
  deployCfnStack(payload: { stack_name: string; template: Record<string, unknown> }): Promise<CloudFormationStackItem> {
    return requestJson<CloudFormationStackItem>("/cloudformation/stacks", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  deleteCfnStack(id: string): Promise<void> {
    return requestJson<void>(`/cloudformation/stacks/${id}`, { method: "DELETE" });
  },

  listSsmParameters(decrypt = false): Promise<SsmParameterItem[]> {
    return requestJson<SsmParameterItem[]>(`/ssm/parameters?decrypt=${String(decrypt)}`);
  },
  putSsmParameter(payload: {
    name: string;
    param_type: "String" | "StringList" | "SecureString";
    value: string;
  }): Promise<SsmParameterItem> {
    return requestJson<SsmParameterItem>("/ssm/parameters", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  deleteSsmParameter(id: string): Promise<void> {
    return requestJson<void>(`/ssm/parameters/${id}`, { method: "DELETE" });
  },
  listSsmCommands(): Promise<SsmCommandRunItem[]> {
    return requestJson<SsmCommandRunItem[]>("/ssm/commands");
  },
  runSsmCommand(instanceId: string, command: string): Promise<SsmCommandRunItem> {
    return requestJson<SsmCommandRunItem>("/ssm/commands", {
      method: "POST",
      body: JSON.stringify({ instance_id: instanceId, command }),
    });
  },

  listBedrockInvocations(): Promise<BedrockInvocationItem[]> {
    return requestJson<BedrockInvocationItem[]>("/bedrock/invocations");
  },
  invokeBedrockModel(payload: {
    model_id: string;
    prompt: string;
    system_prompt?: string;
    temperature?: number;
  }): Promise<BedrockInvocationItem> {
    return requestJson<BedrockInvocationItem>("/bedrock/invoke", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
};

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "-";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString();
}
