"""
Revised submissions: the review a new analysis is measured against, and the
decisions of that review that can stand.

See app.grounding.revision for how two runs are compared.
"""
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.i18n import tr
from app.grounding import revision as compare
from app.models import AnalysisRun, FeedbackAction, File, Finding, FindingFeedback, FindingStatus, User
from app.services import review

logger = logging.getLogger(__name__)


def baseline_for(db: Session, run: AnalysisRun) -> Optional[AnalysisRun]:
    """The latest earlier run of the same submission whose review was completed."""
    recorded = (run.config or {}).get("baseline_run_id")
    if recorded:
        kept = db.query(AnalysisRun).filter(AnalysisRun.id == recorded, AnalysisRun.submission_id == run.submission_id).first()
        if kept is not None:
            return kept
    earlier = db.query(AnalysisRun).filter(
        AnalysisRun.submission_id == run.submission_id, AnalysisRun.status == "completed",
        AnalysisRun.created_at < run.created_at, AnalysisRun.id != run.id,
    ).order_by(AnalysisRun.created_at.desc()).all()
    return next((r for r in earlier if review.outcome(r)), None)


def renamed(db: Session, earlier: AnalysisRun, later: AnalysisRun) -> Dict[str, str]:
    """Later file name -> the name of the earlier run's file it replaces, following each chain of revisions."""
    before = {str(f.get("id")): f.get("name") for f in ((earlier.config or {}).get("inputs") or {}).get("files", [])}
    out: Dict[str, str] = {}
    for entry in ((later.config or {}).get("inputs") or {}).get("files", []):
        if str(entry.get("id")) in before:
            continue
        file = db.query(File).filter(File.id == entry.get("id")).first() if entry.get("id") else None
        for _ in range(50):                              # a chain is a handful of revisions long
            if file is None or file.replaces_id is None:
                break
            if str(file.replaces_id) in before:
                out[entry["name"]] = before[str(file.replaces_id)]
                break
            file = db.query(File).filter(File.id == file.replaces_id).first()
    return {later_name: name for later_name, name in out.items() if later_name != name}


def _plain(db: Session, run: AnalysisRun, shown=None) -> List[Dict[str, Any]]:
    rows = db.query(Finding).filter(Finding.analysis_run_id == run.id).order_by(Finding.created_at, Finding.id).all()
    return [{"id": str(f.id), "severity": getattr(f.severity, "value", f.severity),
             "status": getattr(f.status, "value", f.status),
             "evidence": shown(f.evidence) if shown else (f.evidence or {}), "statement": f.statement, "row": f}
            for f in rows]


def classified(db: Session, run: AnalysisRun, baseline: AnalysisRun, shown=None) -> Dict[str, Any]:
    return compare.classify(
        _plain(db, baseline, shown), _plain(db, run, shown),
        (baseline.config or {}).get("inputs"), (run.config or {}).get("inputs"), renamed(db, baseline, run),
    )


def _decision(db: Session, finding_id) -> Optional[tuple]:
    """The decision a finding's status comes from: the last entry that is not a comment."""
    return db.query(FindingFeedback, User).outerjoin(User, User.id == FindingFeedback.reviewer_id).filter(
        FindingFeedback.finding_id == finding_id, FindingFeedback.action != FeedbackAction.COMMENT,
    ).order_by(FindingFeedback.created_at.desc()).first()


def carry_over(db: Session, run: AnalysisRun) -> Dict[str, int]:
    """
    Called when a run's findings are in. Each finding the last completed review
    also had is told so (evidence["earlier"]); where the drawing it rests on is
    the same file, the reviewer's decision is carried onto it, in their name.
    Nothing is committed here.
    """
    baseline = baseline_for(db, run)
    if baseline is None:
        return {}
    result = classified(db, run, baseline)
    done = review.outcome(baseline) or {}
    reviewed_at = datetime.fromisoformat(done["at"]) if done.get("at") else baseline.created_at
    carried = 0
    for pair in result["matched"]:
        was, now = pair["earlier"]["row"], pair["later"]["row"]
        found = _decision(db, was.id)
        entry, person = found if found else (None, None)
        status = pair["earlier"]["status"]
        carry = bool(pair["carry"] and entry is not None)
        now.evidence = {**(now.evidence or {}), "earlier": {
            "run_id": str(baseline.id), "finding_id": str(was.id), "status": status,
            "by": (person.name or person.email) if person else None,
            "note": entry.notes if entry else None,
            "at": entry.created_at.isoformat() if entry else None,
            "drawing_changed": pair["drawing_changed"], "carried": carry,
        }}
        flag_modified(now, "evidence")
        if not carry:
            continue
        now.status = FindingStatus.REJECTED if status == "rejected" else FindingStatus.ACCEPTED
        note = tr("Carried over from the review completed on {date}: the drawing has not changed.",
                  date=f"{reviewed_at:%Y-%m-%d}")
        db.add(FindingFeedback(
            finding_id=now.id, reviewer_id=entry.reviewer_id,
            action=FeedbackAction.REJECT if status == "rejected" else FeedbackAction.ACCEPT,
            notes=f"{note} {entry.notes}" if entry.notes else note, final_statement=entry.final_statement,
        ))
        carried += 1
    run.config = {**(run.config or {}), "baseline_run_id": str(baseline.id)}
    flag_modified(run, "config")
    numbers = compare.summary(result)
    logger.info("Run %s against the review of run %s: %s", run.id, baseline.id, numbers)
    return {**numbers, "carried": carried}


def _shown(finding: Dict[str, Any]) -> Dict[str, Any]:
    evidence = finding.get("evidence") or {}
    return {
        "id": finding["id"], "severity": finding["severity"], "status": finding["status"],
        "title": evidence.get("title") or (finding.get("statement") or "")[:120],
        "rule": (evidence.get("rule") or {}).get("id"),
        "drawing": compare.run_compare.drawing(finding) or None,
    }


def report(db: Session, run: AnalysisRun, shown=None) -> Optional[Dict[str, Any]]:
    """What the revision did to the findings of the review before it; None for a run with no such review."""
    baseline = baseline_for(db, run)
    if baseline is None or run.status != "completed":
        return None
    result = classified(db, run, baseline, shown)
    done = review.outcome(baseline) or {}
    again = [{**_shown(m["later"]), "earlier_status": m["earlier"]["status"], "drawing_changed": m["drawing_changed"],
              "carried": bool((m["later"]["row"].evidence or {}).get("earlier", {}).get("carried"))}
             for m in result["matched"]]
    return {
        "baseline": {"run_id": str(baseline.id), "outcome": done.get("outcome"), "by": done.get("by"),
                     "at": done.get("at"), "note": done.get("note")},
        "summary": compare.summary(result),
        "resolved": [_shown(f) for f in result["resolved"]],
        "still_open": [f for f in again if f["earlier_status"] in compare.CONFIRMED],
        "dismissed_again": [f for f in again if f["earlier_status"] == "rejected"],
        "new": [_shown(f) for f in result["new"]],
        "files": result["files"],
    }


def submission_state(db: Session, submission) -> Optional[Dict[str, Any]]:
    """
    Where a submission stands with its reviewer: the outcome of its latest
    completed review, and whether the drawings were revised or analysed again since.
    """
    runs = db.query(AnalysisRun).filter(
        AnalysisRun.submission_id == submission.id, AnalysisRun.status == "completed",
    ).order_by(AnalysisRun.created_at.desc()).all()
    reviewed = next((r for r in runs if review.outcome(r)), None)
    if reviewed is None:
        return None
    done = review.outcome(reviewed)
    analysed_since = runs[0].id != reviewed.id
    recorded = {f.get("sha256") for f in ((reviewed.config or {}).get("inputs") or {}).get("files", [])}
    live = {sha for sha, in db.query(File.sha256).filter(File.submission_id == submission.id,
                                                         File.is_deleted == False).all()}  # noqa: E712
    revised = bool(recorded) and live != recorded
    waiting = done["outcome"] == "changes_requested" and not analysed_since
    return {
        "run_id": str(reviewed.id), "outcome": done["outcome"], "by": done.get("by"), "at": done.get("at"),
        "note": done.get("note"),
        # the drawings on the submission are no longer the ones that were reviewed
        "files_revised": revised, "analysed_since": analysed_since,
        # what the submitter has to do next, if anything: revise, then analyse
        "next": ("revise" if not revised else "analyse") if waiting else None,
    }
