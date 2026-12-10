"""Pydantic schemas for request validation, dynamic service catalogs, and API responses."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SignupRequest(BaseModel):
    """Payload for POST /auth/signup."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Payload for POST /auth/login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """Payload for POST /auth/refresh."""

    refresh_token: str = Field(min_length=10)


class UserResponse(BaseModel):
    """Public user representation (never exposes hashed_password)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime


class AdminUserSummary(BaseModel):
    """Admin IAM user directory row including applied compute and storage quotas."""

    id: uuid.UUID
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime
    max_instances: int
    max_storage_mb: int


class AdminUserUpdateRequest(BaseModel):
    """Admin payload to adjust a user's IAM role or active status."""

    role: Literal["user", "admin"] | None = None
    is_active: bool | None = None


class TokenResponse(BaseModel):
    """JWT access + refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class InstanceCreateRequest(BaseModel):
    """Payload for POST /instances (validated dynamically against DB catalogs)."""

    name: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")
    instance_type: str = Field(default="small", min_length=1, max_length=32)
    image: str | None = Field(default=None, max_length=128)
    region_code: str | None = Field(default=None, max_length=32)


class InstanceResponse(BaseModel):
    """Compute instance representation returned by API endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    instance_type: str
    image: str
    container_id: str | None
    network_name: str | None = None
    url: str | None = None
    region_code: str | None = None
    status: str
    cpu_limit: float
    memory_limit_mb: int
    created_at: datetime
    terminated_at: datetime | None


class InstanceListResponse(BaseModel):
    """Wrapper for listing instances."""

    items: list[InstanceResponse]
    total: int


class ErrorResponse(BaseModel):
    """Consistent error envelope returned across all error handlers."""

    detail: str
    error_code: str


class QuotaUsageResponse(BaseModel):
    """Current resource usage alongside per-user quota ceilings."""

    max_instances: int
    active_instances: int
    max_storage_mb: int
    used_storage_bytes: int


class QuotaUpdateRequest(BaseModel):
    """Admin payload to adjust a user's quotas."""

    max_instances: int | None = Field(default=None, ge=0, le=100)
    max_storage_mb: int | None = Field(default=None, ge=0, le=102400)


class BucketResponse(BaseModel):
    """Result of creating/ensuring a user's object storage bucket."""

    bucket_name: str
    created: bool


class StorageObjectInfo(BaseModel):
    """Metadata for a single object stored in a user's bucket."""

    key: str
    size_bytes: int
    last_modified: datetime | None = None
    etag: str | None = None


class StorageListResponse(BaseModel):
    """Bucket listing paired with storage quota usage."""

    bucket_name: str
    used_bytes: int
    max_storage_mb: int
    items: list[StorageObjectInfo]


class JobResponse(BaseModel):
    """Async provisioning job status returned with 202 Accepted and GET /jobs/{id}."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    instance_id: uuid.UUID | None
    action: str
    status: str
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class InstanceUsageSummary(BaseModel):
    """Aggregated compute runtime and cost for a single instance within a billing period."""

    instance_id: uuid.UUID
    instance_name: str
    instance_type: str
    hourly_rate_usd: float
    duration_seconds: float
    cost_usd: float
    still_running: bool


class BillingReportResponse(BaseModel):
    """Monthly usage and cost breakdown for the authenticated user."""

    month: str
    currency: str = "USD"
    hourly_rates: dict[str, float]
    total_seconds: float
    total_cost_usd: float
    by_type: dict[str, float]
    by_instance: list[InstanceUsageSummary]


class RegionResponse(BaseModel):
    """Cloud region metadata."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    availability_zone: str
    endpoint_suffix: str
    is_default: bool
    is_active: bool


class RegionCreateRequest(BaseModel):
    """Admin payload to register a region."""

    code: str = Field(min_length=2, max_length=32, pattern=r"^[a-z0-9-]+$")
    name: str = Field(min_length=2, max_length=128)
    availability_zone: str = Field(min_length=2, max_length=64)
    endpoint_suffix: str = Field(default="localhost", min_length=2, max_length=128)
    is_default: bool = False


class InstanceTypeCatalogResponse(BaseModel):
    """Dynamic EC2 instance type profile."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    display_name: str
    cpu_limit: float
    memory_limit_mb: int
    hourly_rate_usd: float
    description: str
    sort_order: int
    is_active: bool


class InstanceTypeCreateRequest(BaseModel):
    """Admin payload to add a compute instance type."""

    name: str = Field(min_length=2, max_length=32, pattern=r"^[a-z0-9-]+$")
    display_name: str = Field(min_length=2, max_length=64)
    cpu_limit: float = Field(gt=0.0, le=64.0)
    memory_limit_mb: int = Field(ge=64, le=131072)
    hourly_rate_usd: float = Field(ge=0.0, le=100.0)
    description: str = Field(default="", max_length=255)
    sort_order: int = Field(default=10, ge=0, le=1000)


class InstanceTypeUpdateRequest(BaseModel):
    """Admin payload to update pricing, specs, or availability of an instance type."""

    display_name: str | None = Field(default=None, min_length=2, max_length=64)
    cpu_limit: float | None = Field(default=None, gt=0.0, le=64.0)
    memory_limit_mb: int | None = Field(default=None, ge=64, le=131072)
    hourly_rate_usd: float | None = Field(default=None, ge=0.0, le=100.0)
    description: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None


class ContainerImageResponse(BaseModel):
    """Vetted AMI / container image catalog entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    image_uri: str
    display_name: str
    description: str
    default_command: str | None
    is_default: bool
    is_active: bool


class ContainerImageCreateRequest(BaseModel):
    """Admin payload to add a vetted AMI / container image."""

    image_uri: str = Field(min_length=3, max_length=128)
    display_name: str = Field(min_length=2, max_length=128)
    description: str = Field(default="", max_length=255)
    default_command: str | None = Field(default=None, max_length=255)
    is_default: bool = False


class PlatformDefaultsResponse(BaseModel):
    """Environment-driven platform policies and resource prefixes."""

    app_name: str
    environment: str
    currency: str
    default_max_instances: int
    default_max_storage_mb: int
    access_token_expire_minutes: int
    refresh_token_expire_days: int
    rate_limit_requests: int
    rate_limit_window_seconds: int
    instance_name_pattern: str
    docker_network_prefix: str
    minio_bucket_prefix: str
    instance_domain_suffix: str
    grafana_url: str
    prometheus_url: str


class PlatformCatalogResponse(BaseModel):
    """Unified runtime metadata & service catalog fetched by the AWS Console & Landing Page."""

    defaults: PlatformDefaultsResponse
    regions: list[RegionResponse]
    instance_types: list[InstanceTypeCatalogResponse]
    images: list[ContainerImageResponse]


class TelemetrySummaryResponse(BaseModel):
    """Live JSON telemetry snapshot for the CloudWatch Console page."""

    replica: str
    active_instances_total: int
    active_instances_by_type: dict[str, int]
    celery_queue_length: int
    jobs_by_status: dict[str, int]
    total_users: int
    grafana_url: str
    prometheus_url: str


class AwsServiceResponse(BaseModel):
    """Cataloged AWS service entry."""

    model_config = ConfigDict(from_attributes=True)

    slug: str
    name: str
    short_name: str
    category: str
    description: str
    console_route: str
    has_deep_console: bool
    primitive_type: str
    blueprint: dict = Field(default_factory=dict)


class AwsServicesListResponse(BaseModel):
    """Full 220+ AWS services directory grouped by categories."""

    total: int
    categories: list[str]
    items: list[AwsServiceResponse]


class ServiceResourceCreateRequest(BaseModel):
    """Create a managed resource inside any Unified AWS Service Workbench."""

    name: str = Field(min_length=2, max_length=128)
    region_code: str = Field(default="us-east-1", max_length=32)
    config: dict[str, str | int | float | bool] = Field(default_factory=dict)
    tags: dict[str, str] = Field(default_factory=dict)


class ServiceResourceActionRequest(BaseModel):
    """Execute a blueprint-defined lifecycle or simulation action on a resource."""

    action_id: str = Field(min_length=1, max_length=64)
    parameters: dict[str, str | int | float | bool] = Field(default_factory=dict)


class ServiceResourceResponse(BaseModel):
    """Provisioned service resource in PostgreSQL."""

    id: uuid.UUID
    service_slug: str
    name: str
    region_code: str
    status: str
    arn: str = ""
    config: dict
    tags: dict
    created_at: datetime


class AuditEventResponse(BaseModel):
    """CloudTrail audit event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_email: str
    event_source: str
    event_name: str
    resource_type: str
    resource_id: str
    source_ip: str
    request_id: str
    status: str
    details_json: str
    created_at: datetime


class IamAccessKeyCreateRequest(BaseModel):
    """Payload to generate a programmatic IAM access key."""

    description: str = Field(default="CLI / API key", max_length=128)


class IamAccessKeyResponse(BaseModel):
    """Public metadata for an IAM access key (never exposes secret)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    access_key_id: str
    description: str
    is_active: bool
    last_used_at: datetime | None
    created_at: datetime


class IamAccessKeyCreatedResponse(IamAccessKeyResponse):
    """Returned once upon key creation containing the plaintext secret key."""

    secret_access_key: str


class Ec2SnapshotCreateRequest(BaseModel):
    """Payload to capture a snapshot from an EC2 container."""

    name: str = Field(min_length=2, max_length=64)


class Ec2SnapshotResponse(BaseModel):
    """EC2 / EBS container image snapshot record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    instance_id: uuid.UUID | None
    name: str
    image_tag: str
    status: str
    size_mb: int
    created_at: datetime


class ContainerLogsResponse(BaseModel):
    """Recent stdout/stderr logs fetched via worker."""

    instance_id: uuid.UUID
    container_id: str
    logs: str


class PresignedUrlResponse(BaseModel):
    """Time-limited S3 presigned download URL."""

    key: str
    url: str
    expires_in_seconds: int


class S3BackupCreateRequest(BaseModel):
    """Create a point-in-time inventory backup snapshot of the user's S3 bucket."""

    name: str = Field(min_length=2, max_length=64)


class S3BackupResponse(BaseModel):
    """S3 bucket backup record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bucket_name: str
    name: str
    object_count: int
    total_bytes: int
    created_at: datetime


class VpcAttachedResource(BaseModel):
    """Compute or database resource attached to a tenant VPC bridge network."""

    resource_type: str
    id: uuid.UUID
    name: str
    status: str
    endpoint: str | None


class VpcNetworkOverviewResponse(BaseModel):
    """VPC / isolated Docker bridge & reverse proxy routing summary."""

    vpc_id: str
    network_name: str
    cidr_mode: str
    isolation_policy: str
    attached_resources: list[VpcAttachedResource]


class RdsCreateRequest(BaseModel):
    """Payload to provision a managed RDS database container."""

    name: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")
    engine: Literal["postgres", "redis"] = "postgres"
    instance_type: str = Field(default="small", min_length=1, max_length=32)
    db_name: str = Field(default="appdb", min_length=2, max_length=64)
    username: str = Field(default="dbadmin", min_length=2, max_length=64)
    password: str = Field(default="minicloud_rds_pass", min_length=8, max_length=128)


class RdsDatabaseResponse(BaseModel):
    """Managed RDS database instance record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    engine: str
    instance_type: str
    db_name: str
    username: str
    container_id: str | None
    network_name: str | None
    endpoint: str | None
    port: int
    status: str
    created_at: datetime


class LambdaCreateRequest(BaseModel):
    """Payload to create a serverless Lambda function."""

    name: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")
    runtime: Literal["python3.12", "nodejs22"] = "python3.12"
    handler: str = Field(default="main.handler", min_length=2, max_length=64)
    code: str = Field(min_length=1, max_length=32768)
    memory_mb: int = Field(default=128, ge=64, le=1024)
    timeout_sec: int = Field(default=10, ge=1, le=30)


class LambdaInvokeRequest(BaseModel):
    """JSON event payload passed to Lambda invocation."""

    payload: dict = Field(default_factory=dict)


class LambdaFunctionResponse(BaseModel):
    """Serverless Lambda function definition."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    runtime: str
    handler: str
    code: str
    memory_mb: int
    timeout_sec: int
    created_at: datetime


class LambdaInvocationResponse(BaseModel):
    """Lambda execution output and timing."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    function_id: uuid.UUID
    status: str
    duration_ms: int
    output: str
    error_message: str | None
    created_at: datetime


class CloudWatchAlarmCreateRequest(BaseModel):
    """Create a threshold alarm on live platform metrics."""

    name: str = Field(min_length=2, max_length=64)
    metric_name: Literal[
        "active_instances",
        "failed_jobs",
        "rds_databases",
        "lambda_invocations",
        "dynamo_tables",
        "sqs_messages",
        "ecs_services",
        "bedrock_invocations",
    ] = "active_instances"
    comparison: Literal["gt", "gte", "lt"] = "gt"
    threshold: float = Field(ge=0.0)


class CloudWatchAlarmResponse(BaseModel):
    """CloudWatch alarm with evaluated state."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    metric_name: str
    comparison: str
    threshold: float
    state: str
    last_value: float
    last_evaluated_at: datetime
    created_at: datetime


# ---------- Phase 8 Multi-Engine AWS Schemas ----------


class DynamoTableCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    partition_key: str = Field(default="id", min_length=1, max_length=64)
    partition_key_type: Literal["S", "N"] = "S"
    sort_key: str | None = Field(default=None, max_length=64)
    sort_key_type: Literal["S", "N"] | None = None
    billing_mode: Literal["PAY_PER_REQUEST", "PROVISIONED"] = "PAY_PER_REQUEST"
    read_capacity: int = Field(default=5, ge=1, le=1000)
    write_capacity: int = Field(default=5, ge=1, le=1000)


class DynamoTableResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    partition_key: str
    partition_key_type: str
    sort_key: str | None
    sort_key_type: str | None
    billing_mode: str
    read_capacity: int
    write_capacity: int
    status: str
    arn: str
    created_at: datetime


class DynamoItemPutRequest(BaseModel):
    item: dict


class DynamoItemResponse(BaseModel):
    id: uuid.UUID
    table_id: uuid.UUID
    pk_value: str
    sk_value: str
    item: dict
    updated_at: datetime


class SqsQueueCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    is_fifo: bool = False
    visibility_timeout_sec: int = Field(default=30, ge=1, le=43200)
    retention_days: int = Field(default=4, ge=1, le=14)


class SqsQueueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    is_fifo: bool
    visibility_timeout_sec: int
    retention_days: int
    arn: str
    url: str
    message_count: int = 0
    created_at: datetime


class SqsSendRequest(BaseModel):
    body: str = Field(min_length=1)
    attributes: dict = Field(default_factory=dict)
    message_group_id: str = Field(default="default", max_length=128)


class SqsMessageResponse(BaseModel):
    id: uuid.UUID
    queue_id: uuid.UUID
    body: str
    attributes: dict
    message_group_id: str
    receipt_handle: str
    created_at: datetime


class SnsTopicCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    display_name: str = Field(default="", max_length=128)
    is_fifo: bool = False


class SnsTopicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    display_name: str
    is_fifo: bool
    arn: str
    created_at: datetime


class SnsSubscribeRequest(BaseModel):
    protocol: Literal["lambda", "sqs", "http", "email"] = "sqs"
    endpoint: str = Field(min_length=1, max_length=255)


class SnsSubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    topic_id: uuid.UUID
    protocol: str
    endpoint: str
    status: str
    arn: str
    created_at: datetime


class SnsPublishRequest(BaseModel):
    subject: str = Field(default="Notification", max_length=128)
    message: str = Field(min_length=1)


class StepMachineCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    machine_type: Literal["STANDARD", "EXPRESS"] = "STANDARD"
    definition: dict


class StepMachineResponse(BaseModel):
    id: uuid.UUID
    name: str
    machine_type: str
    definition: dict
    arn: str
    created_at: datetime


class StepExecutionStartRequest(BaseModel):
    name: str = Field(default="exec-01", min_length=1, max_length=128)
    input: dict = Field(default_factory=dict)


class StepExecutionResponse(BaseModel):
    id: uuid.UUID
    machine_id: uuid.UUID
    name: str
    status: str
    input: dict
    output: dict
    trace: list
    duration_ms: int
    created_at: datetime


class EventBridgeRuleCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    event_bus_name: str = Field(default="default", max_length=64)
    schedule_expression: str = Field(default="", max_length=128)
    event_pattern: dict = Field(default_factory=dict)
    target_type: Literal["lambda", "sqs", "sns", "log"] = "log"
    target_id: str = Field(default="", max_length=128)


class EventBridgeRuleResponse(BaseModel):
    id: uuid.UUID
    name: str
    event_bus_name: str
    schedule_expression: str
    event_pattern: dict
    target_type: str
    target_id: str
    state: str
    invocations_count: int
    arn: str
    created_at: datetime


class EventBridgePutEventRequest(BaseModel):
    source: str = Field(min_length=1, max_length=128)
    detail_type: str = Field(min_length=1, max_length=128)
    detail: dict = Field(default_factory=dict)


class KmsCreateKeyRequest(BaseModel):
    alias: str = Field(min_length=2, max_length=128)
    description: str = Field(default="", max_length=255)


class KmsKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    alias: str
    description: str
    key_spec: str
    key_state: str
    rotation_enabled: bool
    arn: str
    created_at: datetime


class KmsEncryptRequest(BaseModel):
    plaintext: str = Field(min_length=1)


class KmsEncryptResponse(BaseModel):
    key_id: uuid.UUID
    ciphertext: str


class KmsDecryptRequest(BaseModel):
    ciphertext: str = Field(min_length=1)


class KmsDecryptResponse(BaseModel):
    key_id: uuid.UUID
    plaintext: str


class KmsDataKeyResponse(BaseModel):
    key_id: uuid.UUID
    plaintext_b64: str
    ciphertext: str


class SecretCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    description: str = Field(default="", max_length=255)
    secret_value: str = Field(min_length=1)
    kms_key_id: uuid.UUID | None = None


class SecretResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    kms_key_id: uuid.UUID | None
    version_id: str
    rotation_count: int
    last_rotated_at: datetime | None
    arn: str
    created_at: datetime


class SecretValueResponse(BaseModel):
    id: uuid.UUID
    name: str
    version_id: str
    secret_value: str
    arn: str


class SecretRotateRequest(BaseModel):
    new_value: str | None = None


class ApiGatewayCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    protocol: Literal["HTTP", "REST"] = "HTTP"
    stage_name: str = Field(default="prod", min_length=1, max_length=32)
    description: str = Field(default="", max_length=255)


class ApiGatewayRouteCreateRequest(BaseModel):
    method: Literal["GET", "POST", "PUT", "DELETE"] = "GET"
    path: str = Field(min_length=1, max_length=128)
    target_type: Literal["lambda", "mock", "sqs"] = "mock"
    target_ref: str = Field(default="", max_length=128)
    response_template: dict = Field(default_factory=dict)


class ApiGatewayRouteResponse(BaseModel):
    id: uuid.UUID
    api_id: uuid.UUID
    method: str
    path: str
    target_type: str
    target_ref: str
    response_template: dict
    created_at: datetime


class ApiGatewayResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    protocol: str
    stage_name: str
    description: str
    arn: str
    invoke_base_path: str = ""
    routes: list[ApiGatewayRouteResponse] = Field(default_factory=list)
    created_at: datetime


class Route53ZoneCreateRequest(BaseModel):
    domain_name: str = Field(min_length=3, max_length=255)
    is_private: bool = False
    comment: str = Field(default="", max_length=255)


class Route53RecordCreateRequest(BaseModel):
    record_name: str = Field(min_length=1, max_length=255)
    record_type: Literal["A", "CNAME", "TXT", "MX", "SRV"] = "A"
    ttl: int = Field(default=300, ge=1, le=86400)
    values: list[str] = Field(min_length=1)


class Route53RecordResponse(BaseModel):
    id: uuid.UUID
    zone_id: uuid.UUID
    record_name: str
    record_type: str
    ttl: int
    values: list[str]
    created_at: datetime


class Route53ZoneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    domain_name: str
    is_private: bool
    comment: str
    arn: str
    records: list[Route53RecordResponse] = Field(default_factory=list)
    created_at: datetime


class CloudFrontCreateRequest(BaseModel):
    origin_domain: str = Field(min_length=2, max_length=255)
    origin_type: Literal["s3", "ec2", "apigw"] = "s3"
    price_class: Literal["PriceClass_100", "PriceClass_200", "PriceClass_All"] = "PriceClass_100"


class CloudFrontResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    domain_name: str
    origin_domain: str
    origin_type: str
    price_class: str
    enabled: bool
    invalidation_count: int
    last_invalidated_at: datetime | None
    arn: str
    created_at: datetime


class EcsServiceCreateRequest(BaseModel):
    orchestrator: Literal["ECS", "EKS"] = "ECS"
    cluster_name: str = Field(min_length=2, max_length=128)
    service_name: str = Field(min_length=2, max_length=128)
    image_uri: str = Field(min_length=2, max_length=255)
    desired_count: int = Field(default=1, ge=1, le=5)
    cpu_limit: float = Field(default=0.5, ge=0.1, le=2.0)
    memory_limit_mb: int = Field(default=256, ge=64, le=2048)


class EcsServiceResponse(BaseModel):
    id: uuid.UUID
    orchestrator: str
    cluster_name: str
    service_name: str
    image_uri: str
    desired_count: int
    running_count: int
    cpu_limit: float
    memory_limit_mb: int
    container_ids: list[str]
    status: str
    arn: str
    created_at: datetime


class CloudFormationCreateRequest(BaseModel):
    stack_name: str = Field(min_length=2, max_length=128)
    template: dict
    parameters: dict = Field(default_factory=dict)


class CloudFormationStackResponse(BaseModel):
    id: uuid.UUID
    stack_name: str
    template: dict
    parameters: dict
    outputs: dict
    created_resources: list[dict]
    status: str
    arn: str
    created_at: datetime


class SsmParameterPutRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    param_type: Literal["String", "StringList", "SecureString"] = "String"
    value: str = Field(min_length=1)
    kms_key_id: uuid.UUID | None = None


class SsmParameterResponse(BaseModel):
    id: uuid.UUID
    name: str
    param_type: str
    value: str
    version: int
    arn: str
    updated_at: datetime


class SsmRunCommandRequest(BaseModel):
    instance_id: uuid.UUID
    command: str = Field(min_length=1, max_length=1000)


class SsmCommandRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    instance_id: uuid.UUID | None
    command_text: str
    status: str
    output: str
    created_at: datetime


class BedrockInvokeRequest(BaseModel):
    model_id: str = Field(min_length=2, max_length=128)
    prompt: str = Field(min_length=1, max_length=8000)
    system_prompt: str = Field(default="", max_length=2000)
    temperature: float = Field(default=0.3, ge=0.0, le=1.0)
    max_tokens: int = Field(default=512, ge=16, le=4096)


class BedrockInvocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_id: str
    prompt: str
    system_prompt: str
    temperature: float
    max_tokens: int
    response_text: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    created_at: datetime
