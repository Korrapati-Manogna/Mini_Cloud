"""Dynamic AWS control-plane catalog seeding and lookup helpers.

Why DB-backed service catalog:
- Eliminates hardcoded instance sizes, pricing, AMIs, and region metadata from
  both the React Console and API validation code.
- Lets admins manage regions, instance types, and vetted container AMIs live
  via control-plane endpoints while falling back cleanly on fresh test DBs.
"""

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import AwsService, ContainerImage, InstanceTypeCatalog, Region
from app.services.aws_blueprints import DEEP_CONSOLE_ROUTES, build_service_blueprint
from app.services.aws_catalog_data import AWS_SERVICES_SEED


def _is_read_only_session(db: Session) -> bool:
    try:
        bind = db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            val = db.execute(text("SHOW transaction_read_only")).scalar()
            return str(val).lower() == "on"
    except Exception:
        pass
    return False


def _needs_catalog_seed(db: Session) -> bool:
    if (db.scalar(select(func.count(Region.code))) or 0) == 0:
        return True
    if (db.scalar(select(func.count(InstanceTypeCatalog.name))) or 0) == 0:
        return True
    if (db.scalar(select(func.count(ContainerImage.id))) or 0) == 0:
        return True
    if (db.scalar(select(func.count(AwsService.slug))) or 0) < len(AWS_SERVICES_SEED):
        return True
    empty_bp = (
        db.scalar(
            select(func.count(AwsService.slug)).where(AwsService.blueprint_json.in_(["", "{}"]))
        )
        or 0
    )
    if empty_bp > 0:
        return True
    stale_deep = (
        db.scalar(
            select(func.count(AwsService.slug)).where(
                AwsService.slug.in_(list(DEEP_CONSOLE_ROUTES.keys())),
                AwsService.has_deep_console.is_(False),
            )
        )
        or 0
    )
    return stale_deep > 0


def ensure_catalog_seeded(db: Session) -> None:
    """Idempotently populate default catalog rows without writing on read-only replicas."""
    if not _needs_catalog_seed(db):
        return
    if _is_read_only_session(db):
        primary_db = SessionLocal()
        try:
            _ensure_catalog_seeded_writable(primary_db)
        finally:
            primary_db.close()
        return
    _ensure_catalog_seeded_writable(db)


def _ensure_catalog_seeded_writable(db: Session) -> None:
    """Write missing catalog defaults or blueprints on a primary writable DB session."""
    settings = get_settings()
    changed = False

    if (db.scalar(select(func.count(Region.code))) or 0) == 0:
        db.add(
            Region(
                code=settings.region_code,
                name=settings.region_name,
                availability_zone=settings.availability_zone,
                endpoint_suffix=settings.instance_domain_suffix,
                is_default=True,
                is_active=True,
            )
        )
        changed = True

    if (db.scalar(select(func.count(InstanceTypeCatalog.name))) or 0) == 0:
        db.add_all(
            [
                InstanceTypeCatalog(
                    name="small",
                    display_name="mc.small",
                    cpu_limit=0.5,
                    memory_limit_mb=256,
                    hourly_rate_usd=0.02,
                    description="Lightweight web and development containers",
                    sort_order=1,
                    is_active=True,
                ),
                InstanceTypeCatalog(
                    name="medium",
                    display_name="mc.medium",
                    cpu_limit=1.0,
                    memory_limit_mb=512,
                    hourly_rate_usd=0.05,
                    description="Balanced general-purpose application workloads",
                    sort_order=2,
                    is_active=True,
                ),
                InstanceTypeCatalog(
                    name="large",
                    display_name="mc.large",
                    cpu_limit=2.0,
                    memory_limit_mb=1024,
                    hourly_rate_usd=0.10,
                    description="High-concurrency compute workloads",
                    sort_order=3,
                    is_active=True,
                ),
            ]
        )
        changed = True

    if (db.scalar(select(func.count(ContainerImage.id))) or 0) == 0:
        db.add_all(
            [
                ContainerImage(
                    image_uri=settings.default_instance_image,
                    display_name="Nginx Unprivileged (Alpine)",
                    description="Rootless HTTP server routed via instance-<id> reverse proxy",
                    default_command=None,
                    is_default=True,
                    is_active=True,
                ),
                ContainerImage(
                    image_uri="alpine:latest",
                    display_name="Alpine Linux Base",
                    description="Minimal Alpine Linux sandbox container",
                    default_command="sleep infinity",
                    is_default=False,
                    is_active=True,
                ),
            ]
        )
        changed = True

    existing_services = {row.slug: row for row in db.scalars(select(AwsService)).all()}
    if not existing_services:
        for idx, item in enumerate(AWS_SERVICES_SEED, start=1):
            slug = item["slug"]
            route_override = DEEP_CONSOLE_ROUTES.get(slug)
            console_route = route_override[0] if route_override else item["console_route"]
            primitive_type = route_override[1] if route_override else item["primitive_type"]
            has_deep = slug in DEEP_CONSOLE_ROUTES or item["has_deep_console"]
            blueprint = build_service_blueprint(
                slug=slug,
                name=item["name"],
                short_name=item["short_name"],
                category=item["category"],
                console_route=console_route,
                has_deep_console=has_deep,
            )
            import json

            db.add(
                AwsService(
                    slug=slug,
                    name=item["name"],
                    short_name=item["short_name"],
                    category=item["category"],
                    description=item["description"],
                    console_route=console_route,
                    has_deep_console=has_deep,
                    primitive_type=primitive_type,
                    blueprint_json=json.dumps(blueprint),
                    sort_order=idx,
                    is_active=True,
                )
            )
        changed = True
    else:
        import json

        for item in AWS_SERVICES_SEED:
            slug = item["slug"]
            row = existing_services.get(slug)
            if row is None:
                continue
            route_override = DEEP_CONSOLE_ROUTES.get(slug)
            desired_route = route_override[0] if route_override else item["console_route"]
            desired_prim = route_override[1] if route_override else item["primitive_type"]
            desired_deep = slug in DEEP_CONSOLE_ROUTES or item["has_deep_console"]
            if (
                row.blueprint_json in ("", "{}")
                or row.console_route != desired_route
                or row.has_deep_console != desired_deep
            ):
                blueprint = build_service_blueprint(
                    slug=slug,
                    name=row.name,
                    short_name=row.short_name,
                    category=row.category,
                    console_route=desired_route,
                    has_deep_console=desired_deep,
                )
                row.console_route = desired_route
                row.primitive_type = desired_prim
                row.has_deep_console = desired_deep
                row.blueprint_json = json.dumps(blueprint)
                changed = True

    if changed:
        db.commit()


def list_regions(db: Session, active_only: bool = True) -> list[Region]:
    ensure_catalog_seeded(db)
    stmt = select(Region)
    if active_only:
        stmt = stmt.where(Region.is_active.is_(True))
    stmt = stmt.order_by(Region.is_default.desc(), Region.code.asc())
    return list(db.scalars(stmt).all())


def list_instance_types(db: Session, active_only: bool = True) -> list[InstanceTypeCatalog]:
    ensure_catalog_seeded(db)
    stmt = select(InstanceTypeCatalog)
    if active_only:
        stmt = stmt.where(InstanceTypeCatalog.is_active.is_(True))
    stmt = stmt.order_by(InstanceTypeCatalog.sort_order.asc(), InstanceTypeCatalog.name.asc())
    return list(db.scalars(stmt).all())


def list_container_images(db: Session, active_only: bool = True) -> list[ContainerImage]:
    ensure_catalog_seeded(db)
    stmt = select(ContainerImage)
    if active_only:
        stmt = stmt.where(ContainerImage.is_active.is_(True))
    stmt = stmt.order_by(ContainerImage.is_default.desc(), ContainerImage.display_name.asc())
    return list(db.scalars(stmt).all())


def get_hourly_rates_map(db: Session) -> dict[str, float]:
    """Return all instance type hourly rates from DB catalog."""
    types = list_instance_types(db, active_only=False)
    return {item.name: float(item.hourly_rate_usd) for item in types}


def list_aws_services(db: Session, active_only: bool = True) -> list[AwsService]:
    """Return all cataloged AWS services ordered by category and sort order."""
    ensure_catalog_seeded(db)
    stmt = select(AwsService)
    if active_only:
        stmt = stmt.where(AwsService.is_active.is_(True))
    stmt = stmt.order_by(AwsService.sort_order.asc(), AwsService.name.asc())
    return list(db.scalars(stmt).all())
