"""Deep AWS infrastructure APIs: VPC, Managed RDS, Lambda, CloudTrail, and CloudWatch Alarms."""

import json
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, get_read_db
from app.models import (
    AuditEvent,
    BedrockInvocation,
    CloudWatchAlarm,
    DynamoTable,
    EcsClusterService,
    Instance,
    InstanceTypeCatalog,
    Job,
    LambdaFunction,
    LambdaInvocation,
    RdsDatabase,
    SqsMessage,
    User,
)
from app.schemas import (
    AuditEventResponse,
    CloudWatchAlarmCreateRequest,
    CloudWatchAlarmResponse,
    LambdaCreateRequest,
    LambdaFunctionResponse,
    LambdaInvocationResponse,
    LambdaInvokeRequest,
    RdsCreateRequest,
    RdsDatabaseResponse,
    VpcAttachedResource,
    VpcNetworkOverviewResponse,
)
from app.security import get_current_user
from app.services.audit import record_audit_event
from app.services.catalog import ensure_catalog_seeded
from app.services.job_queue import JobQueueBackend, get_job_queue

router = APIRouter(tags=["aws-suite"])


# ---------- VPC & Networking ----------


@router.get("/vpc/networks", response_model=VpcNetworkOverviewResponse)
def get_vpc_overview(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> VpcNetworkOverviewResponse:
    """Return the user's isolated Docker bridge VPC and attached EC2/RDS resources."""
    settings = get_settings()
    network_name = f"{settings.docker_network_prefix}-{current_user.id}"

    instances = read_db.scalars(
        select(Instance).where(
            Instance.user_id == current_user.id,
            Instance.status != "terminated",
        )
    ).all()
    databases = read_db.scalars(
        select(RdsDatabase).where(
            RdsDatabase.user_id == current_user.id,
            RdsDatabase.status != "deleted",
        )
    ).all()

    attached: list[VpcAttachedResource] = [
        VpcAttachedResource(
            resource_type="EC2",
            id=inst.id,
            name=inst.name,
            status=inst.status,
            endpoint=inst.url,
        )
        for inst in instances
    ] + [
        VpcAttachedResource(
            resource_type=f"RDS ({db_item.engine})",
            id=db_item.id,
            name=db_item.name,
            status=db_item.status,
            endpoint=db_item.endpoint,
        )
        for db_item in databases
    ]

    return VpcNetworkOverviewResponse(
        vpc_id=f"vpc-{str(current_user.id)[:8]}",
        network_name=network_name,
        cidr_mode="Docker isolated bridge + Nginx proxy ingress",
        isolation_policy=(
            "Tenant-scoped bridge network; cross-tenant container reachability blocked"
        ),
        attached_resources=attached,
    )


# ---------- Managed RDS ----------


@router.get("/rds/databases", response_model=list[RdsDatabaseResponse])
def list_rds_databases(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[RdsDatabase]:
    """List active managed RDS databases belonging to the authenticated user."""
    stmt = (
        select(RdsDatabase)
        .where(RdsDatabase.user_id == current_user.id, RdsDatabase.status != "deleted")
        .order_by(RdsDatabase.created_at.desc())
    )
    return list(read_db.scalars(stmt).all())


@router.post(
    "/rds/databases", response_model=RdsDatabaseResponse, status_code=status.HTTP_202_ACCEPTED
)
def create_rds_database(
    payload: RdsCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> RdsDatabase:
    """Provision a managed PostgreSQL or Redis container on the user's isolated VPC network."""
    ensure_catalog_seeded(db)
    type_row = db.scalar(
        select(InstanceTypeCatalog).where(
            InstanceTypeCatalog.name == payload.instance_type,
            InstanceTypeCatalog.is_active.is_(True),
        )
    )
    if type_row is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported instance type '{payload.instance_type}'",
        )

    port = 5432 if payload.engine == "postgres" else 6379
    row = RdsDatabase(
        user_id=current_user.id,
        name=payload.name.strip(),
        engine=payload.engine,
        instance_type=payload.instance_type,
        db_name=payload.db_name.strip(),
        username=payload.username.strip(),
        port=port,
        status="creating",
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    job_queue.enqueue_rds_launch(str(row.id), payload.password)
    db.refresh(row)
    record_audit_event(
        db,
        event_source="rds.minicloud.local",
        event_name="CreateDBInstance",
        user=current_user,
        resource_type="RdsDatabase",
        resource_id=row.id,
        request=request,
        details={"engine": row.engine, "instance_type": row.instance_type},
    )
    return row


@router.delete("/rds/databases/{db_id}", status_code=status.HTTP_202_ACCEPTED)
def delete_rds_database(
    db_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> dict[str, str]:
    """Terminate and remove a managed RDS database container."""
    row = db.get(RdsDatabase, db_id)
    if row is None or row.status == "deleted" or (
        current_user.role != "admin" and row.user_id != current_user.id
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="RDS database not found")

    cid = row.container_id
    row.status = "deleted"
    db.commit()
    job_queue.enqueue_rds_terminate(cid)
    record_audit_event(
        db,
        event_source="rds.minicloud.local",
        event_name="DeleteDBInstance",
        user=current_user,
        resource_type="RdsDatabase",
        resource_id=db_id,
        request=request,
    )
    return {"status": "deleted", "id": str(db_id)}


# ---------- Serverless Lambda ----------


@router.get("/lambda/functions", response_model=list[LambdaFunctionResponse])
def list_lambda_functions(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[LambdaFunction]:
    """List serverless functions owned by the user."""
    stmt = (
        select(LambdaFunction)
        .where(LambdaFunction.user_id == current_user.id)
        .order_by(LambdaFunction.created_at.desc())
    )
    return list(read_db.scalars(stmt).all())


@router.post(
    "/lambda/functions",
    response_model=LambdaFunctionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_lambda_function(
    payload: LambdaCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LambdaFunction:
    """Create a serverless Lambda function."""
    fn = LambdaFunction(
        user_id=current_user.id,
        name=payload.name.strip(),
        runtime=payload.runtime,
        handler=payload.handler.strip(),
        code=payload.code,
        memory_mb=payload.memory_mb,
        timeout_sec=payload.timeout_sec,
    )
    db.add(fn)
    db.commit()
    db.refresh(fn)
    record_audit_event(
        db,
        event_source="lambda.minicloud.local",
        event_name="CreateFunction",
        user=current_user,
        resource_type="LambdaFunction",
        resource_id=fn.id,
        request=request,
        details={"runtime": fn.runtime, "memory_mb": fn.memory_mb},
    )
    return fn


@router.post("/lambda/functions/{fn_id}/invoke", response_model=LambdaInvocationResponse)
def invoke_lambda_function(
    fn_id: uuid.UUID,
    payload: LambdaInvokeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> LambdaInvocation:
    """Execute a Lambda function in an isolated, network-disabled worker sandbox."""
    fn = db.get(LambdaFunction, fn_id)
    if fn is None or (current_user.role != "admin" and fn.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Function not found")

    inv = LambdaInvocation(
        function_id=fn.id,
        user_id=current_user.id,
        status="running",
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)

    try:
        job_queue.invoke_lambda_sync(str(inv.id), json.dumps(payload.payload), fn.timeout_sec)
    except Exception as exc:
        inv.status = "failed"
        inv.error_message = str(exc)
        db.commit()

    db.refresh(inv)
    record_audit_event(
        db,
        event_source="lambda.minicloud.local",
        event_name="Invoke",
        user=current_user,
        resource_type="LambdaFunction",
        resource_id=fn.id,
        request=request,
        status=inv.status,
        details={"duration_ms": inv.duration_ms},
    )
    return inv


@router.get("/lambda/functions/{fn_id}/invocations", response_model=list[LambdaInvocationResponse])
def list_lambda_invocations(
    fn_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[LambdaInvocation]:
    """List recent executions for a Lambda function."""
    fn = read_db.get(LambdaFunction, fn_id)
    if fn is None or (current_user.role != "admin" and fn.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Function not found")
    stmt = (
        select(LambdaInvocation)
        .where(LambdaInvocation.function_id == fn_id)
        .order_by(LambdaInvocation.created_at.desc())
        .limit(25)
    )
    return list(read_db.scalars(stmt).all())


@router.delete("/lambda/functions/{fn_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lambda_function(
    fn_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a serverless Lambda function."""
    fn = db.get(LambdaFunction, fn_id)
    if fn is None or (current_user.role != "admin" and fn.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Function not found")
    db.delete(fn)
    db.commit()
    record_audit_event(
        db,
        event_source="lambda.minicloud.local",
        event_name="DeleteFunction",
        user=current_user,
        resource_type="LambdaFunction",
        resource_id=fn_id,
        request=request,
    )


# ---------- CloudTrail Audit Log ----------


@router.get("/cloudtrail/events", response_model=list[AuditEventResponse])
def list_cloudtrail_events(
    event_source: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[AuditEvent]:
    """Return CloudTrail audit events (admins see all events; users see their own)."""
    stmt = select(AuditEvent)
    if current_user.role != "admin":
        stmt = stmt.where(AuditEvent.user_id == current_user.id)
    if event_source and event_source.strip():
        stmt = stmt.where(AuditEvent.event_source == event_source.strip())
    stmt = stmt.order_by(AuditEvent.created_at.desc()).limit(limit)
    return list(read_db.scalars(stmt).all())


# ---------- CloudWatch Alarms ----------


def _measure_metric(db: Session, user_id: uuid.UUID, metric_name: str) -> float:
    if metric_name == "active_instances":
        return float(
            db.scalar(
                select(func.count(Instance.id)).where(
                    Instance.user_id == user_id,
                    Instance.status == "running",
                )
            )
            or 0
        )
    if metric_name == "failed_jobs":
        return float(
            db.scalar(
                select(func.count(Job.id)).where(
                    Job.user_id == user_id,
                    Job.status == "failed",
                )
            )
            or 0
        )
    if metric_name == "rds_databases":
        return float(
            db.scalar(
                select(func.count(RdsDatabase.id)).where(
                    RdsDatabase.user_id == user_id,
                    RdsDatabase.status != "deleted",
                )
            )
            or 0
        )
    if metric_name == "dynamo_tables":
        return float(
            db.scalar(
                select(func.count(DynamoTable.id)).where(DynamoTable.user_id == user_id)
            )
            or 0
        )
    if metric_name == "sqs_messages":
        return float(
            db.scalar(
                select(func.count(SqsMessage.id)).where(SqsMessage.user_id == user_id)
            )
            or 0
        )
    if metric_name == "ecs_services":
        return float(
            db.scalar(
                select(func.count(EcsClusterService.id)).where(
                    EcsClusterService.user_id == user_id
                )
            )
            or 0
        )
    if metric_name == "bedrock_invocations":
        return float(
            db.scalar(
                select(func.count(BedrockInvocation.id)).where(
                    BedrockInvocation.user_id == user_id
                )
            )
            or 0
        )
    return float(
        db.scalar(
            select(func.count(LambdaInvocation.id)).where(
                LambdaInvocation.user_id == user_id,
            )
        )
        or 0
    )


def _eval_comparison(value: float, comparison: str, threshold: float) -> str:
    if comparison == "gt":
        tripped = value > threshold
    elif comparison == "gte":
        tripped = value >= threshold
    else:
        tripped = value < threshold
    return "ALARM" if tripped else "OK"


@router.get("/cloudwatch/alarms", response_model=list[CloudWatchAlarmResponse])
def list_alarms(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[CloudWatchAlarm]:
    """List CloudWatch metric alarms owned by the authenticated user."""
    stmt = (
        select(CloudWatchAlarm)
        .where(CloudWatchAlarm.user_id == current_user.id)
        .order_by(CloudWatchAlarm.created_at.desc())
    )
    return list(read_db.scalars(stmt).all())


@router.post(
    "/cloudwatch/alarms",
    response_model=CloudWatchAlarmResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_alarm(
    payload: CloudWatchAlarmCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CloudWatchAlarm:
    """Create and immediately evaluate a CloudWatch threshold alarm."""
    val = _measure_metric(db, current_user.id, payload.metric_name)
    state = _eval_comparison(val, payload.comparison, payload.threshold)
    alarm = CloudWatchAlarm(
        user_id=current_user.id,
        name=payload.name.strip(),
        metric_name=payload.metric_name,
        comparison=payload.comparison,
        threshold=payload.threshold,
        state=state,
        last_value=val,
        last_evaluated_at=datetime.now(UTC),
    )
    db.add(alarm)
    db.commit()
    db.refresh(alarm)
    return alarm


@router.post("/cloudwatch/alarms/evaluate", response_model=list[CloudWatchAlarmResponse])
def evaluate_alarms(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CloudWatchAlarm]:
    """Re-evaluate all user alarms against live PostgreSQL counts."""
    alarms = list(
        db.scalars(select(CloudWatchAlarm).where(CloudWatchAlarm.user_id == current_user.id)).all()
    )
    now = datetime.now(UTC)
    for alarm in alarms:
        val = _measure_metric(db, current_user.id, alarm.metric_name)
        alarm.last_value = val
        alarm.state = _eval_comparison(val, alarm.comparison, alarm.threshold)
        alarm.last_evaluated_at = now
    db.commit()
    for alarm in alarms:
        db.refresh(alarm)
    return alarms


@router.delete("/cloudwatch/alarms/{alarm_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alarm(
    alarm_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a CloudWatch alarm."""
    alarm = db.get(CloudWatchAlarm, alarm_id)
    if alarm is None or (current_user.role != "admin" and alarm.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alarm not found")
    db.delete(alarm)
    db.commit()
