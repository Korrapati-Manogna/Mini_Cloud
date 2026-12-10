"""Security, Edge, & Infrastructure engines: KMS, Secrets, APIGW, R53, CloudFront, ECS, CFN, SSM."""

import json
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, get_read_db
from app.models import (
    ApiGatewayApi,
    ApiGatewayRoute,
    CloudFormationStack,
    CloudFrontDist,
    ContainerImage,
    DynamoTable,
    Ec2Snapshot,
    EcsClusterService,
    Instance,
    KmsKey,
    LambdaFunction,
    LambdaInvocation,
    Route53Record,
    Route53Zone,
    SecretItem,
    SnsTopic,
    SqsQueue,
    SsmCommandRun,
    SsmParameter,
    User,
)
from app.schemas import (
    ApiGatewayCreateRequest,
    ApiGatewayResponse,
    ApiGatewayRouteCreateRequest,
    ApiGatewayRouteResponse,
    CloudFormationCreateRequest,
    CloudFormationStackResponse,
    CloudFrontCreateRequest,
    CloudFrontResponse,
    EcsServiceCreateRequest,
    EcsServiceResponse,
    KmsCreateKeyRequest,
    KmsDataKeyResponse,
    KmsDecryptRequest,
    KmsDecryptResponse,
    KmsEncryptRequest,
    KmsEncryptResponse,
    KmsKeyResponse,
    Route53RecordCreateRequest,
    Route53RecordResponse,
    Route53ZoneCreateRequest,
    Route53ZoneResponse,
    SecretCreateRequest,
    SecretResponse,
    SecretRotateRequest,
    SecretValueResponse,
    SsmCommandRunResponse,
    SsmParameterPutRequest,
    SsmParameterResponse,
    SsmRunCommandRequest,
)
from app.security import get_current_user
from app.services.audit import record_audit_event
from app.services.aws_blueprints import build_arn
from app.services.catalog import ensure_catalog_seeded
from app.services.crypto_service import (
    generate_data_key,
    generate_kms_key_material_encrypted,
    kms_decrypt,
    kms_encrypt,
)
from app.services.job_queue import JobQueueBackend, get_job_queue

router = APIRouter(tags=["aws-engines-infra"])


# ---------- AWS KMS ----------


@router.get("/kms/keys", response_model=list[KmsKeyResponse])
def list_kms_keys(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[KmsKey]:
    return list(
        read_db.scalars(
            select(KmsKey)
            .where(KmsKey.user_id == current_user.id)
            .order_by(KmsKey.created_at.desc())
        ).all()
    )


@router.post("/kms/keys", response_model=KmsKeyResponse, status_code=status.HTTP_201_CREATED)
def create_kms_key(
    payload: KmsCreateKeyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KmsKey:
    region = get_settings().region_code
    key_id = uuid.uuid4()
    row = KmsKey(
        id=key_id,
        user_id=current_user.id,
        alias=payload.alias.strip(),
        description=payload.description.strip(),
        key_spec="SYMMETRIC_DEFAULT",
        key_material_enc=generate_kms_key_material_encrypted(),
        key_state="Enabled",
        rotation_enabled=False,
        arn=build_arn("kms", region, str(current_user.id), "key", str(key_id)),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    record_audit_event(
        db,
        event_source="kms.minicloud.local",
        event_name="CreateKey",
        user=current_user,
        resource_type="KMSKey",
        resource_id=row.id,
        request=request,
        details={"alias": row.alias},
    )
    return row


@router.post("/kms/keys/{key_id}/encrypt", response_model=KmsEncryptResponse)
def encrypt_with_kms_key(
    key_id: uuid.UUID,
    payload: KmsEncryptRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KmsEncryptResponse:
    key = db.get(KmsKey, key_id)
    if key is None or (current_user.role != "admin" and key.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KMS key not found")
    cipher = kms_encrypt(payload.plaintext, key.key_material_enc)
    record_audit_event(
        db,
        event_source="kms.minicloud.local",
        event_name="Encrypt",
        user=current_user,
        resource_type="KMSKey",
        resource_id=key.id,
        request=request,
        details={"alias": key.alias},
    )
    return KmsEncryptResponse(key_id=key.id, ciphertext=cipher)


@router.post("/kms/keys/{key_id}/decrypt", response_model=KmsDecryptResponse)
def decrypt_with_kms_key(
    key_id: uuid.UUID,
    payload: KmsDecryptRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KmsDecryptResponse:
    key = db.get(KmsKey, key_id)
    if key is None or (current_user.role != "admin" and key.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KMS key not found")
    try:
        plain = kms_decrypt(payload.ciphertext, key.key_material_enc)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    record_audit_event(
        db,
        event_source="kms.minicloud.local",
        event_name="Decrypt",
        user=current_user,
        resource_type="KMSKey",
        resource_id=key.id,
        request=request,
        details={"alias": key.alias},
    )
    return KmsDecryptResponse(key_id=key.id, plaintext=plain)


@router.post("/kms/keys/{key_id}/data-key", response_model=KmsDataKeyResponse)
def generate_kms_data_key(
    key_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> KmsDataKeyResponse:
    key = read_db.get(KmsKey, key_id)
    if key is None or (current_user.role != "admin" and key.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KMS key not found")
    plain_b64, cipher = generate_data_key(key.key_material_enc)
    return KmsDataKeyResponse(key_id=key.id, plaintext_b64=plain_b64, ciphertext=cipher)


@router.post("/kms/keys/{key_id}/rotate", response_model=KmsKeyResponse)
def enable_kms_rotation(
    key_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KmsKey:
    key = db.get(KmsKey, key_id)
    if key is None or (current_user.role != "admin" and key.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KMS key not found")
    key.rotation_enabled = True
    db.commit()
    db.refresh(key)
    return key


@router.delete("/kms/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_kms_key(
    key_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    key = db.get(KmsKey, key_id)
    if key is None or (current_user.role != "admin" and key.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KMS key not found")
    db.delete(key)
    db.commit()


# ---------- AWS Secrets Manager ----------


@router.get("/secrets", response_model=list[SecretResponse])
def list_secrets(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[SecretItem]:
    return list(
        read_db.scalars(
            select(SecretItem)
            .where(SecretItem.user_id == current_user.id)
            .order_by(SecretItem.created_at.desc())
        ).all()
    )


@router.post("/secrets", response_model=SecretResponse, status_code=status.HTTP_201_CREATED)
def create_secret(
    payload: SecretCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SecretItem:
    region = get_settings().region_code
    key_material = None
    if payload.kms_key_id:
        k = db.get(KmsKey, payload.kms_key_id)
        if k is None or (current_user.role != "admin" and k.user_id != current_user.id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KMS key not found")
        key_material = k.key_material_enc
    name = payload.name.strip()
    sec = SecretItem(
        user_id=current_user.id,
        name=name,
        description=payload.description.strip(),
        kms_key_id=payload.kms_key_id,
        ciphertext=kms_encrypt(payload.secret_value, key_material),
        version_id=f"v1-{uuid.uuid4().hex[:12]}",
        rotation_count=0,
        arn=build_arn("secretsmanager", region, str(current_user.id), "secret", name),
    )
    db.add(sec)
    db.commit()
    db.refresh(sec)
    record_audit_event(
        db,
        event_source="secretsmanager.minicloud.local",
        event_name="CreateSecret",
        user=current_user,
        resource_type="Secret",
        resource_id=sec.id,
        request=request,
        details={"name": sec.name},
    )
    return sec


@router.get("/secrets/{secret_id}/value", response_model=SecretValueResponse)
def get_secret_value(
    secret_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SecretValueResponse:
    sec = db.get(SecretItem, secret_id)
    if sec is None or (current_user.role != "admin" and sec.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Secret not found")
    key_material = None
    if sec.kms_key_id:
        k = db.get(KmsKey, sec.kms_key_id)
        key_material = k.key_material_enc if k else None
    plain = kms_decrypt(sec.ciphertext, key_material)
    record_audit_event(
        db,
        event_source="secretsmanager.minicloud.local",
        event_name="GetSecretValue",
        user=current_user,
        resource_type="Secret",
        resource_id=sec.id,
        request=request,
        details={"name": sec.name, "version_id": sec.version_id},
    )
    return SecretValueResponse(
        id=sec.id,
        name=sec.name,
        version_id=sec.version_id,
        secret_value=plain,
        arn=sec.arn,
    )


@router.post("/secrets/{secret_id}/rotate", response_model=SecretResponse)
def rotate_secret(
    secret_id: uuid.UUID,
    payload: SecretRotateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SecretItem:
    sec = db.get(SecretItem, secret_id)
    if sec is None or (current_user.role != "admin" and sec.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Secret not found")
    key_material = None
    if sec.kms_key_id:
        k = db.get(KmsKey, sec.kms_key_id)
        key_material = k.key_material_enc if k else None
    new_val = payload.new_value or f"rot-{uuid.uuid4().hex}"
    sec.ciphertext = kms_encrypt(new_val, key_material)
    sec.rotation_count += 1
    sec.version_id = f"v{sec.rotation_count + 1}-{uuid.uuid4().hex[:12]}"
    sec.last_rotated_at = datetime.now(UTC)
    db.commit()
    db.refresh(sec)
    record_audit_event(
        db,
        event_source="secretsmanager.minicloud.local",
        event_name="RotateSecret",
        user=current_user,
        resource_type="Secret",
        resource_id=sec.id,
        request=request,
        details={"name": sec.name, "version_id": sec.version_id},
    )
    return sec


@router.delete("/secrets/{secret_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_secret(
    secret_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    sec = db.get(SecretItem, secret_id)
    if sec is None or (current_user.role != "admin" and sec.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Secret not found")
    db.delete(sec)
    db.commit()


# ---------- Amazon API Gateway ----------


def _api_to_response(db: Session, api_row: ApiGatewayApi) -> ApiGatewayResponse:
    routes = db.scalars(
        select(ApiGatewayRoute)
        .where(ApiGatewayRoute.api_id == api_row.id)
        .order_by(ApiGatewayRoute.created_at.asc())
    ).all()
    return ApiGatewayResponse(
        id=api_row.id,
        name=api_row.name,
        protocol=api_row.protocol,
        stage_name=api_row.stage_name,
        description=api_row.description,
        arn=api_row.arn,
        invoke_base_path=f"/apigw/invoke/{api_row.id}/{api_row.stage_name}",
        routes=[
            ApiGatewayRouteResponse(
                id=r.id,
                api_id=r.api_id,
                method=r.method,
                path=r.path,
                target_type=r.target_type,
                target_ref=r.target_ref,
                response_template=json.loads(r.response_template_json or "{}"),
                created_at=r.created_at,
            )
            for r in routes
        ],
        created_at=api_row.created_at,
    )


@router.get("/apigw/apis", response_model=list[ApiGatewayResponse])
def list_apigw_apis(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[ApiGatewayResponse]:
    rows = read_db.scalars(
        select(ApiGatewayApi)
        .where(ApiGatewayApi.user_id == current_user.id)
        .order_by(ApiGatewayApi.created_at.desc())
    ).all()
    return [_api_to_response(read_db, a) for a in rows]


@router.post("/apigw/apis", response_model=ApiGatewayResponse, status_code=status.HTTP_201_CREATED)
def create_apigw_api(
    payload: ApiGatewayCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiGatewayResponse:
    region = get_settings().region_code
    api_id = uuid.uuid4()
    row = ApiGatewayApi(
        id=api_id,
        user_id=current_user.id,
        name=payload.name.strip(),
        protocol=payload.protocol,
        stage_name=payload.stage_name.strip(),
        description=payload.description.strip(),
        arn=build_arn("apigateway", region, str(current_user.id), "apis", str(api_id)),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    record_audit_event(
        db,
        event_source="apigateway.minicloud.local",
        event_name="CreateApi",
        user=current_user,
        resource_type="ApiGatewayApi",
        resource_id=row.id,
        request=request,
        details={"name": row.name, "stage": row.stage_name},
    )
    return _api_to_response(db, row)


@router.post(
    "/apigw/apis/{api_id}/routes",
    response_model=ApiGatewayRouteResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_apigw_route(
    api_id: uuid.UUID,
    payload: ApiGatewayRouteCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiGatewayRouteResponse:
    api_row = db.get(ApiGatewayApi, api_id)
    if api_row is None or (current_user.role != "admin" and api_row.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API not found")
    clean_path = "/" + payload.path.strip().lstrip("/")
    rt = ApiGatewayRoute(
        api_id=api_id,
        user_id=current_user.id,
        method=payload.method.upper(),
        path=clean_path,
        target_type=payload.target_type,
        target_ref=payload.target_ref.strip(),
        response_template_json=json.dumps(payload.response_template),
    )
    db.add(rt)
    db.commit()
    db.refresh(rt)
    return ApiGatewayRouteResponse(
        id=rt.id,
        api_id=rt.api_id,
        method=rt.method,
        path=rt.path,
        target_type=rt.target_type,
        target_ref=rt.target_ref,
        response_template=json.loads(rt.response_template_json or "{}"),
        created_at=rt.created_at,
    )


@router.api_route(
    "/apigw/invoke/{api_id}/{stage}/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE"]
)
def invoke_apigw_endpoint(
    api_id: uuid.UUID,
    stage: str,
    full_path: str,
    request: Request,
    db: Session = Depends(get_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> dict:
    """Live API Gateway route dispatcher executing Lambda, SQS, or mock templates."""
    api_row = db.get(ApiGatewayApi, api_id)
    if api_row is None or api_row.stage_name != stage:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API stage not found")
    target_path = "/" + full_path.lstrip("/")
    rt = db.scalar(
        select(ApiGatewayRoute).where(
            ApiGatewayRoute.api_id == api_id,
            ApiGatewayRoute.method == request.method.upper(),
            ApiGatewayRoute.path == target_path,
        )
    )
    if rt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Route not found")
    if rt.target_type == "lambda" and rt.target_ref:
        fn = db.scalar(
            select(LambdaFunction).where(
                LambdaFunction.user_id == api_row.user_id,
                LambdaFunction.name == rt.target_ref,
            )
        )
        if fn:
            inv = LambdaInvocation(function_id=fn.id, user_id=api_row.user_id, status="pending")
            db.add(inv)
            db.commit()
            db.refresh(inv)
            job_queue.invoke_lambda_sync(
                str(inv.id),
                json.dumps({"httpMethod": request.method, "path": target_path}),
                fn.timeout_sec,
            )
            db.refresh(inv)
            return {
                "status": inv.status,
                "lambda_output": inv.output,
                "duration_ms": inv.duration_ms,
            }
    tpl = json.loads(rt.response_template_json or "{}")
    return tpl or {"ok": True, "api": api_row.name, "stage": stage, "path": target_path}


@router.delete("/apigw/apis/{api_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_apigw_api(
    api_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    api_row = db.get(ApiGatewayApi, api_id)
    if api_row is None or (current_user.role != "admin" and api_row.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API not found")
    db.delete(api_row)
    db.commit()


# ---------- Amazon Route 53 ----------


def _zone_to_response(db: Session, z: Route53Zone) -> Route53ZoneResponse:
    records = db.scalars(
        select(Route53Record)
        .where(Route53Record.zone_id == z.id)
        .order_by(Route53Record.created_at.asc())
    ).all()
    return Route53ZoneResponse(
        id=z.id,
        domain_name=z.domain_name,
        is_private=z.is_private,
        comment=z.comment,
        arn=z.arn,
        records=[
            Route53RecordResponse(
                id=r.id,
                zone_id=r.zone_id,
                record_name=r.record_name,
                record_type=r.record_type,
                ttl=r.ttl,
                values=json.loads(r.values_json or "[]"),
                created_at=r.created_at,
            )
            for r in records
        ],
        created_at=z.created_at,
    )


@router.get("/route53/zones", response_model=list[Route53ZoneResponse])
def list_route53_zones(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[Route53ZoneResponse]:
    rows = read_db.scalars(
        select(Route53Zone)
        .where(Route53Zone.user_id == current_user.id)
        .order_by(Route53Zone.created_at.desc())
    ).all()
    return [_zone_to_response(read_db, z) for z in rows]


@router.post(
    "/route53/zones", response_model=Route53ZoneResponse, status_code=status.HTTP_201_CREATED
)
def create_route53_zone(
    payload: Route53ZoneCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Route53ZoneResponse:
    z_id = uuid.uuid4()
    z = Route53Zone(
        id=z_id,
        user_id=current_user.id,
        domain_name=payload.domain_name.strip().lower(),
        is_private=payload.is_private,
        comment=payload.comment.strip(),
        arn=build_arn(
            "route53", "", str(current_user.id), "hostedzone", str(z_id), global_service=True
        ),
    )
    db.add(z)
    db.commit()
    db.refresh(z)
    record_audit_event(
        db,
        event_source="route53.minicloud.local",
        event_name="CreateHostedZone",
        user=current_user,
        resource_type="HostedZone",
        resource_id=z.id,
        request=request,
        details={"domain": z.domain_name},
    )
    return _zone_to_response(db, z)


@router.post(
    "/route53/zones/{zone_id}/records",
    response_model=Route53RecordResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_route53_record(
    zone_id: uuid.UUID,
    payload: Route53RecordCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Route53RecordResponse:
    z = db.get(Route53Zone, zone_id)
    if z is None or (current_user.role != "admin" and z.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hosted zone not found")
    rec = Route53Record(
        zone_id=zone_id,
        user_id=current_user.id,
        record_name=payload.record_name.strip().lower(),
        record_type=payload.record_type,
        ttl=payload.ttl,
        values_json=json.dumps(payload.values),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return Route53RecordResponse(
        id=rec.id,
        zone_id=rec.zone_id,
        record_name=rec.record_name,
        record_type=rec.record_type,
        ttl=rec.ttl,
        values=json.loads(rec.values_json or "[]"),
        created_at=rec.created_at,
    )


@router.delete("/route53/zones/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_route53_zone(
    zone_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    z = db.get(Route53Zone, zone_id)
    if z is None or (current_user.role != "admin" and z.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hosted zone not found")
    db.delete(z)
    db.commit()


# ---------- Amazon CloudFront ----------


@router.get("/cloudfront/distributions", response_model=list[CloudFrontResponse])
def list_cloudfront_dists(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[CloudFrontDist]:
    return list(
        read_db.scalars(
            select(CloudFrontDist)
            .where(CloudFrontDist.user_id == current_user.id)
            .order_by(CloudFrontDist.created_at.desc())
        ).all()
    )


@router.post(
    "/cloudfront/distributions",
    response_model=CloudFrontResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_cloudfront_dist(
    payload: CloudFrontCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CloudFrontDist:
    d_id = uuid.uuid4()
    domain = f"d{d_id.hex[:12]}.cloudfront.minicloud.local"
    dist = CloudFrontDist(
        id=d_id,
        user_id=current_user.id,
        domain_name=domain,
        origin_domain=payload.origin_domain.strip(),
        origin_type=payload.origin_type,
        price_class=payload.price_class,
        enabled=True,
        arn=build_arn(
            "cloudfront", "", str(current_user.id), "distribution", str(d_id), global_service=True
        ),
    )
    db.add(dist)
    db.commit()
    db.refresh(dist)
    record_audit_event(
        db,
        event_source="cloudfront.minicloud.local",
        event_name="CreateDistribution",
        user=current_user,
        resource_type="CloudFrontDistribution",
        resource_id=dist.id,
        request=request,
        details={"domain": dist.domain_name, "origin": dist.origin_domain},
    )
    return dist


@router.post("/cloudfront/distributions/{dist_id}/invalidate", response_model=CloudFrontResponse)
def invalidate_cloudfront(
    dist_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CloudFrontDist:
    dist = db.get(CloudFrontDist, dist_id)
    if dist is None or (current_user.role != "admin" and dist.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Distribution not found")
    dist.invalidation_count += 1
    dist.last_invalidated_at = datetime.now(UTC)
    db.commit()
    db.refresh(dist)
    record_audit_event(
        db,
        event_source="cloudfront.minicloud.local",
        event_name="CreateInvalidation",
        user=current_user,
        resource_type="CloudFrontDistribution",
        resource_id=dist.id,
        request=request,
        details={"count": dist.invalidation_count},
    )
    return dist


@router.delete("/cloudfront/distributions/{dist_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_cloudfront_dist(
    dist_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    dist = db.get(CloudFrontDist, dist_id)
    if dist is None or (current_user.role != "admin" and dist.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Distribution not found")
    db.delete(dist)
    db.commit()


# ---------- Containers: ECS / EKS / Fargate / ECR ----------


def _ecs_to_response(svc: EcsClusterService) -> EcsServiceResponse:
    return EcsServiceResponse(
        id=svc.id,
        orchestrator=svc.orchestrator,
        cluster_name=svc.cluster_name,
        service_name=svc.service_name,
        image_uri=svc.image_uri,
        desired_count=svc.desired_count,
        running_count=svc.running_count,
        cpu_limit=svc.cpu_limit,
        memory_limit_mb=svc.memory_limit_mb,
        container_ids=json.loads(svc.container_ids_json or "[]"),
        status=svc.status,
        arn=svc.arn,
        created_at=svc.created_at,
    )


@router.get("/containers/services", response_model=list[EcsServiceResponse])
def list_ecs_services(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[EcsServiceResponse]:
    rows = read_db.scalars(
        select(EcsClusterService)
        .where(EcsClusterService.user_id == current_user.id)
        .order_by(EcsClusterService.created_at.desc())
    ).all()
    return [_ecs_to_response(s) for s in rows]


@router.post(
    "/containers/services",
    response_model=EcsServiceResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_ecs_service(
    payload: EcsServiceCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> EcsServiceResponse:
    region = get_settings().region_code
    svc = EcsClusterService(
        user_id=current_user.id,
        orchestrator=payload.orchestrator,
        cluster_name=payload.cluster_name.strip(),
        service_name=payload.service_name.strip(),
        image_uri=payload.image_uri.strip(),
        desired_count=payload.desired_count,
        running_count=0,
        cpu_limit=payload.cpu_limit,
        memory_limit_mb=payload.memory_limit_mb,
        status="PROVISIONING",
        arn=build_arn(
            payload.orchestrator.lower(),
            region,
            str(current_user.id),
            "service",
            f"{payload.cluster_name.strip()}/{payload.service_name.strip()}",
        ),
    )
    db.add(svc)
    db.commit()
    db.refresh(svc)
    job_queue.enqueue_ecs_launch(str(svc.id))
    db.refresh(svc)
    record_audit_event(
        db,
        event_source="ecs.minicloud.local",
        event_name="CreateService",
        user=current_user,
        resource_type=payload.orchestrator,
        resource_id=svc.id,
        request=request,
        details={"cluster": svc.cluster_name, "service": svc.service_name},
    )
    return _ecs_to_response(svc)


@router.get("/containers/ecr/images")
def list_ecr_images(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[dict]:
    ensure_catalog_seeded(read_db)
    catalog_imgs = read_db.scalars(
        select(ContainerImage).where(ContainerImage.is_active.is_(True))
    ).all()
    snaps = read_db.scalars(select(Ec2Snapshot).where(Ec2Snapshot.user_id == current_user.id)).all()
    items = [
        {"repository": img.display_name, "uri": img.image_uri, "source": "Public/Vetted Catalog"}
        for img in catalog_imgs
    ]
    items.extend(
        {
            "repository": s.name,
            "uri": s.image_tag,
            "source": f"Private ECR Snapshot ({s.size_mb} MB)",
        }
        for s in snaps
    )
    return items


@router.delete("/containers/services/{service_id}", status_code=status.HTTP_202_ACCEPTED)
def delete_ecs_service(
    service_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> None:
    svc = db.get(EcsClusterService, service_id)
    if svc is None or (current_user.role != "admin" and svc.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found")
    cids = json.loads(svc.container_ids_json or "[]")
    db.delete(svc)
    db.commit()
    job_queue.enqueue_ecs_terminate(cids)


# ---------- AWS CloudFormation ----------


def _stack_to_response(st: CloudFormationStack) -> CloudFormationStackResponse:
    return CloudFormationStackResponse(
        id=st.id,
        stack_name=st.stack_name,
        template=json.loads(st.template_json or "{}"),
        parameters=json.loads(st.parameters_json or "{}"),
        outputs=json.loads(st.outputs_json or "{}"),
        created_resources=json.loads(st.created_resources_json or "[]"),
        status=st.status,
        arn=st.arn,
        created_at=st.created_at,
    )


@router.get("/cloudformation/stacks", response_model=list[CloudFormationStackResponse])
def list_cfn_stacks(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[CloudFormationStackResponse]:
    rows = read_db.scalars(
        select(CloudFormationStack)
        .where(CloudFormationStack.user_id == current_user.id)
        .order_by(CloudFormationStack.created_at.desc())
    ).all()
    return [_stack_to_response(s) for s in rows]


@router.post(
    "/cloudformation/stacks",
    response_model=CloudFormationStackResponse,
    status_code=status.HTTP_201_CREATED,
)
def deploy_cfn_stack(
    payload: CloudFormationCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CloudFormationStackResponse:
    region = get_settings().region_code
    resources_def = payload.template.get("Resources", {})
    if not isinstance(resources_def, dict) or not resources_def:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CloudFormation template must include a non-empty 'Resources' object",
        )
    created: list[dict] = []
    outputs: dict[str, str] = {}
    stack_name = payload.stack_name.strip()

    for logical_id, spec in resources_def.items():
        if not isinstance(spec, dict):
            continue
        rtype = str(spec.get("Type", ""))
        props = spec.get("Properties") or {}
        if rtype == "AWS::DynamoDB::Table":
            tname = str(props.get("TableName") or f"{stack_name}-{logical_id}")
            tbl = DynamoTable(
                user_id=current_user.id,
                name=tname,
                partition_key=str(props.get("PartitionKey") or "id"),
                arn=build_arn("dynamodb", region, str(current_user.id), "table", tname),
            )
            db.add(tbl)
            db.flush()
            created.append(
                {"logical_id": logical_id, "type": rtype, "id": str(tbl.id), "kind": "dynamo"}
            )
            outputs[logical_id] = tbl.arn
        elif rtype == "AWS::SQS::Queue":
            qname = str(props.get("QueueName") or f"{stack_name}-{logical_id}")
            q = SqsQueue(
                user_id=current_user.id,
                name=qname,
                arn=build_arn("sqs", region, str(current_user.id), "", qname),
                url=f"https://sqs.{region}.minicloud.local/{qname}",
            )
            db.add(q)
            db.flush()
            created.append(
                {"logical_id": logical_id, "type": rtype, "id": str(q.id), "kind": "sqs"}
            )
            outputs[logical_id] = q.arn
        elif rtype == "AWS::SNS::Topic":
            tname = str(props.get("TopicName") or f"{stack_name}-{logical_id}")
            top = SnsTopic(
                user_id=current_user.id,
                name=tname,
                arn=build_arn("sns", region, str(current_user.id), "", tname),
            )
            db.add(top)
            db.flush()
            created.append(
                {"logical_id": logical_id, "type": rtype, "id": str(top.id), "kind": "sns"}
            )
            outputs[logical_id] = top.arn
        elif rtype == "AWS::KMS::Key":
            k_id = uuid.uuid4()
            alias = f"alias/{stack_name}-{logical_id}"
            km = KmsKey(
                id=k_id,
                user_id=current_user.id,
                alias=alias,
                key_material_enc=generate_kms_key_material_encrypted(),
                arn=build_arn("kms", region, str(current_user.id), "key", str(k_id)),
            )
            db.add(km)
            db.flush()
            created.append(
                {"logical_id": logical_id, "type": rtype, "id": str(km.id), "kind": "kms"}
            )
            outputs[logical_id] = km.arn
        else:
            outputs[logical_id] = f"provisioned:{rtype}:{stack_name}-{logical_id}"
            created.append(
                {"logical_id": logical_id, "type": rtype, "id": logical_id, "kind": "generic"}
            )

    st = CloudFormationStack(
        user_id=current_user.id,
        stack_name=stack_name,
        template_json=json.dumps(payload.template),
        parameters_json=json.dumps(payload.parameters),
        outputs_json=json.dumps(outputs),
        created_resources_json=json.dumps(created),
        status="CREATE_COMPLETE",
        arn=build_arn("cloudformation", region, str(current_user.id), "stack", stack_name),
    )
    db.add(st)
    db.commit()
    db.refresh(st)
    record_audit_event(
        db,
        event_source="cloudformation.minicloud.local",
        event_name="CreateStack",
        user=current_user,
        resource_type="CloudFormationStack",
        resource_id=st.id,
        request=request,
        details={"stack_name": st.stack_name, "resources": len(created)},
    )
    return _stack_to_response(st)


@router.delete("/cloudformation/stacks/{stack_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_cfn_stack(
    stack_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    st = db.get(CloudFormationStack, stack_id)
    if st is None or (current_user.role != "admin" and st.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stack not found")
    created = json.loads(st.created_resources_json or "[]")
    model_map = {"dynamo": DynamoTable, "sqs": SqsQueue, "sns": SnsTopic, "kms": KmsKey}
    for res in created:
        cls = model_map.get(res.get("kind", ""))
        if cls:
            try:
                obj = db.get(cls, uuid.UUID(res["id"]))
                if obj and obj.user_id == st.user_id:
                    db.delete(obj)
            except (ValueError, KeyError):
                pass
    sname = st.stack_name
    db.delete(st)
    db.commit()
    record_audit_event(
        db,
        event_source="cloudformation.minicloud.local",
        event_name="DeleteStack",
        user=current_user,
        resource_type="CloudFormationStack",
        resource_id=stack_id,
        request=request,
        details={"stack_name": sname},
    )


# ---------- AWS Systems Manager (SSM) ----------


@router.get("/ssm/parameters", response_model=list[SsmParameterResponse])
def list_ssm_parameters(
    decrypt: bool = False,
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[SsmParameterResponse]:
    rows = read_db.scalars(
        select(SsmParameter)
        .where(SsmParameter.user_id == current_user.id)
        .order_by(SsmParameter.name.asc())
    ).all()
    out: list[SsmParameterResponse] = []
    for p in rows:
        val = p.value_ciphertext
        if p.param_type == "SecureString":
            val = kms_decrypt(p.value_ciphertext) if decrypt else "******** (SecureString)"
        out.append(
            SsmParameterResponse(
                id=p.id,
                name=p.name,
                param_type=p.param_type,
                value=val,
                version=p.version,
                arn=p.arn,
                updated_at=p.updated_at,
            )
        )
    return out


@router.post(
    "/ssm/parameters", response_model=SsmParameterResponse, status_code=status.HTTP_201_CREATED
)
def put_ssm_parameter(
    payload: SsmParameterPutRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SsmParameterResponse:
    region = get_settings().region_code
    name = "/" + payload.name.strip().lstrip("/")
    stored_val = (
        kms_encrypt(payload.value) if payload.param_type == "SecureString" else payload.value
    )
    existing = db.scalar(
        select(SsmParameter).where(
            SsmParameter.user_id == current_user.id, SsmParameter.name == name
        )
    )
    now = datetime.now(UTC)
    if existing:
        existing.param_type = payload.param_type
        existing.value_ciphertext = stored_val
        existing.version += 1
        existing.updated_at = now
        db.commit()
        db.refresh(existing)
        p = existing
    else:
        p = SsmParameter(
            user_id=current_user.id,
            name=name,
            param_type=payload.param_type,
            value_ciphertext=stored_val,
            kms_key_id=payload.kms_key_id,
            version=1,
            arn=build_arn("ssm", region, str(current_user.id), "parameter", name.lstrip("/")),
            updated_at=now,
        )
        db.add(p)
        db.commit()
        db.refresh(p)
    record_audit_event(
        db,
        event_source="ssm.minicloud.local",
        event_name="PutParameter",
        user=current_user,
        resource_type="SSMParameter",
        resource_id=p.id,
        request=request,
        details={"name": p.name, "type": p.param_type},
    )
    return SsmParameterResponse(
        id=p.id,
        name=p.name,
        param_type=p.param_type,
        value="******** (SecureString)" if p.param_type == "SecureString" else payload.value,
        version=p.version,
        arn=p.arn,
        updated_at=p.updated_at,
    )


@router.delete("/ssm/parameters/{param_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ssm_parameter(
    param_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    p = db.get(SsmParameter, param_id)
    if p is None or (current_user.role != "admin" and p.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parameter not found")
    db.delete(p)
    db.commit()


@router.get("/ssm/commands", response_model=list[SsmCommandRunResponse])
def list_ssm_commands(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[SsmCommandRun]:
    return list(
        read_db.scalars(
            select(SsmCommandRun)
            .where(SsmCommandRun.user_id == current_user.id)
            .order_by(SsmCommandRun.created_at.desc())
            .limit(50)
        ).all()
    )


@router.post(
    "/ssm/commands", response_model=SsmCommandRunResponse, status_code=status.HTTP_201_CREATED
)
def run_ssm_command(
    payload: SsmRunCommandRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    job_queue: JobQueueBackend = Depends(get_job_queue),
) -> SsmCommandRun:
    inst = db.get(Instance, payload.instance_id)
    if inst is None or (current_user.role != "admin" and inst.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Instance not found")
    run = SsmCommandRun(
        user_id=current_user.id,
        instance_id=inst.id,
        command_text=payload.command.strip(),
        status="InProgress",
        output="",
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    job_queue.run_ssm_command(str(run.id))
    db.refresh(run)
    record_audit_event(
        db,
        event_source="ssm.minicloud.local",
        event_name="SendCommand",
        user=current_user,
        resource_type="EC2Instance",
        resource_id=inst.id,
        request=request,
        details={"command": run.command_text, "status": run.status},
    )
    return run
