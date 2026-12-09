"""Metering and monthly cost report endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_read_db
from app.models import User
from app.schemas import BillingReportResponse
from app.security import get_current_user
from app.services.billing import compute_monthly_billing, render_billing_csv

router = APIRouter(prefix="/billing", tags=["billing"])


@router.get("/usage", response_model=BillingReportResponse)
def get_usage(
    month: str | None = Query(default=None, description="Billing month in YYYY-MM (UTC)"),
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> BillingReportResponse:
    """Return compute usage duration and cost breakdown for the authenticated user."""
    try:
        return compute_monthly_billing(read_db, current_user.id, month=month)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("/report")
def get_monthly_report(
    month: str | None = Query(default=None, description="Billing month in YYYY-MM (UTC)"),
    export: str = Query(default="json", pattern="^(json|csv)$"),
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
):
    """Return a monthly cost report in JSON or downloadable CSV format."""
    try:
        report = compute_monthly_billing(read_db, current_user.id, month=month)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    if export == "csv":
        filename = f"minicloud-billing-{report.month}.csv"
        return Response(
            content=render_billing_csv(report),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    return report
