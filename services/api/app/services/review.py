"""
The review of one analysis run: how far it is, and its outcome.

A reviewer decides on each finding of a run, then completes the review with an
outcome: the documentation is approved, or it needs changes. From then on the
decisions stand until the review is reopened. The outcome is kept with the run
(`config["review"]`), so a later run starts a review of its own.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models import AnalysisRun, Finding

OUTCOMES = ("approved", "changes_requested")


class ReviewError(ValueError):
    """Why a review cannot be completed, reopened or changed right now."""


def _value(thing: Any) -> Any:
    return getattr(thing, "value", thing)


def count(statuses: List[str]) -> Dict[str, int]:
    """How far a review is, from the statuses of the run's findings."""
    statuses = [_value(s) for s in statuses]
    waiting = statuses.count("pending")
    return {
        "total": len(statuses),
        "decided": len(statuses) - waiting - statuses.count("needs_info"),
        "pending": waiting,
        "needs_info": statuses.count("needs_info"),
        "accepted": statuses.count("accepted") + statuses.count("modified"),
        "rejected": statuses.count("rejected"),
    }


def progress(db: Session, run_id: Any) -> Dict[str, int]:
    return count([s for (s,) in db.query(Finding.status).filter(Finding.analysis_run_id == run_id).all()])


def outcome(run: AnalysisRun) -> Optional[Dict[str, Any]]:
    """{"outcome", "by", "by_id", "at", "note"} once the review is complete, else None."""
    review = (run.config or {}).get("review")
    return review if isinstance(review, dict) and review.get("outcome") in OUTCOMES else None


def why_not(outcome_wanted: str, counts: Dict[str, int], run_status: Any = "completed") -> Optional[str]:
    """Why a review with these counts cannot end with this outcome; None when it can."""
    if outcome_wanted not in OUTCOMES:
        return "The outcome is 'approved' or 'changes_requested'"
    if _value(run_status) != "completed":
        return "Only a completed analysis can be reviewed"
    if counts["pending"]:
        return f"{counts['pending']} finding(s) are still waiting for a decision"
    if outcome_wanted == "approved" and counts["needs_info"]:
        return f"{counts['needs_info']} finding(s) are waiting for information; they cannot be approved as they are"
    return None


def complete(db: Session, run: AnalysisRun, user: Any, outcome_wanted: str, note: Optional[str] = None) -> Dict[str, Any]:
    """Record the outcome on the run. The caller records the audit entry and commits."""
    if outcome(run):
        raise ReviewError("This review is already complete; reopen it to change the outcome")
    reason = why_not(outcome_wanted, progress(db, run.id), run.status)
    if reason:
        raise ReviewError(reason)
    review = {
        "outcome": outcome_wanted,
        "by": user.name or user.email,
        "by_id": str(user.id),
        "at": datetime.now(timezone.utc).isoformat(),
        "note": (note or "").strip() or None,
    }
    run.config = {**(run.config or {}), "review": review}
    flag_modified(run, "config")
    return review


def reopen(run: AnalysisRun) -> Dict[str, Any]:
    """Take the outcome off the run, so findings can be decided again. Returns what it was."""
    was = outcome(run)
    if not was:
        raise ReviewError("This review is not complete")
    run.config = {k: v for k, v in (run.config or {}).items() if k != "review"}
    flag_modified(run, "config")
    return was


def ensure_open(run: Optional[AnalysisRun]) -> None:
    """A decision on a finding of a completed review is refused."""
    if run is not None and outcome(run):
        raise ReviewError("The review of this analysis is complete. Reopen it to change a decision.")


def state(db: Session, run: AnalysisRun) -> Dict[str, Any]:
    """Progress and outcome together, as a run is shown."""
    counts = progress(db, run.id)
    done = outcome(run)
    return {**counts, **(done or {"outcome": None}), "complete": bool(done),
            "can_approve": why_not("approved", counts, run.status) is None,
            "can_request_changes": why_not("changes_requested", counts, run.status) is None}
