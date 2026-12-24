"""
The audit trail, for the people who answer for the organization.

Read only: there is no endpoint that changes or removes a record.
"""
import csv
import io
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core import audit
from app.core.database import get_db
from app.core.org import get_submission_for_org
from app.core.rbac import require
from app.models import AuditLog, User

router = APIRouter()


class AuditEntry(BaseModel):
    id: UUID
    at: str
    action: str
    label: str
    actor: Optional[str]            # email as it was then; None for the system
    actor_name: Optional[str]
    resource_type: Optional[str]
    resource_id: Optional[UUID]
    ip_address: Optional[str]
    details: Dict[str, Any]


class AuditPage(BaseModel):
    entries: List[AuditEntry]
    total: int
    actions: Dict[str, str]         # every action the trail can hold, with its label, for the filter


def _query(db: Session, org_id: UUID, *, action: Optional[str], actor: Optional[str],
           resource_type: Optional[str], resource_id: Optional[UUID], submission_id: Optional[UUID],
           since: Optional[datetime], until: Optional[datetime]):
    query = db.query(AuditLog, User.name).outerjoin(User, AuditLog.user_id == User.id).filter(
        AuditLog.org_id == org_id)
    if action:
        # "finding" matches every finding.* action; a full name matches itself
        query = query.filter(or_(AuditLog.action == action, AuditLog.action.like(f"{action}.%")))
    if actor:
        query = query.filter(AuditLog.actor_email.ilike(f"%{actor.strip()}%"))
    if resource_type:
        query = query.filter(AuditLog.resource_type == resource_type)
    if resource_id:
        query = query.filter(AuditLog.resource_id == resource_id)
    if submission_id:
        # Everything about one submission: the submission itself, its files, runs, findings and reports
        query = query.filter(or_(
            AuditLog.resource_id == submission_id,
            AuditLog.details["submission_id"].astext == str(submission_id),
        ))
    if since:
        query = query.filter(AuditLog.created_at >= since)
    if until:
        query = query.filter(AuditLog.created_at <= until)
    return query


def _entry(row: AuditLog, name: Optional[str]) -> AuditEntry:
    return AuditEntry(
        id=row.id, at=row.created_at.isoformat(), action=row.action,
        label=audit.ACTIONS.get(row.action, row.action),
        actor=row.actor_email, actor_name=name,
        resource_type=row.resource_type, resource_id=row.resource_id,
        ip_address=row.ip_address, details=row.details or {},
    )


@router.get("", response_model=AuditPage)
def list_audit(
    action: Optional[str] = Query(None, max_length=100),
    actor: Optional[str] = Query(None, max_length=320),
    resource_type: Optional[str] = Query(None, max_length=100),
    resource_id: Optional[UUID] = None,
    submission_id: Optional[UUID] = None,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    org_id: UUID = Depends(require("org:audit")),
    db: Session = Depends(get_db),
):
    """Who did what in the organization, newest first."""
    query = _query(db, org_id, action=action, actor=actor, resource_type=resource_type,
                   resource_id=resource_id, submission_id=submission_id, since=since, until=until)
    rows = query.order_by(AuditLog.created_at.desc(), AuditLog.id).limit(limit).offset(offset).all()
    return AuditPage(entries=[_entry(row, name) for row, name in rows], total=query.count(), actions=audit.ACTIONS)


@router.get("/export")
def export_audit(
    action: Optional[str] = Query(None, max_length=100),
    actor: Optional[str] = Query(None, max_length=320),
    submission_id: Optional[UUID] = None,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
    org_id: UUID = Depends(require("org:audit")),
    db: Session = Depends(get_db),
):
    """The same records as a CSV file, oldest first, for an auditor or an archive."""
    import json

    query = _query(db, org_id, action=action, actor=actor, resource_type=None, resource_id=None,
                   submission_id=submission_id, since=since, until=until)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["when", "who", "name", "action", "what happened", "resource", "resource id", "ip address", "details"])
    for row, name in query.order_by(AuditLog.created_at.asc(), AuditLog.id).limit(50000).all():
        writer.writerow([
            row.created_at.isoformat(), _safe(row.actor_email or "system"), _safe(name or ""), row.action,
            audit.ACTIONS.get(row.action, row.action), row.resource_type or "", row.resource_id or "",
            row.ip_address or "", _safe(json.dumps(row.details or {}, ensure_ascii=False, sort_keys=True)),
        ])
    return StreamingResponse(
        iter([out.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="audit_trail_{datetime.utcnow():%Y%m%d}.csv"'},
    )


def _safe(text: str) -> str:
    """A cell a spreadsheet will not run as a formula."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/submissions/{submission_id}", response_model=AuditPage)
def submission_history(
    submission_id: UUID,
    limit: int = Query(100, ge=1, le=200),
    org_id: UUID = Depends(require()),
    db: Session = Depends(get_db),
):
    """
    The history of one submission, for everyone who can open it: uploads,
    changed details, analyses, reviews and reports. Sign-in addresses are left out.
    """
    get_submission_for_org(db, submission_id, org_id)
    query = _query(db, org_id, action=None, actor=None, resource_type=None, resource_id=None,
                   submission_id=submission_id, since=None, until=None)
    rows = query.order_by(AuditLog.created_at.desc(), AuditLog.id).limit(limit).all()
    entries = [_entry(row, name).model_copy(update={"ip_address": None}) for row, name in rows]
    return AuditPage(entries=entries, total=query.count(), actions={})
