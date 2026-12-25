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
from app.models import (
    AnalysisRun, Finding, FindingFeedback, Organization, OrgMember, OrgMemberStatus, Project, Submission, User,
)

logger = logging.getLogger(__name__)


def _language(person: User, organization: Organization) -> str:
    return i18n.normalise(person.language or organization.language)


def _wants(person: User, kind: str) -> bool:
    """A person can turn each kind of notification off on their profile (app.services.account)."""
    return bool((person.notifications or {}).get(kind, True))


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
        if not person or not _wants(person, "reviewer_assigned"):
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
    people = {id_: person for id_, person in people.items() if _wants(person, "analysis_finished")}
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


def _involved(db, run: AnalysisRun, submission: Submission, organization: Organization, also=(), but=None) -> List[User]:
    """
    Who has a stake in a run's review: whoever started it, whoever prepared the
    submission, its reviewer, and `also`. Only active members, never `but`.
    """
    ids = {submission.created_by, submission.reviewer_id, *also}
    started_by = (run.config or {}).get("started_by")
    if started_by:
        starter = db.query(User).filter(User.email == started_by).first()
        if starter:
            ids.add(starter.id)
    ids.discard(None)
    ids.discard(but)
    if not ids:
        return []
    return db.query(User).join(OrgMember, OrgMember.user_id == User.id).filter(
        User.id.in_(ids), OrgMember.org_id == organization.id, OrgMember.status == OrgMemberStatus.ACTIVE).all()


def finding_discussed(feedback_id: str) -> List[str]:
    """
    Tell the people involved that someone commented on a finding, or that a
    reviewer needs information on it. Returns the addresses written to.
    """
    from app.rules.library import reword

    db = SessionLocal()
    try:
        written = db.query(FindingFeedback).filter(FindingFeedback.id == UUID(str(feedback_id))).first()
        action = getattr(written.action, "value", written.action) if written else None
        if action not in ("comment", "needs_info"):
            return []
        finding = db.query(Finding).filter(Finding.id == written.finding_id).first()
        run = finding.analysis_run if finding else None
        place = _place(db, run.submission_id) if run else None
        if not place:
            return []
        submission, project, organization = place
        author = db.query(User).filter(User.id == written.reviewer_id).first()
        earlier = [who for who, in db.query(FindingFeedback.reviewer_id).filter(FindingFeedback.finding_id == finding.id).all()]
        people = _involved(db, run, submission, organization, also=earlier, but=written.reviewer_id)
        people = [person for person in people if _wants(person, "finding_discussed")]
        link = f"{settings.FRONTEND_URL}/submissions/{submission.id}/analysis/{run.id}?finding={finding.id}"
        for person in people:
            language = _language(person, organization)
            evidence = reword(finding.evidence, language) or {}
            _send(email.send_finding_discussion_email(
                person.email, link, submission.name, project.name,
                (author.name or author.email) if author else "?",
                evidence.get("title") or (finding.statement or "")[:120], written.notes or "",
                question=action == "needs_info", language=language))
        return [p.email for p in people]
    finally:
        db.close()


def review_completed(run_id: str) -> List[str]:
    """Tell the people who prepared the submission how its review ended. Returns the addresses written to."""
    from app.services import review

    db = SessionLocal()
    try:
        run = db.query(AnalysisRun).filter(AnalysisRun.id == UUID(str(run_id))).first()
        done = review.outcome(run) if run else None
        place = _place(db, run.submission_id) if done else None
        if not place:
            return []
        submission, project, organization = place
        people = _involved(db, run, submission, organization, but=UUID(done["by_id"]))
        people = [person for person in people if _wants(person, "review_completed")]
        counts = review.progress(db, run.id)
        link = f"{settings.FRONTEND_URL}/submissions/{submission.id}/analysis/{run.id}"
        for person in people:
            _send(email.send_review_completed_email(
                person.email, link, submission.name, project.name, done["by"], done["outcome"], counts,
                done.get("note"), _language(person, organization)))
        return [p.email for p in people]
    finally:
        db.close()


def payment_failed(org_id: str) -> List[str]:
    """Tell the people who manage an organization's billing that a payment failed. Returns the addresses written to."""
    from app.core.rbac import has_permission
    from app.models import OrgMember, OrgMemberStatus, Subscription
    from app.services import stripe_billing

    db = SessionLocal()
    try:
        organization = db.query(Organization).filter(Organization.id == UUID(str(org_id))).first()
        subscription = db.query(Subscription).filter(Subscription.org_id == UUID(str(org_id))).first()
        until = stripe_billing.grace_ends_at(subscription) if subscription else None
        if not organization or not until:
            return []
        members = db.query(OrgMember, User).join(User, User.id == OrgMember.user_id).filter(
            OrgMember.org_id == organization.id, OrgMember.status == OrgMemberStatus.ACTIVE).all()
        people = [person for member, person in members if has_permission(member.role, "org:manage_billing")]
        for person in people:
            language = _language(person, organization)
            date = f"{until:%d.%m.%Y}" if language == "ro" else f"{until:%d %B %Y}".lstrip("0")
            _send(email.send_payment_failed_email(
                person.email, f"{settings.FRONTEND_URL}/billing", organization.name,
                subscription.plan.capitalize(), date, language))
        return [p.email for p in people]
    finally:
        db.close()
