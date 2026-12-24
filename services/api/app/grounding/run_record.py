"""
What an analysis run was given, so its result can be explained later and
recognised as out of date.

A run records the drawings by their content hash, the declared building
details, the rule books and their versions, the regulations in the knowledge
base and the wording of the model's instructions. `outdated` compares that
record with the same things as they are now.

No third-party imports: tested where only pytest is installed.
"""
import hashlib
from typing import Any, Dict, List, Optional


def prompt_version(system_prompt: str) -> str:
    """Changes whenever the model's standing instructions change."""
    return hashlib.sha256((system_prompt or "").encode()).hexdigest()[:12]


def inputs(
    files: List[Dict[str, Any]],
    declared: Optional[Dict[str, Any]],
    rulebooks: List[Dict[str, Any]],
    regulations: List[Dict[str, Any]],
    prompt: str,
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
    }


def outdated(recorded: Optional[Dict[str, Any]], current: Dict[str, Any]) -> List[str]:
    """
    Why a run no longer describes the submission as it stands. Empty when it
    still does, and for runs made before inputs were recorded (nothing to compare).
    """
    if not recorded:
        return []
    reasons: List[str] = []

    before = {f["sha256"]: f["name"] for f in recorded.get("files", [])}
    now = {f["sha256"]: f["name"] for f in current.get("files", [])}
    before_names, now_names = set(before.values()), set(now.values())
    for sha, name in sorted(now.items(), key=lambda item: item[1]):
        if sha not in before:
            reasons.append(f"{name} was replaced after this run" if name in before_names
                           else f"{name} was added after this run")
    for sha, name in sorted(before.items(), key=lambda item: item[1]):
        if sha not in now and name not in now_names:
            reasons.append(f"{name} was removed after this run")

    if (recorded.get("declared") or {}) != (current.get("declared") or {}):
        changed = sorted(k for k in set(recorded.get("declared") or {}) | set(current.get("declared") or {})
                         if (recorded.get("declared") or {}).get(k) != (current.get("declared") or {}).get(k))
        reasons.append("The building details changed after this run: " + ", ".join(changed))

    then = {b["id"]: b["version"] for b in recorded.get("rulebooks", [])}
    for book in current.get("rulebooks", []):
        if book["id"] not in then:
            reasons.append(f"Rule book {book['id']} was added after this run")
        elif then[book["id"]] != book["version"]:
            reasons.append(f"Rule book {book['id']} changed from version {then[book['id']]} to {book['version']}")

    had = {r["id"]: r for r in recorded.get("regulations", [])}
    have = {r["id"]: r for r in current.get("regulations", [])}
    for rid, regulation in sorted(have.items(), key=lambda item: item[1]["title"]):
        if rid not in had:
            reasons.append(f"The regulation \"{regulation['title']}\" was added after this run")
        elif had[rid].get("excerpts") != regulation.get("excerpts"):
            reasons.append(f"The regulation \"{regulation['title']}\" was read again after this run")
    for rid, regulation in sorted(had.items(), key=lambda item: item[1]["title"]):
        if rid not in have:
            reasons.append(f"The regulation \"{regulation['title']}\" was removed after this run")

    if recorded.get("prompt_version") and recorded["prompt_version"] != current.get("prompt_version"):
        reasons.append("The model's instructions changed after this run")
    return reasons
