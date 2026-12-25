"""
Rule library endpoints: the built-in rules, their versions and what they rest on.
"""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.org import get_current_membership
from app.core.security import get_current_user
from app.models import User
from app.rules.citations import lookup
from app.rules.library import load_rulebooks

router = APIRouter()


@router.get("")
def list_rulebooks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """
    Every rulebook with its rules. For a rule that cites a clause, `citation.verified`
    says whether the quote was found in the caller's knowledge base.
    """
    membership = get_current_membership(current_user, db)
    if not membership:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="User is not a member of any organization")

    books = list(load_rulebooks().values())
    found = lookup(db, membership.org_id, [
        rule.citation["quote"] for book in books for rule in book.rules.values() if rule.citation
    ])

    out = []
    for book in books:
        rules = []
        for rule in book.rules.values():
            citation = {**rule.citation, **found[rule.citation["quote"]]} if rule.citation else None
            rules.append({
                "id": rule.id, "version": rule.version, "check": rule.check, "title": rule.text("title"),
                "severity": rule.severity, "basis": rule.basis, "status": rule.status,
                "description": rule.text("description"), "recommendation": rule.text("recommendation"),
                "params": rule.params, "citation": citation,
            })
        out.append({
            "id": book.id, "title": book.name(), "jurisdiction": book.jurisdiction,
            "regulation": book.regulation, "version": book.version, "released": book.released,
            "changelog": book.history(), "topics": book.sections(), "rules": rules,
        })
    return out
