"""Data & Integration engines: DynamoDB, SQS, SNS, Step Functions, EventBridge, Bedrock."""

import json
import time
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, get_read_db
from app.models import (
    BedrockInvocation,
    DynamoItem,
    DynamoTable,
    EventBridgeRule,
    LambdaFunction,
    LambdaInvocation,
    SnsSubscription,
    SnsTopic,
    SqsMessage,
    SqsQueue,
    StepExecution,
    StepStateMachine,
    User,
)
from app.schemas import (
    BedrockInvocationResponse,
    BedrockInvokeRequest,
    DynamoItemPutRequest,
    DynamoItemResponse,
    DynamoTableCreateRequest,
    DynamoTableResponse,
    EventBridgePutEventRequest,
    EventBridgeRuleCreateRequest,
    EventBridgeRuleResponse,
    SnsPublishRequest,
    SnsSubscribeRequest,
    SnsSubscriptionResponse,
    SnsTopicCreateRequest,
    SnsTopicResponse,
    SqsMessageResponse,
    SqsQueueCreateRequest,
    SqsQueueResponse,
    SqsSendRequest,
    StepExecutionResponse,
    StepExecutionStartRequest,
    StepMachineCreateRequest,
    StepMachineResponse,
)
from app.security import get_current_user
from app.services.audit import record_audit_event
from app.services.aws_blueprints import build_arn
from app.services.job_queue import JobQueueBackend, get_job_queue

router = APIRouter(tags=["aws-engines-app"])


# ---------- Amazon DynamoDB ----------


@router.get("/dynamodb/tables", response_model=list[DynamoTableResponse])
def list_dynamo_tables(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[DynamoTable]:
    stmt = (
        select(DynamoTable)
        .where(DynamoTable.user_id == current_user.id)
        .order_by(DynamoTable.created_at.desc())
    )
    return list(read_db.scalars(stmt).all())


@router.post(
    "/dynamodb/tables",
    response_model=DynamoTableResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_dynamo_table(
    payload: DynamoTableCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DynamoTable:
    region = get_settings().region_code
    name = payload.name.strip()
    existing = db.scalar(
        select(DynamoTable).where(DynamoTable.user_id == current_user.id, DynamoTable.name == name)
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=f"Table '{name}' already exists"
        )
    table = DynamoTable(
        user_id=current_user.id,
        name=name,
        partition_key=payload.partition_key.strip(),
        partition_key_type=payload.partition_key_type,
        sort_key=payload.sort_key.strip() if payload.sort_key else None,
        sort_key_type=payload.sort_key_type if payload.sort_key else None,
        billing_mode=payload.billing_mode,
        read_capacity=payload.read_capacity,
        write_capacity=payload.write_capacity,
        status="ACTIVE",
        arn=build_arn("dynamodb", region, str(current_user.id), "table", name),
    )
    db.add(table)
    db.commit()
    db.refresh(table)
    record_audit_event(
        db,
        event_source="dynamodb.minicloud.local",
        event_name="CreateTable",
        user=current_user,
        resource_type="DynamoDBTable",
        resource_id=table.id,
        request=request,
        details={"table_name": table.name, "pk": table.partition_key},
    )
    return table


@router.delete("/dynamodb/tables/{table_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dynamo_table(
    table_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    table = db.get(DynamoTable, table_id)
    if table is None or (current_user.role != "admin" and table.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Table not found")
    name = table.name
    db.delete(table)
    db.commit()
    record_audit_event(
        db,
        event_source="dynamodb.minicloud.local",
        event_name="DeleteTable",
        user=current_user,
        resource_type="DynamoDBTable",
        resource_id=table_id,
        request=request,
        details={"table_name": name},
    )


def _item_to_response(item: DynamoItem) -> DynamoItemResponse:
    return DynamoItemResponse(
        id=item.id,
        table_id=item.table_id,
        pk_value=item.pk_value,
        sk_value=item.sk_value,
        item=json.loads(item.item_json or "{}"),
        updated_at=item.updated_at,
    )


@router.get("/dynamodb/tables/{table_id}/items", response_model=list[DynamoItemResponse])
def scan_dynamo_items(
    table_id: uuid.UUID,
    pk: str | None = None,
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[DynamoItemResponse]:
    table = read_db.get(DynamoTable, table_id)
    if table is None or (current_user.role != "admin" and table.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Table not found")
    stmt = select(DynamoItem).where(DynamoItem.table_id == table_id)
    if pk is not None and pk.strip():
        stmt = stmt.where(DynamoItem.pk_value == pk.strip())
    stmt = stmt.order_by(DynamoItem.updated_at.desc())
    return [_item_to_response(r) for r in read_db.scalars(stmt).all()]


@router.post(
    "/dynamodb/tables/{table_id}/items",
    response_model=DynamoItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def put_dynamo_item(
    table_id: uuid.UUID,
    payload: DynamoItemPutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DynamoItemResponse:
    table = db.get(DynamoTable, table_id)
    if table is None or (current_user.role != "admin" and table.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Table not found")
    raw_item = dict(payload.item)
    if table.partition_key not in raw_item or raw_item[table.partition_key] in ("", None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing partition key '{table.partition_key}' in item JSON",
        )
    pk_val = str(raw_item[table.partition_key])
    sk_val = ""
    if table.sort_key:
        if table.sort_key not in raw_item:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Missing sort key '{table.sort_key}' in item JSON",
            )
        sk_val = str(raw_item[table.sort_key])

    existing = db.scalar(
        select(DynamoItem).where(
            DynamoItem.table_id == table_id,
            DynamoItem.pk_value == pk_val,
            DynamoItem.sk_value == sk_val,
        )
    )
    now = datetime.now(UTC)
    if existing:
        existing.item_json = json.dumps(raw_item)
        existing.updated_at = now
        db.commit()
        db.refresh(existing)
        return _item_to_response(existing)

    row = DynamoItem(
        table_id=table_id,
        user_id=current_user.id,
        pk_value=pk_val,
        sk_value=sk_val,
        item_json=json.dumps(raw_item),
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _item_to_response(row)


@router.delete(
    "/dynamodb/tables/{table_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_dynamo_item(
    table_id: uuid.UUID,
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    row = db.get(DynamoItem, item_id)
    if (
        row is None
        or row.table_id != table_id
        or (current_user.role != "admin" and row.user_id != current_user.id)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    db.delete(row)
    db.commit()


# ---------- Amazon SQS ----------


def _queue_to_response(db: Session, q: SqsQueue) -> SqsQueueResponse:
    count = db.scalar(select(func.count(SqsMessage.id)).where(SqsMessage.queue_id == q.id)) or 0
    return SqsQueueResponse(
        id=q.id,
        name=q.name,
        is_fifo=q.is_fifo,
        visibility_timeout_sec=q.visibility_timeout_sec,
        retention_days=q.retention_days,
        arn=q.arn,
        url=q.url,
        message_count=int(count),
        created_at=q.created_at,
    )


@router.get("/sqs/queues", response_model=list[SqsQueueResponse])
def list_sqs_queues(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[SqsQueueResponse]:
    rows = read_db.scalars(
        select(SqsQueue)
        .where(SqsQueue.user_id == current_user.id)
        .order_by(SqsQueue.created_at.desc())
    ).all()
    return [_queue_to_response(read_db, q) for q in rows]


@router.post("/sqs/queues", response_model=SqsQueueResponse, status_code=status.HTTP_201_CREATED)
def create_sqs_queue(
    payload: SqsQueueCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SqsQueueResponse:
    region = get_settings().region_code
    name = payload.name.strip()
    if payload.is_fifo and not name.endswith(".fifo"):
        name = f"{name}.fifo"
    q_id = uuid.uuid4()
    acct = str(current_user.id).replace("-", "")[:12]
    arn = build_arn("sqs", region, str(current_user.id), "", name)
    q = SqsQueue(
        id=q_id,
        user_id=current_user.id,
        name=name,
        is_fifo=payload.is_fifo,
        visibility_timeout_sec=payload.visibility_timeout_sec,
        retention_days=payload.retention_days,
        arn=arn,
        url=f"https://sqs.{region}.minicloud.local/{acct}/{name}",
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    record_audit_event(
        db,
        event_source="sqs.minicloud.local",
        event_name="CreateQueue",
        user=current_user,
        resource_type="SQSQueue",
        resource_id=q.id,
        request=request,
        details={"queue_name": q.name, "is_fifo": q.is_fifo},
    )
    return _queue_to_response(db, q)


@router.post(
    "/sqs/queues/{queue_id}/messages",
    response_model=SqsMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def send_sqs_message(
    queue_id: uuid.UUID,
    payload: SqsSendRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SqsMessageResponse:
    q = db.get(SqsQueue, queue_id)
    if q is None or (current_user.role != "admin" and q.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Queue not found")
    msg = SqsMessage(
        queue_id=queue_id,
        user_id=current_user.id,
        body=payload.body,
        attributes_json=json.dumps(payload.attributes),
        message_group_id=payload.message_group_id,
        receipt_handle=f"rcpt-{uuid.uuid4().hex[:16]}",
        visible_at=datetime.now(UTC),
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return SqsMessageResponse(
        id=msg.id,
        queue_id=msg.queue_id,
        body=msg.body,
        attributes=json.loads(msg.attributes_json or "{}"),
        message_group_id=msg.message_group_id,
        receipt_handle=msg.receipt_handle,
        created_at=msg.created_at,
    )


@router.post("/sqs/queues/{queue_id}/receive", response_model=list[SqsMessageResponse])
def receive_sqs_messages(
    queue_id: uuid.UUID,
    max_messages: int = 5,
    delete_on_read: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SqsMessageResponse]:
    q = db.get(SqsQueue, queue_id)
    if q is None or (current_user.role != "admin" and q.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Queue not found")
    now = datetime.now(UTC)
    stmt = (
        select(SqsMessage)
        .where(SqsMessage.queue_id == queue_id, SqsMessage.visible_at <= now)
        .order_by(SqsMessage.created_at.asc())
        .limit(max(1, min(10, max_messages)))
    )
    rows = list(db.scalars(stmt).all())
    out = [
        SqsMessageResponse(
            id=m.id,
            queue_id=m.queue_id,
            body=m.body,
            attributes=json.loads(m.attributes_json or "{}"),
            message_group_id=m.message_group_id,
            receipt_handle=m.receipt_handle,
            created_at=m.created_at,
        )
        for m in rows
    ]
    for m in rows:
        if delete_on_read:
            db.delete(m)
        else:
            m.visible_at = now + timedelta(seconds=q.visibility_timeout_sec)
            m.receipt_handle = f"rcpt-{uuid.uuid4().hex[:16]}"
    db.commit()
    return out


@router.post("/sqs/queues/{queue_id}/purge", status_code=status.HTTP_204_NO_CONTENT)
def purge_sqs_queue(
    queue_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    q = db.get(SqsQueue, queue_id)
    if q is None or (current_user.role != "admin" and q.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Queue not found")
    for m in db.scalars(select(SqsMessage).where(SqsMessage.queue_id == queue_id)).all():
        db.delete(m)
    db.commit()


@router.delete("/sqs/queues/{queue_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sqs_queue(
    queue_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    q = db.get(SqsQueue, queue_id)
    if q is None or (current_user.role != "admin" and q.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Queue not found")
    db.delete(q)
    db.commit()


# ---------- Amazon SNS ----------


@router.get("/sns/topics", response_model=list[SnsTopicResponse])
def list_sns_topics(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[SnsTopic]:
    return list(
        read_db.scalars(
            select(SnsTopic)
            .where(SnsTopic.user_id == current_user.id)
            .order_by(SnsTopic.created_at.desc())
        ).all()
    )


@router.post("/sns/topics", response_model=SnsTopicResponse, status_code=status.HTTP_201_CREATED)
def create_sns_topic(
    payload: SnsTopicCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SnsTopic:
    region = get_settings().region_code
    name = payload.name.strip()
    if payload.is_fifo and not name.endswith(".fifo"):
        name = f"{name}.fifo"
    topic = SnsTopic(
        user_id=current_user.id,
        name=name,
        display_name=payload.display_name.strip() or name,
        is_fifo=payload.is_fifo,
        arn=build_arn("sns", region, str(current_user.id), "", name),
    )
    db.add(topic)
    db.commit()
    db.refresh(topic)
    record_audit_event(
        db,
        event_source="sns.minicloud.local",
        event_name="CreateTopic",
        user=current_user,
        resource_type="SNSTopic",
        resource_id=topic.id,
        request=request,
        details={"topic": topic.name},
    )
    return topic


@router.get("/sns/topics/{topic_id}/subscriptions", response_model=list[SnsSubscriptionResponse])
def list_sns_subscriptions(
    topic_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[SnsSubscription]:
    topic = read_db.get(SnsTopic, topic_id)
    if topic is None or (current_user.role != "admin" and topic.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return list(
        read_db.scalars(select(SnsSubscription).where(SnsSubscription.topic_id == topic_id)).all()
    )


@router.post(
    "/sns/topics/{topic_id}/subscriptions",
    response_model=SnsSubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
)
def subscribe_sns_topic(
    topic_id: uuid.UUID,
    payload: SnsSubscribeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SnsSubscription:
    topic = db.get(SnsTopic, topic_id)
    if topic is None or (current_user.role != "admin" and topic.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    sub = SnsSubscription(
        topic_id=topic_id,
        user_id=current_user.id,
        protocol=payload.protocol,
        endpoint=payload.endpoint.strip(),
        status="confirmed",
        arn=f"{topic.arn}:{uuid.uuid4().hex[:8]}",
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub


@router.post("/sns/topics/{topic_id}/publish")
def publish_sns_message(
    topic_id: uuid.UUID,
    payload: SnsPublishRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> dict:
    topic = db.get(SnsTopic, topic_id)
    if topic is None or (current_user.role != "admin" and topic.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    subs = list(
        db.scalars(select(SnsSubscription).where(SnsSubscription.topic_id == topic_id)).all()
    )
    delivered: list[dict] = []
    for sub in subs:
        if sub.protocol == "sqs":
            target_q = db.scalar(
                select(SqsQueue).where(
                    SqsQueue.user_id == current_user.id, SqsQueue.name == sub.endpoint
                )
            )
            if target_q:
                db.add(
                    SqsMessage(
                        queue_id=target_q.id,
                        user_id=current_user.id,
                        body=json.dumps({"subject": payload.subject, "message": payload.message}),
                        attributes_json=json.dumps({"TopicArn": topic.arn}),
                        receipt_handle=f"rcpt-{uuid.uuid4().hex[:16]}",
                        visible_at=datetime.now(UTC),
                    )
                )
                delivered.append({"protocol": "sqs", "endpoint": sub.endpoint, "status": "queued"})
        elif sub.protocol == "lambda":
            fn = db.scalar(
                select(LambdaFunction).where(
                    LambdaFunction.user_id == current_user.id,
                    LambdaFunction.name == sub.endpoint,
                )
            )
            if fn:
                inv = LambdaInvocation(function_id=fn.id, user_id=current_user.id, status="pending")
                db.add(inv)
                db.commit()
                db.refresh(inv)
                job_queue.invoke_lambda_sync(
                    str(inv.id),
                    json.dumps({"subject": payload.subject, "message": payload.message}),
                    fn.timeout_sec,
                )
                delivered.append(
                    {"protocol": "lambda", "endpoint": sub.endpoint, "status": "invoked"}
                )
        else:
            delivered.append(
                {"protocol": sub.protocol, "endpoint": sub.endpoint, "status": "dispatched"}
            )
    db.commit()
    msg_id = str(uuid.uuid4())
    record_audit_event(
        db,
        event_source="sns.minicloud.local",
        event_name="Publish",
        user=current_user,
        resource_type="SNSTopic",
        resource_id=topic.id,
        request=request,
        details={"message_id": msg_id, "deliveries": len(delivered)},
    )
    return {"message_id": msg_id, "topic_arn": topic.arn, "deliveries": delivered}


@router.delete("/sns/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sns_topic(
    topic_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    topic = db.get(SnsTopic, topic_id)
    if topic is None or (current_user.role != "admin" and topic.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    db.delete(topic)
    db.commit()


# ---------- AWS Step Functions ----------


def _machine_to_response(m: StepStateMachine) -> StepMachineResponse:
    return StepMachineResponse(
        id=m.id,
        name=m.name,
        machine_type=m.machine_type,
        definition=json.loads(m.definition_json or "{}"),
        arn=m.arn,
        created_at=m.created_at,
    )


def _exec_to_response(ex: StepExecution) -> StepExecutionResponse:
    return StepExecutionResponse(
        id=ex.id,
        machine_id=ex.machine_id,
        name=ex.name,
        status=ex.status,
        input=json.loads(ex.input_json or "{}"),
        output=json.loads(ex.output_json or "{}"),
        trace=json.loads(ex.trace_json or "[]"),
        duration_ms=ex.duration_ms,
        created_at=ex.created_at,
    )


@router.get("/step-functions/machines", response_model=list[StepMachineResponse])
def list_step_machines(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[StepMachineResponse]:
    rows = read_db.scalars(
        select(StepStateMachine)
        .where(StepStateMachine.user_id == current_user.id)
        .order_by(StepStateMachine.created_at.desc())
    ).all()
    return [_machine_to_response(m) for m in rows]


@router.post(
    "/step-functions/machines",
    response_model=StepMachineResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_step_machine(
    payload: StepMachineCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StepMachineResponse:
    region = get_settings().region_code
    name = payload.name.strip()
    if "StartAt" not in payload.definition or "States" not in payload.definition:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ASL definition requires 'StartAt' and 'States' keys",
        )
    row = StepStateMachine(
        user_id=current_user.id,
        name=name,
        machine_type=payload.machine_type,
        definition_json=json.dumps(payload.definition),
        arn=build_arn("states", region, str(current_user.id), "stateMachine", name),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    record_audit_event(
        db,
        event_source="states.minicloud.local",
        event_name="CreateStateMachine",
        user=current_user,
        resource_type="StateMachine",
        resource_id=row.id,
        request=request,
        details={"name": row.name},
    )
    return _machine_to_response(row)


@router.get(
    "/step-functions/machines/{machine_id}/executions",
    response_model=list[StepExecutionResponse],
)
def list_step_executions(
    machine_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[StepExecutionResponse]:
    m = read_db.get(StepStateMachine, machine_id)
    if m is None or (current_user.role != "admin" and m.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="State machine not found")
    rows = read_db.scalars(
        select(StepExecution)
        .where(StepExecution.machine_id == machine_id)
        .order_by(StepExecution.created_at.desc())
    ).all()
    return [_exec_to_response(ex) for ex in rows]


@router.post(
    "/step-functions/machines/{machine_id}/executions",
    response_model=StepExecutionResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_step_execution(
    machine_id: uuid.UUID,
    payload: StepExecutionStartRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> StepExecutionResponse:
    m = db.get(StepStateMachine, machine_id)
    if m is None or (current_user.role != "admin" and m.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="State machine not found")
    definition = json.loads(m.definition_json or "{}")
    states: dict = definition.get("States", {})
    cur_name: str | None = definition.get("StartAt")
    cur_data: dict = dict(payload.input)
    trace: list[dict] = []
    status_str = "SUCCEEDED"
    started = time.perf_counter()

    for _ in range(25):
        if not cur_name or cur_name not in states:
            status_str = "FAILED"
            trace.append({"state": cur_name or "unknown", "type": "Unknown", "status": "FAILED"})
            break
        st = states[cur_name]
        st_type = str(st.get("Type", "Pass"))
        entry = {"state": cur_name, "type": st_type, "status": "Entered"}
        if st_type == "Pass":
            if "Result" in st and isinstance(st["Result"], dict):
                cur_data.update(st["Result"])
            entry["status"] = "Exited"
            trace.append(entry)
            if st.get("End"):
                break
            cur_name = st.get("Next")
        elif st_type == "Task":
            res_name = str(st.get("Resource", ""))
            fn = db.scalar(
                select(LambdaFunction).where(
                    LambdaFunction.user_id == current_user.id, LambdaFunction.name == res_name
                )
            )
            if fn:
                inv = LambdaInvocation(function_id=fn.id, user_id=current_user.id, status="pending")
                db.add(inv)
                db.commit()
                db.refresh(inv)
                job_queue.invoke_lambda_sync(str(inv.id), json.dumps(cur_data), fn.timeout_sec)
                db.refresh(inv)
                cur_data = {"lambda_output": inv.output, **cur_data}
            entry["status"] = "Exited"
            trace.append(entry)
            if st.get("End"):
                break
            cur_name = st.get("Next")
        elif st_type == "Choice":
            matched = st.get("Default")
            for rule in st.get("Choices", []):
                var_key = str(rule.get("Variable", "")).lstrip("$.")
                if "BooleanEquals" in rule and bool(cur_data.get(var_key)) == rule["BooleanEquals"]:
                    matched = rule.get("Next")
                    break
                if "StringEquals" in rule and str(cur_data.get(var_key)) == rule["StringEquals"]:
                    matched = rule.get("Next")
                    break
            entry["status"] = f"Branch->{matched}"
            trace.append(entry)
            cur_name = matched
        elif st_type == "Fail":
            status_str = "FAILED"
            entry["status"] = "FAILED"
            trace.append(entry)
            break
        else:
            entry["status"] = "SUCCEEDED" if st_type == "Succeed" else "Exited"
            trace.append(entry)
            if st_type == "Succeed" or st.get("End"):
                break
            cur_name = st.get("Next")

    ex = StepExecution(
        machine_id=machine_id,
        user_id=current_user.id,
        name=payload.name.strip(),
        status=status_str,
        input_json=json.dumps(payload.input),
        output_json=json.dumps(cur_data),
        trace_json=json.dumps(trace),
        duration_ms=max(1, int((time.perf_counter() - started) * 1000)),
    )
    db.add(ex)
    db.commit()
    db.refresh(ex)
    record_audit_event(
        db,
        event_source="states.minicloud.local",
        event_name="StartExecution",
        user=current_user,
        resource_type="StateMachine",
        resource_id=m.id,
        request=request,
        details={"execution_id": str(ex.id), "status": ex.status},
    )
    return _exec_to_response(ex)


@router.delete("/step-functions/machines/{machine_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_step_machine(
    machine_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    m = db.get(StepStateMachine, machine_id)
    if m is None or (current_user.role != "admin" and m.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="State machine not found")
    db.delete(m)
    db.commit()


# ---------- Amazon EventBridge ----------


def _rule_to_response(r: EventBridgeRule) -> EventBridgeRuleResponse:
    return EventBridgeRuleResponse(
        id=r.id,
        name=r.name,
        event_bus_name=r.event_bus_name,
        schedule_expression=r.schedule_expression,
        event_pattern=json.loads(r.event_pattern_json or "{}"),
        target_type=r.target_type,
        target_id=r.target_id,
        state=r.state,
        invocations_count=r.invocations_count,
        arn=r.arn,
        created_at=r.created_at,
    )


@router.get("/eventbridge/rules", response_model=list[EventBridgeRuleResponse])
def list_event_rules(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[EventBridgeRuleResponse]:
    rows = read_db.scalars(
        select(EventBridgeRule)
        .where(EventBridgeRule.user_id == current_user.id)
        .order_by(EventBridgeRule.created_at.desc())
    ).all()
    return [_rule_to_response(r) for r in rows]


@router.post(
    "/eventbridge/rules",
    response_model=EventBridgeRuleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_event_rule(
    payload: EventBridgeRuleCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EventBridgeRuleResponse:
    region = get_settings().region_code
    name = payload.name.strip()
    rule = EventBridgeRule(
        user_id=current_user.id,
        name=name,
        event_bus_name=payload.event_bus_name,
        schedule_expression=payload.schedule_expression,
        event_pattern_json=json.dumps(payload.event_pattern),
        target_type=payload.target_type,
        target_id=payload.target_id.strip(),
        state="ENABLED",
        arn=build_arn("events", region, str(current_user.id), "rule", name),
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    record_audit_event(
        db,
        event_source="events.minicloud.local",
        event_name="PutRule",
        user=current_user,
        resource_type="EventBridgeRule",
        resource_id=rule.id,
        request=request,
        details={"name": rule.name},
    )
    return _rule_to_response(rule)


@router.post("/eventbridge/events")
def put_eventbridge_event(
    payload: EventBridgePutEventRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    rules = list(
        db.scalars(
            select(EventBridgeRule).where(
                EventBridgeRule.user_id == current_user.id,
                EventBridgeRule.state == "ENABLED",
            )
        ).all()
    )
    matched_rules: list[str] = []
    for r in rules:
        pat = json.loads(r.event_pattern_json or "{}")
        sources = pat.get("source")
        if not sources or payload.source in sources:
            r.invocations_count += 1
            matched_rules.append(r.name)
            if r.target_type == "sqs" and r.target_id:
                q = db.scalar(
                    select(SqsQueue).where(
                        SqsQueue.user_id == current_user.id, SqsQueue.name == r.target_id
                    )
                )
                if q:
                    db.add(
                        SqsMessage(
                            queue_id=q.id,
                            user_id=current_user.id,
                            body=json.dumps(payload.model_dump()),
                            receipt_handle=f"rcpt-{uuid.uuid4().hex[:16]}",
                            visible_at=datetime.now(UTC),
                        )
                    )
    db.commit()
    record_audit_event(
        db,
        event_source="events.minicloud.local",
        event_name="PutEvents",
        user=current_user,
        resource_type="EventBridgeBus",
        resource_id=current_user.id,
        request=request,
        details={"source": payload.source, "matched_rules": matched_rules},
    )
    return {"event_id": str(uuid.uuid4()), "matched_rules": matched_rules}


@router.delete("/eventbridge/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event_rule(
    rule_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    r = db.get(EventBridgeRule, rule_id)
    if r is None or (current_user.role != "admin" and r.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")
    db.delete(r)
    db.commit()


# ---------- Amazon Bedrock ----------


@router.get("/bedrock/invocations", response_model=list[BedrockInvocationResponse])
def list_bedrock_invocations(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[BedrockInvocation]:
    return list(
        read_db.scalars(
            select(BedrockInvocation)
            .where(BedrockInvocation.user_id == current_user.id)
            .order_by(BedrockInvocation.created_at.desc())
            .limit(50)
        ).all()
    )


@router.post(
    "/bedrock/invoke",
    response_model=BedrockInvocationResponse,
    status_code=status.HTTP_201_CREATED,
)
def invoke_bedrock_model(
    payload: BedrockInvokeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BedrockInvocation:
    started = time.perf_counter()
    in_tok = max(1, len(payload.prompt.split()) + len(payload.system_prompt.split()))
    sys_note = f" [System Guardrail: {payload.system_prompt}]" if payload.system_prompt else ""
    reply = (
        f"Model {payload.model_id} response (temp={payload.temperature}):{sys_note}\n\n"
        f"Analyzed prompt ({in_tok} input tokens): {payload.prompt}\n"
        f"Recommendation: Configure IAM least-privilege roles, enable CloudTrail audit "
        f"logging, and deploy workloads in isolated tenant VPC subnets."
    )[: max(64, payload.max_tokens * 5)]
    out_tok = max(1, len(reply.split()))
    inv = BedrockInvocation(
        user_id=current_user.id,
        model_id=payload.model_id,
        prompt=payload.prompt,
        system_prompt=payload.system_prompt,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        response_text=reply,
        input_tokens=in_tok,
        output_tokens=out_tok,
        latency_ms=max(12, int((time.perf_counter() - started) * 1000) + 18),
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    record_audit_event(
        db,
        event_source="bedrock.minicloud.local",
        event_name="InvokeModel",
        user=current_user,
        resource_type="BedrockModel",
        resource_id=inv.id,
        request=request,
        details={"model_id": inv.model_id, "tokens": in_tok + out_tok},
    )
    return inv
