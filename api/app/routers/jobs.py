"""Async provisioning job status endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db, get_read_db
from app.models import Job, User
from app.schemas import JobResponse
from app.security import get_current_user

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=list[JobResponse])
def list_jobs(
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
) -> list[Job]:
    """List the authenticated user's most recent provisioning jobs."""
    stmt = (
        select(Job)
        .where(Job.user_id == current_user.id)
        .order_by(Job.created_at.desc())
        .limit(50)
    )
    return list(read_db.scalars(stmt).all())


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    read_db: Session = Depends(get_read_db),
    primary_db: Session = Depends(get_db),
) -> Job:
    """Fetch a job's status from the read replica, falling back to primary on replication lag."""
    job = read_db.get(Job, job_id)
    if job is None:
        # Read-your-writes safety: if the client polls milliseconds after 202
        # before WAL streaming reaches the replica, check the primary DB.
        job = primary_db.get(Job, job_id)
    if job is None or (current_user.role != "admin" and job.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job
