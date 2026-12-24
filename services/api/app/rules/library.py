"""
The rule library.

A built-in check used to be a block of Python with its threshold, its wording
and a regulation reference typed into it. Nobody could say which version of a
rule produced a finding, and some references named clauses that do not exist.

Here a rule is data in a rulebook (`books/*.json`):

- an id that never changes and a version that goes up whenever the rule does;
- its basis: `regulation`, with the clause and a quote from it that can be
  looked up in the knowledge base, or `practice`, a house rule that says so;
- its severity, wording and thresholds.

The code that reads a drawing stays in Python (an "evaluator"); what it
reports, how severely and on what authority comes from the book. Every finding
carries the rule's id and version and the rulebook's version, so a report can
be explained after the rules have moved on.

`rules.lock.json` holds a fingerprint of every released rule. A rule whose
content changed without a version bump fails `check_lock`, and so the tests.
"""
import hashlib
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BOOKS_DIR = Path(__file__).parent / "books"
LOCK_FILE = BOOKS_DIR / "rules.lock.json"

SEVERITIES = ("critical", "warning", "info")
BASES = ("regulation", "practice")
STATUSES = ("active", "retired")
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_RULE_ID = re.compile(r"^[A-Z]{2}-[A-Z]+-\d{3}$")


class _Blank(dict):
    def __missing__(self, key):  # a template may name a value the evaluator did not give
        return "?"


@dataclass(frozen=True)
class Rule:
    id: str
    version: int
    check: str
    evaluator: str
    title: str
    severity: str
    confidence: float
    basis: str
    description: str
    recommendation: str
    book_id: str
    book_version: str
    regulation: str
    citation: Optional[Dict[str, str]] = None
    params: Dict[str, Any] = field(default_factory=dict)
    status: str = "active"

    @property
    def active(self) -> bool:
        return self.status == "active"

    def reference(self) -> Dict[str, Any]:
        """What a finding stores about the rule that produced it."""
        return {
            "id": self.id, "version": self.version, "title": self.title,
            "rulebook": self.book_id, "rulebook_version": self.book_version,
            "basis": self.basis, "citation": dict(self.citation) if self.citation else None,
        }

    def finding(self, location: Optional[str] = None, **values: Any) -> Dict[str, Any]:
        """A finding in the shape the analysis engine stores, worded by the book."""
        values = _Blank(values)
        references = []
        if self.citation:
            references.append(f"{self.regulation}, {self.citation['clause']}")
        return {
            "severity": self.severity,
            "title": self.title.format_map(values),
            "description": self.description.format_map(values),
            "recommendation": self.recommendation.format_map(values),
            "location": location,
            "references": references,
            "confidence": self.confidence,
            "rule": self.reference(),
        }


@dataclass(frozen=True)
class Rulebook:
    id: str
    title: str
    jurisdiction: str
    regulation: str
    version: str
    released: str
    changelog: List[Dict[str, Any]]
    rules: Dict[str, Rule]

    def summary(self) -> Dict[str, str]:
        return {"id": self.id, "version": self.version, "regulation": self.regulation}


def fingerprint(rule: Dict[str, Any]) -> str:
    """Changes whenever anything about the rule changes, except whether it is retired."""
    content = {k: v for k, v in rule.items() if k != "status"}
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def validate(book: Dict[str, Any]) -> List[str]:
    """Everything wrong with a rulebook, in words; empty when it can be used."""
    errors: List[str] = []
    name = book.get("id") or "?"
    for key in ("id", "title", "jurisdiction", "regulation", "version", "released", "changelog", "rules"):
        if not book.get(key):
            errors.append(f"{name}: '{key}' is missing")
    if errors:
        return errors
    if not _SEMVER.match(str(book["version"])):
        errors.append(f"{name}: version '{book['version']}' is not of the form 1.2.3")
    if book["changelog"][0].get("version") != book["version"]:
        errors.append(f"{name}: the first changelog entry must describe version {book['version']}")
    seen = set()
    for rule in book["rules"]:
        rid = rule.get("id") or "?"
        where = f"{name}/{rid}"
        if not _RULE_ID.match(str(rid)):
            errors.append(f"{where}: an id looks like RO-FIRE-001")
        if rid in seen:
            errors.append(f"{where}: the id is used twice")
        seen.add(rid)
        for key in ("check", "evaluator", "title", "description", "recommendation"):
            if not rule.get(key):
                errors.append(f"{where}: '{key}' is missing")
        if not isinstance(rule.get("version"), int) or rule.get("version", 0) < 1:
            errors.append(f"{where}: version must be a whole number from 1")
        if rule.get("severity") not in SEVERITIES:
            errors.append(f"{where}: severity must be one of {', '.join(SEVERITIES)}")
        if rule.get("basis") not in BASES:
            errors.append(f"{where}: basis must be one of {', '.join(BASES)}")
        if rule.get("status", "active") not in STATUSES:
            errors.append(f"{where}: status must be one of {', '.join(STATUSES)}")
        if not 0 < float(rule.get("confidence") or 0) <= 1:
            errors.append(f"{where}: confidence must be above 0 and at most 1")
        citation = rule.get("citation")
        if rule.get("basis") == "regulation":
            if not citation or not citation.get("clause") or len(citation.get("quote") or "") < 20:
                errors.append(f"{where}: a rule based on the regulation names its clause and quotes it")
        elif citation:
            errors.append(f"{where}: a house rule must not cite a clause")
        if rule.get("severity") == "critical" and rule.get("basis") != "regulation":
            errors.append(f"{where}: only a rule based on the regulation may be critical")
    return errors


def _build(book: Dict[str, Any]) -> Rulebook:
    rules = {}
    for raw in book["rules"]:
        rules[raw["id"]] = Rule(
            id=raw["id"], version=raw["version"], check=raw["check"], evaluator=raw["evaluator"],
            title=raw["title"], severity=raw["severity"], confidence=float(raw["confidence"]),
            basis=raw["basis"], description=raw["description"], recommendation=raw["recommendation"],
            book_id=book["id"], book_version=book["version"], regulation=book["regulation"],
            citation=raw.get("citation"), params=raw.get("params") or {}, status=raw.get("status", "active"),
        )
    return Rulebook(
        id=book["id"], title=book["title"], jurisdiction=book["jurisdiction"], regulation=book["regulation"],
        version=book["version"], released=book["released"], changelog=book["changelog"], rules=rules,
    )


def read_books(directory: Path = BOOKS_DIR) -> List[Dict[str, Any]]:
    """The rulebook files as written, in a stable order."""
    return [json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(directory.glob("*.json")) if path.name != LOCK_FILE.name]


@lru_cache(maxsize=1)
def load_rulebooks() -> Dict[str, Rulebook]:
    """Every rulebook shipped with the application. A broken book stops the load."""
    books = {}
    for raw in read_books():
        errors = validate(raw)
        if errors:
            raise ValueError("Rulebook cannot be used: " + "; ".join(errors))
        books[raw["id"]] = _build(raw)
    return books


def rule_index(check: Optional[str] = None) -> Dict[str, Rule]:
    """Active rules by id, optionally only those of one check."""
    return {
        rule.id: rule
        for book in load_rulebooks().values() for rule in book.rules.values()
        if rule.active and (check is None or rule.check == check)
    }


def lock_state(books: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        book["id"]: {
            "version": book["version"],
            "rules": {r["id"]: {"version": r["version"], "fingerprint": fingerprint(r)} for r in book["rules"]},
        }
        for book in books
    }


def check_lock(books: List[Dict[str, Any]], lock: Dict[str, Any]) -> List[str]:
    """
    What was changed without being versioned, compared with the released state
    in the lock: a rule edited under the same version, a rule removed (retire
    it instead), or a book whose rules changed under the same book version.
    """
    errors: List[str] = []
    for book in books:
        released = lock.get(book["id"])
        if released is None:
            errors.append(f"{book['id']}: not in the lock; run scripts/rules_lock.py")
            continue
        current = lock_state([book])[book["id"]]
        changed = False
        for rid, was in released["rules"].items():
            now = current["rules"].get(rid)
            if now is None:
                errors.append(f"{book['id']}/{rid}: released rules are retired, not removed")
            elif now["fingerprint"] != was["fingerprint"]:
                changed = True
                if now["version"] <= was["version"]:
                    errors.append(f"{book['id']}/{rid}: changed without a new version (still {was['version']})")
        changed = changed or set(current["rules"]) != set(released["rules"])
        if changed and current["version"] == released["version"]:
            errors.append(f"{book['id']}: rules changed but the rulebook is still version {released['version']}")
        if not changed and current != released:
            errors.append(f"{book['id']}: the lock is out of date; run scripts/rules_lock.py")
    return errors
