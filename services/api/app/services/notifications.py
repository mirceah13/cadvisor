"""
Emails about work on a submission: a review was asked for, an analysis finished.

Each is written in the recipient's language (their own choice, else their
organization's). A failure to send never fails the work it reports.
"""
import asyncio
import logging
from typing import List, Optional
from uuid import UUID

from app.core import email, i18n
from app.core.config import settings
from app.core.database import SessionLocal
from app.models import AnalysisRun, Finding, Organization, Project, Submission, User

logger = logging.getLogger(__name__)


def _language(person: User, organization: Organization) -> str:
    return i18n.normalise(person.language or organization.language)


def _send(coroutine) -> None:
    try:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(coroutine)                 # a worker: no loop of its own
        else:
            asyncio.ensure_future(coroutine)       # inside a request
    except Exception:                              # noqa: BLE001  an email must not break the work
        logger.exception("Could not send a notification email")


def _place(db, submission_id) -> Optional[tuple]:
    submission = db.query(Submission).filter(Submission.id == submission_id).first()
    if not submission:
        return None
    project = db.query(Project).filter(Project.id == submission.project_id).first()
    organization = db.query(Organization).filter(Organization.id == project.org_id).first()
    return submission, project, organization


def reviewer_assigned(submission_id: str, by: str) -> None:
    """Tell the person now asked to review a submission."""
    db = SessionLocal()
    try:
        place = _place(db, UUID(str(submission_id)))
        if not place or not place[0].reviewer_id:
            return
        submission, project, organization = place
        person = db.query(User).filter(User.id == submission.reviewer_id).first()
        if not person:
            return
        _send(email.send_reviewer_assigned_email(
            person.email, f"{settings.FRONTEND_URL}/submissions/{submission.id}", submission.name, project.name,
            by, organization.name, _language(person, organization)))
    finally:
        db.close()


def analysis_finished(db, run: AnalysisRun) -> List[str]:
    """
    Tell whoever started the run, and the submission's reviewer, that it is done.
    Returns the addresses written to.
    """
    place = _place(db, run.submission_id)
    if not place:
        return []
    submission, project, organization = place
    people = {}
    started_by = (run.config or {}).get("started_by")
    if started_by:
        starter = db.query(User).filter(User.email == started_by).first()
        if starter:
            people[starter.id] = starter
    if submission.reviewer_id:
        reviewer = db.query(User).filter(User.id == submission.reviewer_id).first()
        if reviewer:
            people[reviewer.id] = reviewer
    if not people:
        return []

    status = getattr(run.status, "value", run.status)
    counts = None
    if status == "completed":
        severities = [getattr(s, "value", s) for (s,) in
                      db.query(Finding.severity).filter(Finding.analysis_run_id == run.id).all()]
        counts = {"total": len(severities), "critical": severities.count("critical"),
                  "warning": severities.count("warning"), "info": severities.count("info")}
    coverage = (run.config or {}).get("coverage") or {}
    not_assessed = sum(1 for c in coverage.values() if isinstance(c, dict) and c.get("status") == "not_assessed")
    link = f"{settings.FRONTEND_URL}/submissions/{submission.id}/analysis/{run.id}"
    for person in people.values():
        _send(email.send_analysis_finished_email(
            person.email, link, submission.name, project.name, counts, not_assessed, _language(person, organization)))
    return [p.email for p in people.values()]
