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

A book is written in English. Its wording in another language is a file of its
own (`books/wording/<book>.<language>.json`) with the title, description and
recommendation of every rule and nothing else: what a rule checks, how
severely and on what authority exists once. A finding is worded in the
language set around the analysis (app.core.i18n).
"""
import hashlib
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core import i18n

BOOKS_DIR = Path(__file__).parent / "books"
LOCK_FILE = BOOKS_DIR / "rules.lock.json"
WORDING_DIR = BOOKS_DIR / "wording"
WORDED = ("title", "description", "recommendation")

SEVERITIES = ("critical", "warning", "info")
BASES = ("regulation", "practice")
STATUSES = ("active", "retired")
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_RULE_ID = re.compile(r"^[A-Z]{2}-[A-Z]+-\d{3}$")


def _plain(value: Any) -> Any:
    """A template value as JSON keeps it: numbers stay numbers so they format the same again."""
    return value if isinstance(value, (str, int, float, bool)) or value is None else str(value)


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
    # {"ro": {"title": ..., "description": ..., "recommendation": ...}}
    wording: Dict[str, Dict[str, str]] = field(default_factory=dict)

    @property
    def active(self) -> bool:
        return self.status == "active"

    def text(self, part: str, language: Optional[str] = None) -> str:
        """The rule's title, description or recommendation in a language (default: the current one)."""
        language = i18n.normalise(language) if language else i18n.current()
        return (self.wording.get(language) or {}).get(part) or getattr(self, part)

    def reference(self) -> Dict[str, Any]:
        """What a finding stores about the rule that produced it."""
        return {
            "id": self.id, "version": self.version, "title": self.text("title"),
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
            "title": self.text("title").format_map(values),
            "description": self.text("description").format_map(values),
            "recommendation": self.text("recommendation").format_map(values),
            "location": location,
            "references": references,
            "confidence": self.confidence,
            # The values are kept so the finding can be worded again in a reader's language
            "rule": {**self.reference(), "values": {k: _plain(v) for k, v in values.items()}},
        }

    def reworded(self, evidence: Dict[str, Any], language: Optional[str] = None) -> Dict[str, Any]:
        """
        A stored finding of this rule, worded in a language (default: the current one).

        The values come from the finding if it kept them, else they are read back
        out of its text. Anything that does not fit this rule's wording (another
        version of the rule, text a reviewer edited) is returned as it is.
        """
        language = i18n.normalise(language) if language else i18n.current()
        stored = evidence.get("rule") or {}
        if stored.get("version") != self.version:
            return evidence
        values = stored.get("values")
        if values is None:
            values = self._values_of(evidence)
            if values is None:
                return evidence
        elif not self._same_text(evidence, values):
            return evidence                      # edited since it was written
        values = _Blank(values)
        try:
            worded = {part: self.text(part, language).format_map(values) for part in WORDED}
        except (ValueError, TypeError):
            return evidence
        return {**evidence, **worded, "rule": {**stored, "title": self.text("title", language)}}

    def _languages(self) -> List[Optional[str]]:
        return [None, *self.wording]

    def _template(self, part: str, language: Optional[str]) -> str:
        return getattr(self, part) if language is None else (self.wording[language].get(part) or getattr(self, part))

    def _same_text(self, evidence: Dict[str, Any], values: Dict[str, Any]) -> bool:
        """Is the finding's text still what this rule writes for these values, in some language?"""
        for language in self._languages():
            try:
                if all((evidence.get(part) or "") == self._template(part, language).format_map(_Blank(values))
                       for part in WORDED):
                    return True
            except (ValueError, TypeError):
                continue
        return False

    def _values_of(self, evidence: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """The values a finding was written with, read back out of its text."""
        for language in self._languages():
            values: Dict[str, Any] = {}
            for part in WORDED:
                found = i18n.read_back(self._template(part, language), evidence.get(part) or "")
                if found is None:
                    break
                values.update(found)
            else:
                return values
        return None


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
    titles: Dict[str, str] = field(default_factory=dict)   # the book's title in other languages
    histories: Dict[str, Dict[str, List[str]]] = field(default_factory=dict)   # its change history, likewise
    topics: List[Dict[str, Any]] = field(default_factory=list)   # the rules grouped by subject, in reading order
    topic_titles: Dict[str, Dict[str, str]] = field(default_factory=dict)   # the subjects' names in other languages

    def sections(self, language: Optional[str] = None) -> List[Dict[str, Any]]:
        """The book's subjects, each with the ids of its rules, named in a language (default: the current one)."""
        language = i18n.normalise(language) if language else i18n.current()
        worded = self.topic_titles.get(language) or {}
        return [{"id": t["id"], "title": worded.get(t["id"]) or t["title"], "rules": list(t["rules"])}
                for t in self.topics]

    def history(self, language: Optional[str] = None) -> List[Dict[str, Any]]:
        """The change history in a language (default: the current one); English where not worded."""
        language = i18n.normalise(language) if language else i18n.current()
        worded = self.histories.get(language) or {}
        return [{**entry, "changes": worded.get(entry["version"]) or entry["changes"]} for entry in self.changelog]

    def name(self, language: Optional[str] = None) -> str:
        language = i18n.normalise(language) if language else i18n.current()
        return self.titles.get(language) or self.title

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
    if book.get("topics"):      # a book that groups its rules by subject groups all of them, each once
        placed: List[str] = []
        for topic in book["topics"]:
            if not topic.get("id") or not topic.get("title") or not topic.get("rules"):
                errors.append(f"{name}: a topic has an id, a title and rules")
            placed += list(topic.get("rules") or [])
        for rid in sorted(set(placed) - seen):
            errors.append(f"{name}/{rid}: a topic names a rule that does not exist")
        for rid in sorted(seen - set(placed)):
            errors.append(f"{name}/{rid}: is in no topic")
        for rid in sorted({r for r in placed if placed.count(r) > 1}):
            errors.append(f"{name}/{rid}: is in more than one topic")
    return errors


_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def read_wording(book_id: str, directory: Path = WORDING_DIR) -> Dict[str, Dict[str, Any]]:
    """A book's wording files by language: {"ro": {"title": ..., "rules": {...}}}."""
    out = {}
    for path in sorted(directory.glob(f"{book_id}.*.json")):
        wording = json.loads(path.read_text(encoding="utf-8"))
        out[str(wording.get("language") or path.name.split(".")[-2])] = wording
    return out


def validate_wording(book: Dict[str, Any], wording: Dict[str, Any]) -> List[str]:
    """
    A translation says the same thing: every rule is worded, nothing else is,
    and each sentence names exactly the values the English one names.
    """
    name = f"{book.get('id')}.{wording.get('language')}"
    errors: List[str] = []
    if wording.get("book") != book.get("id"):
        errors.append(f"{name}: is for book '{wording.get('book')}'")
    if wording.get("language") not in i18n.LANGUAGES:
        errors.append(f"{name}: unknown language")
    if not wording.get("title"):
        errors.append(f"{name}: the book's title is missing")
    history = wording.get("changelog") or {}
    for entry in book.get("changelog", []):
        if len(history.get(entry.get("version")) or []) != len(entry.get("changes") or []):
            errors.append(f"{name}: the changes of version {entry.get('version')} are not all worded")
    topics = wording.get("topics") or {}
    for topic in book.get("topics") or []:
        if not str(topics.get(topic.get("id")) or "").strip():
            errors.append(f"{name}: topic '{topic.get('id')}' is not worded")
    worded = wording.get("rules") or {}
    rules = {r["id"]: r for r in book.get("rules", [])}
    for rid in sorted(set(worded) - set(rules)):
        errors.append(f"{name}/{rid}: there is no such rule")
    for rid, rule in rules.items():
        text = worded.get(rid)
        if not text:
            errors.append(f"{name}/{rid}: not worded")
            continue
        for part in WORDED:
            if not str(text.get(part) or "").strip():
                errors.append(f"{name}/{rid}: '{part}' is missing")
            elif set(_PLACEHOLDER.findall(text[part])) != set(_PLACEHOLDER.findall(rule.get(part) or "")):
                errors.append(f"{name}/{rid}: '{part}' does not name the same values as the English")
    return errors


def _build(book: Dict[str, Any], wording: Optional[Dict[str, Dict[str, Any]]] = None) -> Rulebook:
    wording = wording or {}
    rules = {}
    for raw in book["rules"]:
        rules[raw["id"]] = Rule(
            id=raw["id"], version=raw["version"], check=raw["check"], evaluator=raw["evaluator"],
            title=raw["title"], severity=raw["severity"], confidence=float(raw["confidence"]),
            basis=raw["basis"], description=raw["description"], recommendation=raw["recommendation"],
            book_id=book["id"], book_version=book["version"], regulation=book["regulation"],
            citation=raw.get("citation"), params=raw.get("params") or {}, status=raw.get("status", "active"),
            wording={language: {part: text["rules"][raw["id"]][part] for part in WORDED}
                     for language, text in wording.items()},
        )
    return Rulebook(
        id=book["id"], title=book["title"], jurisdiction=book["jurisdiction"], regulation=book["regulation"],
        version=book["version"], released=book["released"], changelog=book["changelog"], rules=rules,
        titles={language: text["title"] for language, text in wording.items()},
        histories={language: text.get("changelog") or {} for language, text in wording.items()},
        topics=book.get("topics") or [],
        topic_titles={language: text.get("topics") or {} for language, text in wording.items()},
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
        wording = {} if errors else read_wording(raw["id"])
        for text in wording.values():
            errors += validate_wording(raw, text)
        if errors:
            raise ValueError("Rulebook cannot be used: " + "; ".join(errors))
        books[raw["id"]] = _build(raw, wording)
    return books


def rule_index(check: Optional[str] = None) -> Dict[str, Rule]:
    """Active rules by id, optionally only those of one check."""
    return {
        rule.id: rule
        for book in load_rulebooks().values() for rule in book.rules.values()
        if rule.active and (check is None or rule.check == check)
    }


def reword(evidence: Optional[Dict[str, Any]], language: Optional[str] = None) -> Dict[str, Any]:
    """A stored finding's evidence, with a rule finding worded in a language (default: the current one)."""
    evidence = evidence or {}
    rule = rule_index().get((evidence.get("rule") or {}).get("id"))
    return rule.reworded(evidence, language) if rule else evidence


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
