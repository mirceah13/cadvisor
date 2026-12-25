"""
Scores of the evaluation set over time (services/api/evals/history.jsonl).

One line per recorded run: when it ran, on which code and rulebook, in which
language, and what it scored. The file is kept with the code, so a change that
makes the findings worse shows up next to the change.
"""

import json
from typing import Any, Dict, Iterable, List, Optional


def entry(report: Dict[str, Any], commit: Optional[str] = None, note: Optional[str] = None) -> Dict[str, Any]:
    """The line a run leaves in the history."""
    summary = report.get("summary") or {}
    rules = summary.get("rules") or {}
    line: Dict[str, Any] = {
        "when": report.get("when"),
        "label": report.get("label"),
        "kind": "live" if summary.get("model") else "rules",
        "language": report.get("language") or "en",
        "commit": commit,
        "rulebooks": {b.get("id"): b.get("version") for b in report.get("rulebooks") or []},
        "cases": summary.get("cases"),
        "skipped": summary.get("skipped") or 0,
        "rules": {"passed": rules.get("cases_passed"), "cases": rules.get("cases"),
                  "missed": rules.get("missed"), "unexpected": rules.get("unexpected")},
    }
    if summary.get("read"):
        read = summary["read"]
        line["read"] = {"checks": read["checks"], "failed": read["failed"]}
    if summary.get("writing"):
        writing = summary["writing"]
        line["writing"] = {"findings": writing["findings"], "untranslated": writing["untranslated"],
                           "unfilled": writing["unfilled"]}
    if summary.get("model"):
        model, chosen = summary["model"], report.get("model") or {}
        usage = model.get("usage") or {}
        line["model"] = {
            "name": chosen.get("model"), "effort": chosen.get("effort"),
            "passed": model.get("cases_passed"), "cases": model.get("cases"),
            "kept": model.get("findings"), "discarded": model.get("discarded"),
            "survived": model.get("grounded_rate"),
            "missed": model.get("missed"), "false_alarms": model.get("false_alarms"),
            "wrong_language": model.get("wrong_language") or 0,
            "cost_usd": usage.get("cost_usd"), "seconds": usage.get("seconds"),
        }
    if note:
        line["note"] = note
    return line


def load(text: str) -> List[Dict[str, Any]]:
    """The history file's lines, oldest first. A line that is not a record is left out."""
    lines = []
    for raw in text.splitlines():
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict) and record.get("when"):
            lines.append(record)
    return sorted(lines, key=lambda r: r["when"])


def _share(part: Optional[Dict[str, Any]]) -> Optional[float]:
    if not part or not part.get("cases"):
        return None
    return (part.get("passed") or 0) / part["cases"]


def change(line: Dict[str, Any], earlier: Iterable[Dict[str, Any]]) -> str:
    """
    'worse', 'better' or '' against the last run that can be compared with this
    one: the same kind of run, in the same language, with the same model.
    """
    def key(r: Dict[str, Any]) -> tuple:
        return r.get("kind"), r.get("language") or "en", (r.get("model") or {}).get("name"), (r.get("model") or {}).get("effort")

    before = next((r for r in reversed(list(earlier)) if key(r) == key(line)), None)
    if before is None:
        return ""
    verdicts = []
    for part in ("rules", "model"):
        now, then = _share(line.get(part)), _share(before.get(part))
        if now is not None and then is not None and now != then:
            verdicts.append("worse" if now < then else "better")
    for part, field in (("read", "failed"), ("writing", "untranslated"), ("writing", "unfilled")):
        now, then = (line.get(part) or {}).get(field), (before.get(part) or {}).get(field)
        if now is not None and then is not None and now != then:
            verdicts.append("worse" if now > then else "better")
    return "worse" if "worse" in verdicts else "better" if "better" in verdicts else ""


def table(lines: List[Dict[str, Any]]) -> str:
    """The history as a table, oldest first, each run marked against the one before it."""
    if not lines:
        return "No run has been recorded yet. Record one with: python -m evals --record"
    rows = [("When", "Run", "Lang", "Rulebook", "Rules", "Reading", "Wording", "Model", "Model cases", "Survived", "Cost", "")]
    for i, line in enumerate(lines):
        rules, model = line.get("rules") or {}, line.get("model")
        read, writing = line.get("read"), line.get("writing")
        rows.append((
            str(line["when"])[:16].replace("T", " "),
            str(line.get("label") or line.get("kind") or ""),
            line.get("language") or "en",
            ", ".join(str(v) for v in (line.get("rulebooks") or {}).values()),
            f"{rules.get('passed')}/{rules.get('cases')}",
            f"{read['checks'] - read['failed']}/{read['checks']}" if read else "-",
            ("ok" if not writing["untranslated"] and not writing["unfilled"]
             else f"{writing['untranslated'] + writing['unfilled']} wrong") if writing else "-",
            (f"{model.get('name')}" + (f" {model['effort']}" if model.get("effort") else "")) if model else "-",
            f"{model.get('passed')}/{model.get('cases')}" if model else "-",
            f"{model['survived']:.0%}" if model and model.get("survived") is not None else "-",
            f"${model['cost_usd']:.3f}" if model and model.get("cost_usd") is not None else "-",
            change(line, lines[:i]),
        ))
    widths = [max(len(row[c]) for row in rows) for c in range(len(rows[0]))]
    out = ["  ".join(cell.ljust(widths[c]) for c, cell in enumerate(row)).rstrip() for row in rows]
    out.insert(1, "  ".join("-" * w for w in widths).rstrip())
    return "\n".join(out)
