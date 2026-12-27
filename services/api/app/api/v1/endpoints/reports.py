"""
Compliance report endpoints.

A "report" is the PDF rendering of one completed analysis run, so reports are
addressed by analysis run id. All access is scoped to the caller's organization.
"""
import hashlib
import io
import logging
import re
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import audit
from app.core.database import get_db
from app.core.org import get_current_org_id, get_run_for_org
from app.core.security import get_current_user
from app.models import (
    AnalysisRun, AnalysisRunStatus, FindingSeverity, FindingStatus,
    Project, Submission, User,
)
from app.services import review
from app.services.report import ReportService
from app.tasks.report import generate_batch_reports, generate_compliance_report

logger = logging.getLogger(__name__)

from app.core.hardening import throttle

router = APIRouter(redirect_slashes=False)


# Request/Response Models
class ReportOptions(BaseModel):
    include_summary: bool = Field(default=True, description="Include executive summary")
    include_findings: bool = Field(default=True, description="Include detailed findings")
    include_recommendations: bool = Field(default=True, description="Include recommendations")
    include_metadata: bool = Field(default=True, description="Include submission metadata")
    include_statistics: bool = Field(default=True, description="Include statistics")
    finding_statuses: Optional[List[FindingStatus]] = Field(default=None, description="Filter by finding statuses")
    severity_levels: Optional[List[FindingSeverity]] = Field(default=None, description="Filter by severity levels")
    page_size: str = Field(default="a4", pattern="^(letter|a4)$", description="Page size: 'letter' or 'a4'")

    def as_task_dict(self) -> dict:
        """JSON-safe dict (enums as plain values) for the service and for Celery."""
        return self.model_dump(mode="json")


class ReportGenerateRequest(BaseModel):
    analysis_run_id: UUID
    options: Optional[ReportOptions] = None
    async_generation: bool = Field(default=True, description="Generate asynchronously")


class ReportGenerateResponse(BaseModel):
    task_id: Optional[str] = None
    status: str
    message: str
    download_url: Optional[str] = None


class BatchReportRequest(BaseModel):
    analysis_run_ids: List[UUID] = Field(..., min_length=1, max_length=50)
    options: Optional[ReportOptions] = None


def _completed_run(db: Session, analysis_run_id: UUID, org_id: UUID) -> AnalysisRun:
    run = get_run_for_org(db, analysis_run_id, org_id)
    if run.status != AnalysisRunStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail=f"Analysis run is not completed (status: {run.status.value})"
        )
    return run


def _pdf_response(db: Session, run: AnalysisRun, org_id: UUID, options: dict, user: User,
                  inline: bool = False) -> StreamingResponse:
    try:
        pdf_bytes = ReportService(db).generate_compliance_report(
            analysis_run_id=run.id, org_id=org_id, options=options
        )
    except Exception:
        logger.exception(f"Report generation failed for analysis run {run.id}")
        raise HTTPException(status_code=500, detail="Report generation failed")

    # A report is what leaves the product: who took it, of which run, and exactly which document
    audit.record(db, "report.generated", org_id=org_id, user=user, resource=("analysis_run", run.id),
                 details={"submission": run.submission.name, "submission_id": run.submission_id,
                          "how": "viewed" if inline else "downloaded",
                          "size_bytes": len(pdf_bytes), "sha256": hashlib.sha256(pdf_bytes).hexdigest()})
    db.commit()

    name = re.sub(r"[^A-Za-z0-9_-]+", "_", run.submission.name or "submission").strip("_") or "submission"
    filename = f"compliance_report_{name}_{run.created_at:%Y%m%d}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )


def _list_reports(db: Session, org_id: UUID, project_id: Optional[UUID], limit: int) -> List[dict]:
    query = db.query(AnalysisRun, Submission, Project).join(
        Submission, AnalysisRun.submission_id == Submission.id
    ).join(
        Project, Submission.project_id == Project.id
    ).filter(
        Project.org_id == org_id,
        Project.is_deleted == False,  # noqa: E712
        Submission.is_deleted == False,  # noqa: E712
        AnalysisRun.status == AnalysisRunStatus.COMPLETED,
    )
    if project_id:
        query = query.filter(Project.id == project_id)

    rows = query.order_by(AnalysisRun.created_at.desc()).limit(limit).all()
    outcomes = {run.id: review.outcome(run) for run, _, _ in rows}
    return [
        {
            "id": run.id,
            "analysis_run_id": run.id,
            "title": f"Compliance report: {submission.name}",
            "type": "compliance",
            "status": "completed",
            "created_at": (run.finished_at or run.created_at).isoformat(),
            "total_findings": run.total_findings or 0,
            "critical_findings": run.critical_findings or 0,
            # how the review of this run ended, if it has: approved, changes_requested or None
            "review_outcome": (outcomes[run.id] or {}).get("outcome"),
            "project": {"id": project.id, "name": project.name},
            "submission": {"id": submission.id, "name": submission.name},
            "download_url": f"/api/v1/reports/{run.id}/download",
        }
        for run, submission, project in rows
    ]


@router.get("")
def list_reports_root(
    project_id: Optional[UUID] = Query(None),
    limit: int = Query(default=20, ge=1, le=100),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """Reports available to the organization: one per completed analysis run, newest first."""
    return _list_reports(db, org_id, project_id, limit)


@router.get("/list")
def list_reports(
    project_id: Optional[UUID] = Query(None),
    limit: int = Query(default=20, ge=1, le=100),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """Same as GET /reports, wrapped with a count."""
    reports = _list_reports(db, org_id, project_id, limit)
    return {"reports": reports, "count": len(reports)}


@router.post("/generate", dependencies=[Depends(throttle("report", 20))])
def generate_report(
    request: ReportGenerateRequest,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Generate the compliance report for a completed analysis run.

    async_generation=true queues a background task (poll /reports/task/{task_id});
    false returns the PDF directly.
    """
    run = _completed_run(db, request.analysis_run_id, org_id)
    options = request.options.as_task_dict() if request.options else {}

    if not request.async_generation:
        return _pdf_response(db, run, org_id, options, current_user)

    task = generate_compliance_report.delay(
        analysis_run_id=str(run.id),
        org_id=str(org_id),
        report_options=options
    )
    return ReportGenerateResponse(
        task_id=task.id,
        status="queued",
        message="Report generation started. Check task status for completion.",
    )


@router.get("/task/{task_id}")
def get_report_task_status(
    task_id: str,
    org_id: UUID = Depends(get_current_org_id),
):
    """Status of a report generation task started by this organization."""
    from celery.result import AsyncResult
    from app.core.celery_app import celery_app

    task = AsyncResult(task_id, app=celery_app)

    if task.state == 'SUCCESS':
        result = task.result if isinstance(task.result, dict) else {}
        # Only report tasks carry org_id; anything else (or another org's) is not ours to show
        if result.get("org_id") != str(org_id):
            raise HTTPException(status_code=404, detail="Task not found")
        return {
            "task_id": task_id,
            "status": "completed",
            "analysis_run_id": result.get("analysis_run_id"),
            "download_url": result.get("download_url"),
            "size": result.get("size"),
            "message": "Report generated successfully",
        }
    if task.state == 'FAILURE':
        return {"task_id": task_id, "status": "failed", "message": "Report generation failed"}
    if task.state == 'STARTED':
        return {"task_id": task_id, "status": "processing", "message": "Report generation in progress"}
    if task.state == 'PENDING':
        return {"task_id": task_id, "status": "pending", "message": "Task is queued or not found"}
    return {"task_id": task_id, "status": task.state.lower(), "message": f"Task state: {task.state}"}


@router.post("/batch-generate", dependencies=[Depends(throttle("report", 20))])
def batch_generate_reports(
    request: BatchReportRequest,
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """Queue report generation for several completed analysis runs (max 50)."""
    for analysis_run_id in request.analysis_run_ids:
        _completed_run(db, analysis_run_id, org_id)

    options = request.options.as_task_dict() if request.options else {}
    result = generate_batch_reports.delay(
        analysis_run_ids=[str(i) for i in request.analysis_run_ids],
        org_id=str(org_id),
        report_options=options
    )
    return {
        "batch_task_id": result.id,
        "report_count": len(request.analysis_run_ids),
        "status": "queued",
        "message": f"Queued {len(request.analysis_run_ids)} reports for generation",
    }


@router.get("/download/{analysis_run_id}")
@router.get("/{analysis_run_id}/download")
def download_report(
    analysis_run_id: UUID,
    page_size: str = Query(default="a4", pattern="^(letter|a4)$"),
    inline: bool = Query(default=False, description="Serve the PDF to be shown on screen instead of saved"),
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """The compliance report PDF of a completed analysis run, made on request: to save, or to show on screen."""
    run = _completed_run(db, analysis_run_id, org_id)
    return _pdf_response(db, run, org_id, {"page_size": page_size}, current_user, inline=inline)
