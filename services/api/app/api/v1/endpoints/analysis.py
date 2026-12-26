"""
Analysis API Endpoints
Handles compliance analysis and findings
"""

from fastapi import APIRouter, Depends, Header, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field
from datetime import datetime

from app.core import audit
from app.grounding import run_compare, run_record
from app.core.database import get_db
from app.core.security import get_current_user
from app.core.rbac import require
from app.core.org import get_current_org_id, get_submission_for_org, get_finding_for_org, get_run_for_org
from app.models import User, Submission, AnalysisRun, Finding, FindingStatus
from app.services.analysis import AnalysisEngine
from app.tasks.analysis import run_compliance_analysis, reanalyze_submission

from app.core import i18n
from app.rules.library import reword

from app.services import review as review_state
from app.core.hardening import throttle

router = APIRouter()


def _shown_to_reader(accept_language: Optional[str] = Header(None)):
    """
    How a stored finding is shown to whoever asked. A reader who states a
    language (the web app always does) gets a rule's finding worded in it; what
    the model wrote, and anything asked for without a language, stays as stored.
    """
    if not accept_language:
        return lambda evidence: evidence or {}
    language = i18n.normalise(accept_language)
    return lambda evidence: reword(evidence, language)


def _coverage_for_reader(accept_language: Optional[str] = Header(None)):
    """
    A run's coverage with the reasons this server wrote (why a check was not
    assessed, why a model finding was dropped) in the reader's language. What
    the model wrote about the requirements it could not assess stays as written.
    """
    def plain(config):
        return (config or {}).get("coverage") or {}
    if not accept_language:
        return plain
    language = i18n.normalise(accept_language)

    def reworded(config):
        out = {}
        for check, entry in plain(config).items():
            if isinstance(entry, dict):
                entry = dict(entry)
                if entry.get("reason"):
                    entry["reason"] = i18n.said_in(language, entry["reason"])
                if isinstance(entry.get("discarded"), list):
                    entry["discarded"] = [
                        {**d, "reason": i18n.said_in(language, d.get("reason"))} if isinstance(d, dict) else d
                        for d in entry["discarded"]]
            out[check] = entry
        return out
    return reworded



# Request/Response Models
class StartAnalysisRequest(BaseModel):
    """Request to start analysis"""
    submission_id: UUID
    check_types: Optional[List[str]] = None
    ruleset_ids: Optional[List[UUID]] = None


class StartAnalysisResponse(BaseModel):
    """Response with task info"""
    message: str
    submission_id: UUID
    task_id: str


class AnalysisRunResponse(BaseModel):
    """Analysis run response"""
    id: UUID
    submission_id: UUID
    status: str
    findings_count: Optional[int] = None
    checks_completed: List[str] = []
    # Per check: whether it was assessed, how, against what, and what was left out
    coverage: Dict[str, Any] = {}
    # What the run was given (files by hash, details, rule books, regulations) and who started it
    inputs: Optional[Dict[str, Any]] = None
    started_by: Optional[str] = None
    # Why the run no longer describes the submission as it stands; empty when it still does
    outdated: List[str] = []
    error_message: Optional[str] = None
    # How far the review of this run is, and its outcome once complete
    review: Optional[Dict[str, Any]] = None
    created_at: str
    
    class Config:
        from_attributes = True


class FindingResponse(BaseModel):
    """Finding response"""
    id: UUID
    severity: str
    category: str
    title: str
    description: str
    location: Optional[str]
    recommendation: Optional[str]
    status: str
    metadata: Optional[Dict[str, Any]] = {}
    reviews: List[Dict[str, Any]] = []     # what reviewers decided and said, oldest first
    created_at: str
    
    class Config:
        from_attributes = True


def _reviews(db: Session, finding_ids) -> Dict[Any, List[Dict[str, Any]]]:
    """The review history of each finding: who did what, when, and what they wrote."""
    from app.models import FindingFeedback, User as Person
    out: Dict[Any, List[Dict[str, Any]]] = {}
    ids = list(finding_ids)
    if not ids:
        return out
    rows = db.query(FindingFeedback, Person).outerjoin(Person, Person.id == FindingFeedback.reviewer_id).filter(
        FindingFeedback.finding_id.in_(ids)).order_by(FindingFeedback.created_at).all()
    for entry, person in rows:
        out.setdefault(entry.finding_id, []).append({
            "id": str(entry.id), "action": entry.action.value,
            "by": (person.name or person.email) if person else None,
            "by_id": str(entry.reviewer_id), "notes": entry.notes,
            "final_statement": entry.final_statement, "at": entry.created_at.isoformat(),
        })
    return out


class FindingSummaryResponse(BaseModel):
    """Summary of findings"""
    total: int
    by_severity: Dict[str, int]
    by_category: Dict[str, int]
    by_status: Dict[str, int]


class UpdateFindingRequest(BaseModel):
    """Request to update finding"""
    status: Optional[FindingStatus] = None
    recommendation: Optional[str] = None


# Endpoints
@router.post("/start", dependencies=[Depends(throttle("analysis", 10)), Depends(require("submission:analyze", limit="analysis_per_day"))], response_model=StartAnalysisResponse)
def start_analysis(
    request: StartAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Start compliance analysis on submission
    
    - Triggers background analysis task
    - Returns task ID for tracking
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # Verify submission access through project
    from app.models import Project
    submission = db.query(Submission).join(Project).filter(
        Submission.id == request.submission_id,
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).first()
    
    if not submission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found"
        )
    
    # Queue analysis task
    try:
        task = run_compliance_analysis.delay(
            str(request.submission_id),
            ruleset_ids=[str(r) for r in request.ruleset_ids] if request.ruleset_ids else None,
            check_types=request.check_types,
            started_by=current_user.email,
        )
        audit.record(db, "analysis.started", org_id=org_id, user=current_user,
                     resource=("submission", submission.id),
                     details={"name": submission.name, "checks": request.check_types or "chosen from the drawings"})
        db.commit()

        return StartAnalysisResponse(
            message="Analysis started successfully",
            submission_id=request.submission_id,
            task_id=task.id
        )
    
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start analysis: {str(e)}"
        )


@router.get("/submissions/{submission_id}/runs", response_model=List[AnalysisRunResponse])
def get_analysis_runs(
    submission_id: UUID,
    limit: int = 10,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    coverage=Depends(_coverage_for_reader),
):
    """
    Get analysis runs for a submission
    
    - Returns list of analysis runs with status
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # Verify submission access through project
    from app.models import Project
    submission = db.query(Submission).join(Project).filter(
        Submission.id == submission_id,
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).first()
    
    if not submission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found"
        )
    
    # Get analysis runs
    engine = AnalysisEngine(db)
    runs = engine.get_analysis_runs(submission_id, limit)
    now = engine.current_inputs(submission, org_id)
    
    return [
        AnalysisRunResponse(
            id=run.id,
            submission_id=run.submission_id,
            status=run.status,
            findings_count=run.total_findings,
            checks_completed=(
                run.config.get("checks_completed", [])
                if run.config and isinstance(run.config.get("checks_completed"), list)
                else []
            ),
            coverage=coverage(run.config),
            inputs=(run.config or {}).get("inputs"),
            started_by=(run.config or {}).get("started_by"),
            outdated=run_record.outdated((run.config or {}).get("inputs"), now) if run.status == "completed" else [],
            error_message=run.error_message,
            review=review_state.state(db, run) if run.status == "completed" else None,
            created_at=run.created_at.isoformat()
        )
        for run in runs
    ]


@router.get("/runs/{run_id}", response_model=AnalysisRunResponse)
def get_analysis_run_detail(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    coverage=Depends(_coverage_for_reader),
):
    """
    Get detailed information about a specific analysis run
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # Verify access through submission -> project
    from app.models import Project
    analysis_run = db.query(AnalysisRun).join(
        Submission,
        AnalysisRun.submission_id == Submission.id
    ).join(
        Project,
        Submission.project_id == Project.id
    ).filter(
        AnalysisRun.id == run_id,
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).first()
    
    if not analysis_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis run not found"
        )
    
    return AnalysisRunResponse(
        id=analysis_run.id,
        submission_id=analysis_run.submission_id,
        status=analysis_run.status,
        findings_count=analysis_run.total_findings,
        checks_completed=analysis_run.config.get("checks_completed", []) if analysis_run.config else [],
        coverage=coverage(analysis_run.config),
        inputs=(analysis_run.config or {}).get("inputs"),
        started_by=(analysis_run.config or {}).get("started_by"),
        outdated=(
            run_record.outdated(
                (analysis_run.config or {}).get("inputs"),
                AnalysisEngine(db).current_inputs(analysis_run.submission, org_id),
            ) if analysis_run.status == "completed" else []
        ),
        error_message=analysis_run.error_message,
        review=review_state.state(db, analysis_run) if analysis_run.status == "completed" else None,
        created_at=analysis_run.created_at.isoformat()
    )


class ProgressResponse(BaseModel):
    """Progress response for running analysis"""
    status: str
    progress: int  # 0-100
    current_step: Optional[str] = None
    checks_completed: int = 0
    total_checks: int = 0


@router.get("/runs/{run_id}/progress", response_model=ProgressResponse)
def get_analysis_progress(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get real-time progress of a running analysis
    
    - Returns progress percentage and current step
    - Poll this endpoint while status is 'running'
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # Verify access through submission -> project
    from app.models import Project
    analysis_run = db.query(AnalysisRun).join(
        Submission,
        AnalysisRun.submission_id == Submission.id
    ).join(
        Project,
        Submission.project_id == Project.id
    ).filter(
        AnalysisRun.id == run_id,
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).first()
    
    if not analysis_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis run not found"
        )
    
    config = analysis_run.config or {}
    
    # Get checks_completed as a count (for progress tracking)
    checks_completed = config.get("checks_completed", 0)
    if isinstance(checks_completed, list):
        checks_completed = len(checks_completed)
    
    return ProgressResponse(
        status=analysis_run.status,
        progress=config.get("progress", 0),
        current_step=config.get("current_step"),
        checks_completed=checks_completed,
        total_checks=config.get("total_checks", 0)
    )


@router.get("/runs/{run_id}/changes")
def get_run_changes(
    run_id: UUID,
    against: Optional[UUID] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    shown=Depends(_shown_to_reader),
):
    """
    What this run found differently from an earlier run of the same submission, and why.

    Compares with the completed run before it unless `against` names another one.
    `against` is null in the answer when there is no earlier run to compare with.
    """
    from app.services import revision
    org_id = get_current_org_id(current_user, db)
    run = get_run_for_org(db, run_id, org_id)
    completed = db.query(AnalysisRun).filter(
        AnalysisRun.submission_id == run.submission_id, AnalysisRun.status == "completed",
    ).order_by(AnalysisRun.created_at).all()
    numbers = {r.id: n for n, r in enumerate(completed, start=1)}

    if against:
        earlier = get_run_for_org(db, against, org_id)
        if earlier.submission_id != run.submission_id or earlier.id == run.id:
            raise HTTPException(status_code=400, detail="Compare with another run of the same submission")
    else:
        before = [r for r in completed if r.created_at < run.created_at]
        earlier = before[-1] if before else None
    if run.status != "completed" or earlier is None or earlier.status != "completed":
        return {"run_id": run.id, "against": None}

    def findings(of: AnalysisRun):
        rows = db.query(Finding).filter(Finding.analysis_run_id == of.id).order_by(Finding.created_at).all()
        return [{"id": str(f.id), "severity": f.severity.value, "evidence": shown(f.evidence), "statement": f.statement}
                for f in rows]

    result = run_compare.compare(
        findings(earlier), findings(run),
        (earlier.config or {}).get("inputs"), (run.config or {}).get("inputs"),
        revision.renamed(db, earlier, run),
    )
    return {
        "run_id": run.id,
        "number": numbers.get(run.id),
        "against": {"id": earlier.id, "number": numbers.get(earlier.id), "created_at": earlier.created_at.isoformat()},
        **result,
    }


@router.get("/runs/{run_id}/revision")
def get_run_revision(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    shown=Depends(_shown_to_reader),
):
    """
    What this run's drawings did to the findings of the last completed review
    before it: resolved, still open, dismissed again, new, and which drawings
    were revised. `baseline` is null when no earlier review was completed.
    """
    from app.services import revision
    org_id = get_current_org_id(current_user, db)
    run = get_run_for_org(db, run_id, org_id)
    return revision.report(db, run, shown) or {"baseline": None}


@router.get("/submissions/{submission_id}/findings", response_model=List[FindingResponse])
def get_findings(
    submission_id: UUID,
    analysis_run_id: Optional[UUID] = None,
    severity: Optional[str] = None,
    # Named status_filter so it does not shadow fastapi.status used below
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    shown=Depends(_shown_to_reader),
):
    """
    Get findings for a submission
    
    - Filter by analysis run, severity, or status
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # Verify submission access through project
    from app.models import Project
    submission = db.query(Submission).join(Project).filter(
        Submission.id == submission_id,
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).first()
    
    if not submission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found"
        )
    
    # Get findings
    engine = AnalysisEngine(db)
    findings = engine.get_findings(
        submission_id=submission_id,
        analysis_run_id=analysis_run_id,
        severity=severity,
        status=status_filter
    )
    
    history = _reviews(db, [f.id for f in findings])
    # A rule's finding is shown in the reader's language; what the model wrote stays as written
    return [
        FindingResponse(
            id=f.id,
            severity=f.severity,
            category=f.category,
            title=evidence.get('title', ''),
            description=evidence.get('description', f.statement),
            location=evidence.get('location'),
            recommendation=evidence.get('recommendation'),
            status=f.status,
            metadata=evidence,
            reviews=history.get(f.id, []),
            created_at=f.created_at.isoformat()
        )
        for f, evidence in ((f, shown(f.evidence)) for f in findings)
    ]


@router.get("/submissions/{submission_id}/findings/summary", response_model=FindingSummaryResponse)
def get_findings_summary(
    submission_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get summary statistics of findings
    
    - Total count and breakdown by severity/category/status
    """
    org_id = get_current_org_id(current_user, db)
    # 404 unless the submission belongs to the caller's organization
    submission = get_submission_for_org(db, submission_id, org_id)
    
    # Get all findings
    engine = AnalysisEngine(db)
    findings = engine.get_findings(submission_id)
    
    # Calculate stats
    by_severity = {}
    by_category = {}
    by_status = {}
    
    for f in findings:
        severity, finding_status = f.severity.value, f.status.value
        by_severity[severity] = by_severity.get(severity, 0) + 1
        by_category[f.category] = by_category.get(f.category, 0) + 1
        by_status[finding_status] = by_status.get(finding_status, 0) + 1
    
    return FindingSummaryResponse(
        total=len(findings),
        by_severity=by_severity,
        by_category=by_category,
        by_status=by_status
    )


@router.patch("/findings/{finding_id}", dependencies=[Depends(require("finding:review"))], response_model=FindingResponse)
def update_finding(
    finding_id: UUID,
    request: UpdateFindingRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    shown=Depends(_shown_to_reader),
):
    """
    Update a finding

    - Change its status and/or the recommendation text.
      (Reviewer decisions with an audit trail go through the /feedback endpoints.)
    """
    org_id = get_current_org_id(current_user, db)
    finding = get_finding_for_org(db, finding_id, org_id)

    before = {"status": finding.status.value, "recommendation": (finding.evidence or {}).get("recommendation")}
    if request.status is not None and request.status != finding.status:
        try:
            review_state.ensure_open(finding.analysis_run)
        except review_state.ReviewError as error:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if request.status is not None:
        finding.status = request.status

    if request.recommendation is not None:
        # Title, description, location and recommendation live in the evidence JSON.
        # Assign a new dict so SQLAlchemy sees the JSONB column as changed.
        finding.evidence = {**(finding.evidence or {}), "recommendation": request.recommendation}

    after = {"status": getattr(finding.status, "value", finding.status),
             "recommendation": (finding.evidence or {}).get("recommendation")}
    changed = audit.changes(before, after)
    if changed:
        audit.record(db, "finding.reviewed", org_id=org_id, user=current_user, resource=("finding", finding.id),
                     details={**audit.finding_details(finding), "changes": changed})
    db.commit()
    db.refresh(finding)

    evidence = shown(finding.evidence)
    return FindingResponse(
        id=finding.id,
        severity=finding.severity,
        category=finding.category,
        title=evidence.get('title', ''),
        description=evidence.get('description', finding.statement),
        location=evidence.get('location'),
        recommendation=evidence.get('recommendation'),
        status=finding.status,
        metadata=evidence,
        reviews=_reviews(db, [finding.id]).get(finding.id, []),
        created_at=finding.created_at.isoformat()
    )


@router.post("/submissions/{submission_id}/reanalyze", dependencies=[Depends(throttle("analysis", 10)), Depends(require("submission:analyze", limit="analysis_per_day"))])
def trigger_reanalysis(
    submission_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Trigger reanalysis of submission
    
    - Useful after updating knowledge base or fixing issues
    """
    org_id = get_current_org_id(current_user, db)
    # 404 unless the submission belongs to the caller's organization
    submission = get_submission_for_org(db, submission_id, org_id)
    
    # Queue reanalysis
    try:
        result = reanalyze_submission(str(submission_id), started_by=current_user.email)
        audit.record(db, "analysis.started", org_id=org_id, user=current_user,
                     resource=("submission", submission.id),
                     details={"name": submission.name, "checks": "same as the last run", "again": True})
        db.commit()

        return {
            "message": "Reanalysis queued successfully",
            "submission_id": str(submission_id),
            "task_id": result.get("task_id")
        }
    
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to queue reanalysis: {str(e)}"
        )


@router.delete("/runs/{run_id}", dependencies=[Depends(require("submission:delete"))])
def delete_analysis_run(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete an analysis run and its findings
    
    - Only accessible by org members
    - Deletes all associated findings
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # Verify access through submission -> project
    from app.models import Project
    analysis_run = db.query(AnalysisRun).join(
        Submission,
        AnalysisRun.submission_id == Submission.id
    ).join(
        Project,
        Submission.project_id == Project.id
    ).filter(
        AnalysisRun.id == run_id,
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).first()
    
    if not analysis_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis run not found"
        )
    
    # The run and its findings go for good, so the trail keeps what they were
    findings = db.query(Finding).filter(Finding.analysis_run_id == run_id).all()
    audit.record(db, "analysis.run_deleted", org_id=org_id, user=current_user,
                 resource=("analysis_run", analysis_run.id),
                 details={
                     "submission_id": analysis_run.submission_id,
                     "submission": analysis_run.submission.name,
                     "run_started": analysis_run.created_at.isoformat() if analysis_run.created_at else None,
                     "findings": len(findings),
                     "reviewed": sum(1 for f in findings if f.status != FindingStatus.PENDING),
                     "by_severity": {s: sum(1 for f in findings if f.severity.value == s)
                                     for s in sorted({f.severity.value for f in findings})},
                 })

    # Delete findings first (cascade should handle this, but being explicit)
    db.query(Finding).filter(Finding.analysis_run_id == run_id).delete()
    
    # Delete the analysis run
    db.delete(analysis_run)
    db.commit()
    
    return {"message": "Analysis run deleted successfully", "id": str(run_id)}
