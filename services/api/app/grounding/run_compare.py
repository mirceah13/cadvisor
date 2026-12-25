"""
What changed between two analysis runs of the same submission, and why.

Findings are matched by what they rest on, not by their wording: a rule
finding by its rule and drawing, a model finding by the drawing facts it cites
(a model words the same observation differently each time). Each difference
then gets the most specific cause the two runs' records support.

No third-party imports: tested where only pytest is installed.
"""
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from app.core.i18n import tr
from app.grounding.run_record import changes

Finding = Dict[str, Any]     # {"id", "severity", "evidence": {...}, "statement"}

UNNUMBERED = ("One of these runs was made before findings carried a rule number, "
              "so its findings cannot be matched one to one with the other run's.")
MODEL_SAW_OTHER = ("The model was shown a different set of drawings in the two runs, "
                   "and its answers also vary from run to run.")
MODEL_VARIES = "The model's answers vary from run to run, even on the same input."


def drawing(finding: Finding) -> str:
    """The file a finding is about: the part of its location before the layer."""
    name = ((finding.get("evidence") or {}).get("location") or "").split(" · ")[0].strip()
    return name if re.search(r"\.\w{2,5}$", name) else ""       # "Floor plans" is a place, not a file


def source(finding: Finding) -> str:
    evidence = finding.get("evidence") or {}
    if evidence.get("rule"):
        return "rule"
    return "model" if str(evidence.get("method") or "").startswith("model") else "check"


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", (text or "").lower()))


def key(finding: Finding) -> Tuple:
    """What makes two findings of different runs the same finding."""
    evidence = finding.get("evidence") or {}
    kind = source(finding)
    if kind == "rule":
        return ("rule", evidence["rule"].get("id"), drawing(finding))
    if kind == "model":
        facts = sorted({_words(f.get("text", "")) for f in evidence.get("facts") or [] if f.get("text")})
        if facts:
            return ("model", drawing(finding), tuple(facts))
    return (kind, drawing(finding), _words(evidence.get("title") or finding.get("statement") or ""))


def _keyed(findings: List[Finding], renamed: Optional[Dict[str, str]] = None) -> Dict[Tuple, Finding]:
    """Findings by key; a second finding with the same key in one run gets its own slot."""
    seen: Counter = Counter()
    out = {}
    for finding in findings:
        k = key(finding)
        name = drawing(finding)
        if renamed and name in renamed:
            # a revised drawing under a new file name is still the drawing it replaces
            k = tuple(renamed[name] if part == name else part for part in k)
        out[k + (seen[k],)] = finding
        seen[k] += 1
    return out


def _drawings(inputs: Optional[Dict[str, Any]], findings: List[Finding]) -> Optional[set]:
    """The drawings a run read: from its record, else (older runs) from its findings."""
    if inputs:
        return {f["name"] for f in inputs.get("files", [])}
    names = {drawing(f) for f in findings} - {""}
    return names or None


def _shown(finding: Finding, why: str) -> Dict[str, Any]:
    evidence = finding.get("evidence") or {}
    return {
        "id": finding.get("id"),
        "title": evidence.get("title") or (finding.get("statement") or "")[:120],
        "severity": finding.get("severity"),
        "source": source(finding),
        "rule": (evidence.get("rule") or {}).get("id"),
        "drawing": drawing(finding) or None,
        "why": why,
    }


def compare(
    earlier: List[Finding], later: List[Finding],
    earlier_inputs: Optional[Dict[str, Any]] = None, later_inputs: Optional[Dict[str, Any]] = None,
    renamed: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    {"same", "new", "gone", "severity_changed", "input_changes", "inputs_known", "summary"}.
    "new" and "gone" list findings with the reason each one differs.
    `renamed` maps a later drawing's name to the name of the earlier drawing it is a revision of.
    """
    renamed = renamed or {}
    revision_of = {old: new for new, old in renamed.items()}
    before, after = _keyed(earlier), _keyed(later, renamed)
    drawings_before = _drawings(earlier_inputs, earlier)
    drawings_after = _drawings(later_inputs, later)
    inputs_known = bool(earlier_inputs and later_inputs)
    # A revision under a new name is the same drawing, replaced: say that, not "one removed, one added"
    as_before = later_inputs if not (renamed and later_inputs) else {
        **later_inputs, "files": [{**f, "name": renamed.get(f.get("name"), f.get("name"))} for f in later_inputs.get("files", [])]}
    kinds = changes(earlier_inputs, as_before, when="between the two runs") if inputs_known else []
    input_changes = [sentence for _, sentence in kinds]
    if not inputs_known and drawings_before is not None and drawings_after is not None:
        # An older run recorded nothing, but its findings still name the drawings it read
        input_changes = (
            [tr("{name} was analysed in the earlier run but not in this one", name=name)
             for name in sorted(drawings_before - drawings_after)]
            + [tr("{name} was analysed in this run but not in the earlier one", name=name)
               for name in sorted(drawings_after - drawings_before)]
        )
    # Changes that are not about which drawings were read (those are explained per drawing)
    other_changes = [sentence for kind, sentence in kinds if kind != "file"]

    # Findings from before the rule library carry no rule number to match on
    unnumbered = any(source(f) == "check" for f in earlier + later)

    def why(finding: Finding, gone: bool) -> str:
        name = drawing(finding)
        if name and gone and name in revision_of:
            return tr("{name} was replaced by its revision, {revision}.", name=name, revision=revision_of[name])
        if name and not gone and name in renamed:
            return tr("{revision} is a revision of {name}.", name=renamed[name], revision=name)
        if name and gone and drawings_after is not None and name not in drawings_after:
            return tr("{name} was not part of this run.", name=name)
        if name and not gone and drawings_before is not None and name not in drawings_before:
            return tr("{name} was not part of the earlier run.", name=name)
        if other_changes:
            return tr("What the run was given changed: {changes}.", changes="; ".join(other_changes))
        if source(finding) == "model":
            # With other drawings in the run the model was shown different facts, which alone can change its answer
            return tr(MODEL_SAW_OTHER) if input_changes else tr(MODEL_VARIES)
        if unnumbered:
            return tr(UNNUMBERED)
        if inputs_known:
            return tr("The run was given the same input, so the way the product reads the drawing or applies this rule changed.")
        return tr("The earlier run did not record what it was given. A rule gives the same result for the same input, "
                  "so the input or the product changed in between.")

    gone = [_shown(before[k], why(before[k], True)) for k in before if k not in after]
    new = [_shown(after[k], why(after[k], False)) for k in after if k not in before]
    severity_changed = [
        {**_shown(after[k], ""), "from": before[k].get("severity"), "to": after[k].get("severity")}
        for k in after if k in before and before[k].get("severity") != after[k].get("severity")
    ]
    same = sum(1 for k in after if k in before)

    order = {"critical": 0, "warning": 1, "info": 2}
    for group in (gone, new):
        group.sort(key=lambda f: (order.get(f["severity"], 3), f["title"]))

    if not gone and not new and not severity_changed:
        summary = tr("The same findings as the earlier run.")
    else:
        parts = []
        if new:
            parts.append(tr("{count} new", count=len(new)))
        if gone:
            parts.append(tr("{count} no longer reported", count=len(gone)))
        if severity_changed:
            parts.append(tr("{count} with a different severity", count=len(severity_changed)))
        summary = ", ".join(parts) + tr("; {count} unchanged.", count=same)
        summary = summary[0].upper() + summary[1:]
    return {
        "same": same, "new": new, "gone": gone, "severity_changed": severity_changed,
        "input_changes": input_changes, "inputs_known": inputs_known, "summary": summary,
    }
