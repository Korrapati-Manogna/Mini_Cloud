"""Metering and billing computation service.

Why separate usage_records intervals instead of computing from Instance.created_at:
- Instances can be stopped and started multiple times; billing only accrues
  while an instance is actually running.
- Storing [started_at, ended_at] intervals supports accurate monthly cost
  reports and pro-rated slicing across month boundaries.
"""

import csv
import io
import uuid
from calendar import monthrange
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import UsageRecord
from app.schemas import BillingReportResponse, InstanceUsageSummary
from app.services.catalog import get_hourly_rates_map

# Fallback rate table if a historical usage record references a removed type.
HOURLY_RATES_USD: dict[str, float] = {
    "small": 0.02,
    "medium": 0.05,
    "large": 0.10,
}


def parse_billing_month(
    month: str | None, now: datetime | None = None
) -> tuple[str, datetime, datetime]:
    """Return (YYYY-MM, period_start_utc, period_end_utc) for a billing month."""
    ref = now or datetime.now(UTC)
    if month is None:
        year, mon = ref.year, ref.month
    else:
        parts = month.strip().split("-")
        if len(parts) != 2:
            raise ValueError("Month must be formatted as YYYY-MM")
        year, mon = int(parts[0]), int(parts[1])
        if mon < 1 or mon > 12:
            raise ValueError("Month must be between 01 and 12")

    days_in_month = monthrange(year, mon)[1]
    start = datetime(year, mon, 1, 0, 0, 0, tzinfo=UTC)
    if mon == 12:
        end = datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=UTC)
    else:
        end = datetime(year, mon + 1, 1, 0, 0, 0, tzinfo=UTC)
    _ = days_in_month
    return f"{year:04d}-{mon:02d}", start, end


def _as_utc(dt: datetime) -> datetime:
    """Normalize naive SQLite datetimes to UTC so interval math is consistent."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def compute_monthly_billing(
    db: Session,
    user_id: uuid.UUID,
    month: str | None = None,
    now: datetime | None = None,
) -> BillingReportResponse:
    """Compute runtime and cost summary for a user's instances in a given month."""
    current_time = _as_utc(now or datetime.now(UTC))
    month_label, period_start, period_end = parse_billing_month(month, now=current_time)
    effective_end_cap = min(period_end, current_time)

    # Resolve hourly rates dynamically from DB catalog (merged over legacy fallback).
    hourly_rates = {**HOURLY_RATES_USD, **get_hourly_rates_map(db)}
    settings = get_settings()

    stmt = (
        select(UsageRecord)
        .where(
            UsageRecord.user_id == user_id,
            UsageRecord.started_at < period_end,
        )
        .order_by(UsageRecord.started_at.asc())
    )
    records = list(db.scalars(stmt).all())

    by_instance_acc: dict[uuid.UUID, dict] = {}
    by_type: dict[str, float] = {}

    for rec in records:
        rec_start = _as_utc(rec.started_at)
        rec_end = _as_utc(rec.ended_at) if rec.ended_at is not None else current_time
        overlap_start = max(rec_start, period_start)
        overlap_end = min(rec_end, effective_end_cap)
        if overlap_end <= overlap_start:
            continue

        seconds = (overlap_end - overlap_start).total_seconds()
        rate = hourly_rates.get(rec.instance_type, 0.0)
        entry = by_instance_acc.setdefault(
            rec.instance_id,
            {
                "instance_id": rec.instance_id,
                "instance_name": rec.instance_name,
                "instance_type": rec.instance_type,
                "hourly_rate_usd": rate,
                "duration_seconds": 0.0,
                "still_running": False,
            },
        )
        entry["duration_seconds"] += seconds
        if rec.ended_at is None:
            entry["still_running"] = True

    summaries: list[InstanceUsageSummary] = []
    total_seconds = 0.0
    total_cost = 0.0

    for entry in by_instance_acc.values():
        sec = round(entry["duration_seconds"], 3)
        cost = round((entry["duration_seconds"] / 3600.0) * entry["hourly_rate_usd"], 6)
        total_seconds += sec
        total_cost += cost
        by_type[entry["instance_type"]] = round(by_type.get(entry["instance_type"], 0.0) + cost, 6)
        summaries.append(
            InstanceUsageSummary(
                instance_id=entry["instance_id"],
                instance_name=entry["instance_name"],
                instance_type=entry["instance_type"],
                hourly_rate_usd=entry["hourly_rate_usd"],
                duration_seconds=sec,
                cost_usd=cost,
                still_running=entry["still_running"],
            )
        )

    return BillingReportResponse(
        month=month_label,
        currency=settings.currency,
        hourly_rates=hourly_rates,
        total_seconds=round(total_seconds, 3),
        total_cost_usd=round(total_cost, 6),
        by_type=by_type,
        by_instance=summaries,
    )


def render_billing_csv(report: BillingReportResponse) -> str:
    """Format a BillingReportResponse as a downloadable CSV monthly cost report."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "month",
            "instance_id",
            "instance_name",
            "instance_type",
            "hourly_rate_usd",
            "duration_seconds",
            "cost_usd",
            "still_running",
        ]
    )
    for item in report.by_instance:
        writer.writerow(
            [
                report.month,
                str(item.instance_id),
                item.instance_name,
                item.instance_type,
                item.hourly_rate_usd,
                item.duration_seconds,
                item.cost_usd,
                item.still_running,
            ]
        )
    writer.writerow(["TOTAL", "", "", "", "", report.total_seconds, report.total_cost_usd, ""])
    return buf.getvalue()
