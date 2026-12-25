"""
The life of an account and of an organization's data: sessions, leaving,
deleting an organization (with a waiting period in which it can be restored),
handing ownership over, and exporting everything as one archive.

See docs/account-lifecycle.md.
"""
import csv
import io
import json
import logging
import re
import secrets
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from app.core import audit, security
from app.core.config import settings
from app.models import (
    AnalysisRun, AuditLog, File, Finding, FindingFeedback, KnowledgeSource, Organization, OrgMember,
    OrgMemberStatus, Project, Ruleset, Submission, Subscription, User, UserRole, UserSession,
)

logger = logging.getLogger(__name__)

# The notification emails a person can turn off. Emails about the account itself
# (password, sign-in, deletion) and about payments are always sent.
NOTIFICATION_KINDS = ("reviewer_assigned", "analysis_finished", "finding_discussed", "review_completed")

RETENTION_DAYS_MIN, RETENTION_DAYS_MAX = 7, 365


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------- #
# Sessions
# ---------------------------------------------------------------------- #

def start_session(db: Session, user: User) -> str:
    """A new sign-in. Returns the id that goes into its tokens."""
    info = audit.request_info.get() or {}
    session = UserSession(user_id=user.id, ip_address=info.get("ip"),
                          user_agent=(info.get("user_agent") or "")[:500] or None)
    db.add(session)
    db.flush()
    return str(session.id)


def live_sessions(db: Session, user_id) -> List[UserSession]:
    """Sessions that can still be used: not ended, and seen within a refresh token's lifetime."""
    since = _now() - timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    return db.query(UserSession).filter(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None), UserSession.last_seen_at >= since,
    ).order_by(UserSession.last_seen_at.desc()).all()


def end_session(db: Session, session: UserSession) -> None:
    session.revoked_at = _now()
    security.end_session(str(session.id))


def end_sessions(db: Session, user_id, keep: Optional[str] = None) -> int:
    """End every live session of a person except `keep`. Returns how many were ended."""
    ended = 0
    for session in live_sessions(db, user_id):
        if keep and str(session.id) == str(keep):
            continue
        end_session(db, session)
        ended += 1
    return ended


# ---------------------------------------------------------------------- #
# Notification choices
# ---------------------------------------------------------------------- #

def notification_choices(user: User) -> Dict[str, bool]:
    chosen = user.notifications or {}
    return {kind: bool(chosen.get(kind, True)) for kind in NOTIFICATION_KINDS}


def wants(user: User, kind: str) -> bool:
    """Whether a person wants this kind of notification email. Unknown kinds are always wanted."""
    return bool((user.notifications or {}).get(kind, True))


# ---------------------------------------------------------------------- #
# Organizations: owners, deletion, restoring
# ---------------------------------------------------------------------- #

def other_owners(db: Session, membership: OrgMember) -> int:
    return db.query(OrgMember).filter(
        OrgMember.org_id == membership.org_id, OrgMember.role == UserRole.OWNER,
        OrgMember.status == OrgMemberStatus.ACTIVE, OrgMember.id != membership.id,
    ).count()


def other_members(db: Session, membership: OrgMember) -> int:
    """People in the organization besides this one (invitations not yet accepted do not count)."""
    return db.query(OrgMember).filter(
        OrgMember.org_id == membership.org_id, OrgMember.user_id.isnot(None), OrgMember.id != membership.id,
    ).count()


def schedule_deletion(db: Session, organization: Organization, by: Optional[User]) -> datetime:
    """
    Hide the organization now and remove it for good after the waiting period.
    Until then an owner can restore it. Returns the moment it will be removed.
    """
    now = _now()
    organization.is_deleted = True
    organization.deleted_at = now
    organization.purge_after = now + timedelta(days=settings.ORG_DELETION_GRACE_DAYS)
    audit.record(db, "org.deletion_scheduled", org_id=organization.id, user=by,
                 resource=("organization", organization.id),
                 details={"organization": organization.name, "removed_after": organization.purge_after.isoformat()})
    return organization.purge_after


def restorable(db: Session, user: User) -> List[Organization]:
    """Deleted organizations this person owns that can still be restored."""
    return db.query(Organization).join(OrgMember, OrgMember.org_id == Organization.id).filter(
        OrgMember.user_id == user.id, OrgMember.role == UserRole.OWNER, OrgMember.status == OrgMemberStatus.ACTIVE,
        Organization.is_deleted == True,  # noqa: E712
        Organization.purge_after.isnot(None), Organization.purge_after > _now(),
    ).order_by(Organization.created_at).all()


def pending_deletion(db: Session, user: User) -> Optional[Organization]:
    """A deleted organization this person belongs to that has not been removed yet, if any."""
    return db.query(Organization).join(OrgMember, OrgMember.org_id == Organization.id).filter(
        OrgMember.user_id == user.id, OrgMember.status == OrgMemberStatus.ACTIVE,
        Organization.is_deleted == True,  # noqa: E712
    ).order_by(Organization.created_at).first()


def restore(db: Session, organization: Organization, by: User) -> None:
    organization.is_deleted = False
    organization.deleted_at = None
    organization.purge_after = None
    audit.record(db, "org.restored", org_id=organization.id, user=by, resource=("organization", organization.id),
                 details={"organization": organization.name})


def transfer_ownership(db: Session, actor: OrgMember, target: OrgMember, by: User) -> None:
    """The target becomes an owner and the actor steps down to admin, in one go."""
    person = db.query(User).filter(User.id == target.user_id).first()
    audit.record(db, "org.ownership_transferred", org_id=actor.org_id, user=by, resource=("member", target.id),
                 details={"member": person.email if person else None, "previous_role": target.role.value})
    target.role = UserRole.OWNER
    actor.role = UserRole.ADMIN


# ---------------------------------------------------------------------- #
# Deleting a person's account
# ---------------------------------------------------------------------- #

class OnlyOwner(Exception):
    """The person is the only owner of organizations that have other members."""

    def __init__(self, organizations: List[str]):
        self.organizations = organizations
        super().__init__(", ".join(organizations))


def delete_account(db: Session, user: User) -> Dict[str, Any]:
    """
    Remove a person: their memberships and sessions go, and the row is kept
    without their name, address or password so records of what they did still
    point at something. An organization they alone belong to is scheduled for
    deletion. Raises OnlyOwner when they are the last owner of an organization
    that has other people in it: that one must be handed over or deleted first.

    Returns {"email": the address they had, "organizations_deleted": [names]}.
    """
    memberships = db.query(OrgMember).join(Organization, Organization.id == OrgMember.org_id).filter(
        OrgMember.user_id == user.id, Organization.is_deleted == False,  # noqa: E712
    ).all()
    blocking, alone = [], []
    for membership in memberships:
        if membership.role != UserRole.OWNER or membership.status != OrgMemberStatus.ACTIVE:
            continue
        if other_owners(db, membership):
            continue
        (blocking if other_members(db, membership) else alone).append(membership.organization)
    if blocking:
        raise OnlyOwner([organization.name for organization in blocking])

    email = user.email
    for organization in alone:
        schedule_deletion(db, organization, user)
    for membership in db.query(OrgMember).filter(OrgMember.user_id == user.id).all():
        audit.record(db, "account.deleted", org_id=membership.org_id, user=user, actor_email=email,
                     details={"role": membership.role.value})
        db.delete(membership)
    end_sessions(db, user.id)

    user.email = f"deleted-{user.id}@deleted.invalid"
    user.name = "Deleted user"
    user.password_hash = security.get_password_hash(secrets.token_urlsafe(32))
    user.is_active = False
    user.email_verified = False
    user.email_verify_token = None
    user.email_verify_token_expires_at = None
    user.password_reset_token = None
    user.password_reset_token_expires_at = None
    user.notifications = None
    user.language = None
    user.deleted_at = _now()
    return {"email": email, "organizations_deleted": [organization.name for organization in alone]}


# ---------------------------------------------------------------------- #
# Export
# ---------------------------------------------------------------------- #

def _plain(value: Any) -> Any:
    if isinstance(value, (datetime, UUID)):
        return value.isoformat() if isinstance(value, datetime) else str(value)
    return getattr(value, "value", str(value))


# Where a file sits in storage is of no use outside this installation
_NEVER_EXPORTED = ("storage_key",)


def _row(obj: Any, drop=()) -> Dict[str, Any]:
    return {attr.key: getattr(obj, attr.key) for attr in sa_inspect(obj).mapper.column_attrs
            if attr.key not in drop and attr.key not in _NEVER_EXPORTED}


def _safe(name: Optional[str], fallback: str = "untitled") -> str:
    """A name usable as one path segment inside an archive."""
    cleaned = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "_", (name or "").strip()).strip(". ")
    return cleaned[:120] or fallback


README = """CADVisor export of the organization "{name}", made on {date} by {by}.

organization.json    the organization, its plan and its members
projects.json        projects
submissions.json     submissions
files.json           every file's record (name, size, SHA-256, who uploaded it)
analysis_runs.json   analysis runs, with what each one was given and what it cost
findings.json        findings, with their evidence
findings.csv         the same findings as a table
decisions.json       review decisions and comments on findings
regulations.json     the organization's own regulations
rulesets.json        the organization's own rule sets
audit_log.json       the audit trail
files/               the drawings and documents, by project and submission
regulations/         the organization's own regulation files

{count} files are included ({skipped} could not be read from storage and are listed below).
Deleted submissions and files are not included. Rendered PDF reports are not
included: they can be produced again from the findings at any time.
{missing}"""


def write_export(db: Session, org_id, target, storage, by: Optional[User] = None) -> Dict[str, Any]:
    """
    Write everything an organization holds into a zip archive at `target` (a
    path or a file object). Returns {"files": n, "skipped": n, "bytes": n}.
    """
    organization = db.query(Organization).filter(Organization.id == org_id).first()
    members = db.query(OrgMember, User).outerjoin(User, User.id == OrgMember.user_id).filter(
        OrgMember.org_id == org_id).order_by(OrgMember.created_at).all()
    people = {user.id: user for _, user in members if user}
    subscription = db.query(Subscription).filter(Subscription.org_id == org_id).first()
    projects = db.query(Project).filter(Project.org_id == org_id, Project.is_deleted == False).all()  # noqa: E712
    project_of = {project.id: project for project in projects}
    submissions = db.query(Submission).filter(
        Submission.project_id.in_(project_of.keys() or [None]), Submission.is_deleted == False).all()  # noqa: E712
    submission_of = {submission.id: submission for submission in submissions}
    files = db.query(File).filter(File.org_id == org_id, File.is_deleted == False).all()  # noqa: E712
    runs = db.query(AnalysisRun).filter(AnalysisRun.submission_id.in_(submission_of.keys() or [None])).all()
    run_of = {run.id: run for run in runs}
    findings = db.query(Finding).filter(Finding.analysis_run_id.in_(run_of.keys() or [None])).all()
    decisions = db.query(FindingFeedback).filter(
        FindingFeedback.finding_id.in_([finding.id for finding in findings] or [None])).all()
    regulations = db.query(KnowledgeSource).filter(
        KnowledgeSource.org_id == org_id, KnowledgeSource.is_deleted == False).all()  # noqa: E712
    rulesets = db.query(Ruleset).filter(Ruleset.org_id == org_id).all()
    trail = db.query(AuditLog).filter(AuditLog.org_id == org_id).order_by(AuditLog.created_at).all()

    def who(user_id) -> Optional[str]:
        person = people.get(user_id) or (db.query(User).filter(User.id == user_id).first() if user_id else None)
        return person.email if person else None

    def dump(rows: List[Dict[str, Any]]) -> str:
        return json.dumps(rows, default=_plain, ensure_ascii=False, indent=1)

    regulation_files = {source.file_id for source in regulations if source.file_id}
    included, skipped, missing, used = 0, 0, [], set()

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
        archive.writestr("organization.json", dump([{
            **_row(organization),
            "plan": subscription.plan if subscription else None,
            "plan_status": getattr(subscription.status, "value", None) if subscription else None,
            "members": [{"email": user.email if user else member.invited_email, "name": user.name if user else None,
                         "role": member.role.value, "status": member.status.value, "since": member.created_at}
                        for member, user in members],
        }]))
        archive.writestr("projects.json", dump([_row(p) for p in projects]))
        archive.writestr("submissions.json", dump([_row(s) for s in submissions]))
        archive.writestr("files.json", dump([{**_row(f), "uploaded_by_email": who(f.uploaded_by)}
                                             for f in files]))
        archive.writestr("analysis_runs.json", dump([_row(r) for r in runs]))
        archive.writestr("findings.json", dump([_row(f) for f in findings]))
        archive.writestr("decisions.json", dump([{**_row(d), "by": who(d.reviewer_id)} for d in decisions]))
        archive.writestr("regulations.json", dump([_row(s) for s in regulations]))
        archive.writestr("rulesets.json", dump([_row(r) for r in rulesets]))
        archive.writestr("audit_log.json", dump([_row(entry) for entry in trail]))

        table = io.StringIO()
        writer = csv.writer(table)
        writer.writerow(["project", "submission", "analysis_run", "run_date", "category", "severity", "status",
                         "confidence", "statement"])
        for finding in findings:
            run = run_of.get(finding.analysis_run_id)
            submission = submission_of.get(run.submission_id) if run else None
            project = project_of.get(submission.project_id) if submission else None
            writer.writerow([project.name if project else "", submission.name if submission else "",
                             str(finding.analysis_run_id), run.created_at.isoformat() if run else "",
                             finding.category, _plain(finding.severity), _plain(finding.status),
                             finding.confidence, finding.statement])
        archive.writestr("findings.csv", "\ufeff" + table.getvalue())

        for file in files:
            if file.purged_at is not None:
                continue
            if file.id in regulation_files and not file.submission_id:
                folder = "regulations"
            else:
                submission = submission_of.get(file.submission_id)
                if file.submission_id and not submission:
                    continue                      # of a deleted submission
                project = project_of.get(submission.project_id) if submission else None
                folder = "/".join(["files", _safe(project.name if project else None, "no project"),
                                   _safe(submission.name if submission else None, "no submission")])
            name = f"{folder}/{_safe(file.filename, 'file')}"
            if name.lower() in used:              # two files of one name: tell them apart by id
                name = f"{folder}/{str(file.id)[:8]}-{_safe(file.filename, 'file')}"
            used.add(name.lower())
            try:
                stream = storage.get_object_stream(file.storage_key)
            except Exception:                     # noqa: BLE001  one unreadable file must not lose the rest
                skipped += 1
                missing.append(name)
                continue
            try:
                with archive.open(name, "w", force_zip64=True) as out:
                    for chunk in stream.stream(1024 * 1024):
                        out.write(chunk)
                included += 1
            finally:
                stream.close()
                stream.release_conn()

        archive.writestr("README.txt", README.format(
            name=organization.name, date=_now().strftime("%Y-%m-%d %H:%M UTC"),
            by=by.email if by else "the system", count=included, skipped=skipped,
            missing="".join(f"\nnot included: {name}" for name in missing)))

    return {"files": included, "skipped": skipped}
