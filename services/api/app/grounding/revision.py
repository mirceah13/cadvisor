"""
A revised submission against the review before it.

After a reviewer asks for changes, the drawings come back revised and are
analysed again. This says what the revision did to the earlier findings:
which are no longer reported, which are still there, which are new, and which
earlier decisions can stand because the drawing they were made on is the same
file, byte for byte.

Findings are matched as run_compare matches them. A revised drawing may have a
new file name, so `renamed` maps each later name to the name it replaces.

No third-party imports: tested where only pytest is installed.
"""
from typing import Any, Dict, List, Optional

from app.grounding import run_compare

Finding = Dict[str, Any]     # {"id", "severity", "status", "evidence", "statement"}

DECIDED = ("accepted", "modified", "rejected")
CONFIRMED = ("accepted", "modified")


def _hashes(inputs: Optional[Dict[str, Any]]) -> Dict[str, str]:
    return {f["name"]: f.get("sha256") or "" for f in (inputs or {}).get("files", []) if f.get("name")}


def files(earlier_inputs: Optional[Dict[str, Any]], later_inputs: Optional[Dict[str, Any]],
          renamed: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """
    Each drawing of the two runs and what the revision did to it:
    {"name", "change": "unchanged" | "revised" | "added" | "removed", "was": earlier name or None}.
    """
    renamed = renamed or {}
    before, after = _hashes(earlier_inputs), _hashes(later_inputs)
    out, replaced = [], set()
    for name, digest in after.items():
        was = renamed.get(name, name)
        if was in before:
            replaced.add(was)
            change = "unchanged" if digest and digest == before[was] else "revised"
            out.append({"name": name, "change": change, "was": was if was != name else None})
        else:
            out.append({"name": name, "change": "added", "was": None})
    out += [{"name": name, "change": "removed", "was": None} for name in before if name not in replaced]
    return sorted(out, key=lambda f: f["name"].lower())


def classify(
    earlier: List[Finding], later: List[Finding],
    earlier_inputs: Optional[Dict[str, Any]] = None, later_inputs: Optional[Dict[str, Any]] = None,
    renamed: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    {"matched", "resolved", "new", "files"}.

    matched: [{"earlier", "later", "drawing_changed", "carry"}] for a finding of
      both runs. `carry` is true when the earlier decision can stand: it was
      confirmed or dismissed, and what it was decided on has not changed.
    resolved: earlier findings that were not dismissed and are no longer reported.
    new: later findings the earlier run did not have.
    """
    renamed = renamed or {}
    before, after = run_compare._keyed(earlier), run_compare._keyed(later, renamed)
    drawings = files(earlier_inputs, later_inputs, renamed)
    state = {f["name"]: f["change"] for f in drawings}
    known = bool(earlier_inputs and later_inputs)
    anything_changed = not known or any(f["change"] != "unchanged" for f in drawings)

    def changed(finding: Finding) -> bool:
        name = run_compare.drawing(finding)
        if name and known:
            return state.get(name) != "unchanged"
        return anything_changed           # a finding about the building as a whole rests on every drawing

    matched = []
    for key, finding in after.items():
        if key not in before:
            continue
        was = before[key]
        moved = changed(finding)
        matched.append({"earlier": was, "later": finding, "drawing_changed": moved,
                        "carry": was.get("status") in DECIDED and not moved})
    return {
        "matched": matched,
        "resolved": [f for k, f in before.items() if k not in after and f.get("status") != "rejected"],
        "new": [f for k, f in after.items() if k not in before],
        "files": drawings,
    }


def summary(result: Dict[str, Any]) -> Dict[str, int]:
    """The numbers a reader wants first."""
    confirmed_again = [m for m in result["matched"] if m["earlier"].get("status") in CONFIRMED]
    return {
        "resolved": len(result["resolved"]),
        "resolved_confirmed": sum(1 for f in result["resolved"] if f.get("status") in CONFIRMED),
        "still_open": len(confirmed_again),
        "new": len(result["new"]),
        "carried": sum(1 for m in result["matched"] if m["carry"]),
        "dismissed_again": sum(1 for m in result["matched"] if m["earlier"].get("status") == "rejected"),
    }
