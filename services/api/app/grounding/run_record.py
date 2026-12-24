"""
What an analysis run was given, so its result can be explained later and
recognised as out of date.

A run records the drawings by their content hash, the declared building
details, the rule books and their versions, the regulations in the knowledge
base and the wording of the model's instructions. `outdated` compares that
record with the same things as they are now.

No third-party imports: tested where only pytest is installed.
"""
from app.core.i18n import tr
import hashlib
from typing import Tuple, Any, Dict, List, Optional


def prompt_version(system_prompt: str) -> str:
    """Changes whenever the model's standing instructions change."""
    return hashlib.sha256((system_prompt or "").encode()).hexdigest()[:12]


def inputs(
    files: List[Dict[str, Any]],
    declared: Optional[Dict[str, Any]],
    rulebooks: List[Dict[str, Any]],
    regulations: List[Dict[str, Any]],
    prompt: str,
    language: str = "en",
) -> Dict[str, Any]:
    """
    The record stored on a run.

    files: [{"id", "name", "sha256", "size_bytes"}]; rulebooks: [{"id", "version", ...}];
    regulations: [{"id", "title", "excerpts"}].
    """
    return {
        "files": sorted(
            ({"id": str(f["id"]), "name": f["name"], "sha256": f["sha256"], "size_bytes": f.get("size_bytes")}
             for f in files),
            key=lambda f: (f["name"], f["sha256"]),
        ),
        "declared": dict(sorted((declared or {}).items())),
        "rulebooks": sorted(({"id": b["id"], "version": b["version"]} for b in rulebooks), key=lambda b: b["id"]),
        "regulations": sorted(
            ({"id": str(r["id"]), "title": r["title"], "excerpts": int(r.get("excerpts") or 0)} for r in regulations),
            key=lambda r: r["title"],
        ),
        "prompt_version": prompt_version(prompt),
        # What the findings are written in. Runs from before this was recorded were in English.
        "language": language,
    }


def changes(recorded: Optional[Dict[str, Any]], current: Dict[str, Any],
             when: Optional[str] = None) -> List[Tuple[str, str]]:
    """
    What differs between what a run was given and `current`, as (kind, sentence):
    kind is "file", "declared", "rulebook", "regulation", "prompt" or "language".
    Empty when nothing does, and for runs made before inputs were recorded.
    """
    if not recorded:
        return []
    when = tr(when or "after this run")
    reasons: List[Tuple[str, str]] = []

    before = {f["sha256"]: f["name"] for f in recorded.get("files", [])}
    now = {f["sha256"]: f["name"] for f in current.get("files", [])}
    before_names, now_names = set(before.values()), set(now.values())
    for sha, name in sorted(now.items(), key=lambda item: item[1]):
        if sha not in before:
            reasons.append(("file", tr("{name} was replaced {when}", name=name, when=when) if name in before_names
                           else tr("{name} was added {when}", name=name, when=when)))
    for sha, name in sorted(before.items(), key=lambda item: item[1]):
        if sha not in now and name not in now_names:
            reasons.append(("file", tr("{name} was removed {when}", name=name, when=when)))

    if (recorded.get("declared") or {}) != (current.get("declared") or {}):
        changed = sorted(k for k in set(recorded.get("declared") or {}) | set(current.get("declared") or {})
                         if (recorded.get("declared") or {}).get(k) != (current.get("declared") or {}).get(k))
        reasons.append(("declared", tr("The building details changed {when}: {fields}", when=when, fields=", ".join(changed))))

    then = {b["id"]: b["version"] for b in recorded.get("rulebooks", [])}
    for book in current.get("rulebooks", []):
        if book["id"] not in then:
            reasons.append(("rulebook", tr("Rule book {book} was added {when}", book=book['id'], when=when)))
        elif then[book["id"]] != book["version"]:
            reasons.append(("rulebook", tr("Rule book {book} changed from version {old} to {new}",
                              book=book['id'], old=then[book['id']], new=book['version'])))

    had = {r["id"]: r for r in recorded.get("regulations", [])}
    have = {r["id"]: r for r in current.get("regulations", [])}
    for rid, regulation in sorted(have.items(), key=lambda item: item[1]["title"]):
        if rid not in had:
            reasons.append(("regulation", tr('The regulation "{title}" was added {when}', title=regulation['title'], when=when)))
        elif had[rid].get("excerpts") != regulation.get("excerpts"):
            reasons.append(("regulation", tr('The regulation "{title}" was read again {when}', title=regulation['title'], when=when)))
    for rid, regulation in sorted(had.items(), key=lambda item: item[1]["title"]):
        if rid not in have:
            reasons.append(("regulation", tr('The regulation "{title}" was removed {when}', title=regulation['title'], when=when)))

    if recorded.get("prompt_version") and recorded["prompt_version"] != current.get("prompt_version"):
        reasons.append(("prompt", tr("The model's instructions changed {when}", when=when)))
    if (recorded.get("language") or "en") != (current.get("language") or "en"):
        reasons.append(("language", tr("The language of the findings changed {when}", when=when)))
    return reasons



def outdated(recorded: Optional[Dict[str, Any]], current: Dict[str, Any],
             when: Optional[str] = None) -> List[str]:
    """Why a run no longer describes the submission as it stands, in words. Empty when it still does."""
    return [sentence for _, sentence in changes(recorded, current, when)]
