"""
Scoring for the evaluation set (services/api/evals).

A case is a drawing with known answers. The rules must report exactly the
rules the case lists. The model is held to what can be known for certain:
findings it must make, findings it must never make (repeating a rule, raising
an alarm on a sound plan), and how much of what it said survived checking.
"""

import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional

from app.grounding.evidence import strip_diacritics
from app.grounding.model_plan import add_usage


def score_rules(expected: Iterable[str], got: Iterable[str]) -> Dict[str, Any]:
    """Rule ids reported against rule ids expected, counting repeats."""
    want, have = Counter(expected), Counter(got)
    missed = sorted((want - have).elements())
    unexpected = sorted((have - want).elements())
    return {
        "expected": sum(want.values()),
        "reported": sum(have.values()),
        "missed": missed,
        "unexpected": unexpected,
        "passed": not missed and not unexpected,
    }


def _plain(text: Any) -> str:
    return strip_diacritics(str(text or "")).lower()


def matches(matcher: Dict[str, Any], finding: Dict[str, Any]) -> bool:
    """
    Does a finding fit a matcher? Every key the matcher gives must fit:
      fact      a pattern found in one of the drawing facts the finding cites
      quote     a pattern found in the regulation text it quotes
      text      a pattern found in its title or description
      severity  one severity, or a list of them
    Patterns are regular expressions, matched without case or diacritics.
    """
    def found(pattern: str, texts: Iterable[Any]) -> bool:
        return any(re.search(_plain(pattern), _plain(t)) for t in texts)

    if "fact" in matcher and not found(matcher["fact"], [f.get("text") for f in finding.get("facts") or []]):
        return False
    if "quote" in matcher and not found(matcher["quote"], [(finding.get("citation") or {}).get("quote")]):
        return False
    if "text" in matcher and not found(matcher["text"], [finding.get("title"), finding.get("description")]):
        return False
    if "severity" in matcher:
        allowed = matcher["severity"] if isinstance(matcher["severity"], list) else [matcher["severity"]]
        if finding.get("severity") not in allowed:
            return False
    return any(k in matcher for k in ("fact", "quote", "text", "severity"))


def score_model(expect: Optional[Dict[str, Any]], kept: List[Dict[str, Any]],
                coverage: Dict[str, Any]) -> Dict[str, Any]:
    """One model pass against a case's expectations."""
    expect = expect or {}
    discarded = coverage.get("discarded") or []
    said = len(kept) + len(discarded)

    missed = [m["id"] for m in expect.get("expect") or [] if not any(matches(m, f) for f in kept)]
    broken = [
        {"id": m["id"], "finding": f.get("title")}
        for m in expect.get("never") or [] for f in kept if matches(m, f)
    ]
    critical = [f.get("title") for f in kept if f.get("severity") == "critical"]
    max_critical = expect.get("max_critical")
    false_alarms = critical[max_critical:] if max_critical is not None else []
    # "info" findings: on a plan with nothing to act on, each one is a note that something is fine
    notes = [f.get("title") for f in kept if f.get("severity") == "info"]
    max_info = expect.get("max_info")
    needless = notes[max_info:] if max_info is not None else []
    # A finding whose own numbers say the limit is met contradicts itself
    contradicted = [f.get("title") for f in kept
                    if (f.get("numeric_check") or {}).get("result") == "meets" and f.get("severity") != "info"]

    ran = coverage.get("status") == "assessed"
    return {
        "status": coverage.get("status"),
        "reason": coverage.get("reason"),
        "model": coverage.get("model"),
        "effort": coverage.get("effort"),
        "usage": coverage.get("usage"),
        "findings": len(kept),
        "discarded": len(discarded),
        "grounded_rate": round(len(kept) / said, 3) if said else None,
        "confirmed_by_numbers": sum(1 for f in kept if f.get("verified") == "numbers"),
        "not_assessed": len(coverage.get("not_assessed") or []),
        "truncated": bool(coverage.get("truncated")),
        "expected": len(expect.get("expect") or []),
        "missed": missed,
        "never_broken": broken,
        "false_alarms": false_alarms,
        "contradicted": contradicted,
        "info_notes": len(notes),
        "needless_notes": needless,
        "titles": [f"{f.get('severity')}: {f.get('title')}" for f in kept],
        "passed": ran and not missed and not broken and not false_alarms and not contradicted and not needless,
    }


def summarise(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Totals over the cases of one run."""
    rules = [r["rules"] for r in results if r.get("rules")]
    models = [r["model"] for r in results if r.get("model")]
    summary: Dict[str, Any] = {
        "cases": len(results),
        "rules": {
            "cases_passed": sum(1 for r in rules if r["passed"]),
            "cases": len(rules),
            "expected": sum(r["expected"] for r in rules),
            "missed": sum(len(r["missed"]) for r in rules),
            "unexpected": sum(len(r["unexpected"]) for r in rules),
        },
    }
    if models:
        said = sum(m["findings"] + m["discarded"] for m in models)
        usage = None
        for m in models:
            usage = add_usage(usage, m.get("usage"))
        summary["model"] = {
            "cases_passed": sum(1 for m in models if m["passed"]),
            "cases": len(models),
            "did_not_run": sum(1 for m in models if m["status"] != "assessed"),
            "findings": sum(m["findings"] for m in models),
            "discarded": sum(m["discarded"] for m in models),
            "grounded_rate": round(sum(m["findings"] for m in models) / said, 3) if said else None,
            "expected": sum(m["expected"] for m in models),
            "missed": sum(len(m["missed"]) for m in models),
            "never_broken": sum(len(m["never_broken"]) for m in models),
            "false_alarms": sum(len(m["false_alarms"]) for m in models),
            "contradicted": sum(len(m["contradicted"]) for m in models),
            "info_notes": sum(m.get("info_notes", 0) for m in models),
            "usage": usage,
        }
    return summary


def compare(before: Dict[str, Any], after: Dict[str, Any]) -> List[str]:
    """What changed between two runs, in sentences. Worse first."""
    worse: List[str] = []
    better: List[str] = []
    old = {r["id"]: r for r in before.get("results") or []}
    for result in after.get("results") or []:
        prior = old.get(result["id"])
        if prior is None:
            better.append(f"{result['id']}: new case")
            continue
        for part in ("rules", "model"):
            now, then = result.get(part), prior.get(part)
            if not now or not then:
                continue
            if then["passed"] and not now["passed"]:
                worse.append(f"{result['id']}: {part} passed before, fails now")
            elif now["passed"] and not then["passed"]:
                better.append(f"{result['id']}: {part} failed before, passes now")
    a, b = (before.get("summary") or {}).get("model"), (after.get("summary") or {}).get("model")
    if a and b:
        for key, label, lower_is_better in (
            ("grounded_rate", "share of model findings that survived checking", False),
            ("findings", "model findings kept", None),
            ("discarded", "model findings discarded", True),
            ("info_notes", "info notes among them", True),
        ):
            if a.get(key) != b.get(key) and a.get(key) is not None and b.get(key) is not None:
                line = f"{label}: {a[key]} -> {b[key]}"
                if lower_is_better is None:
                    better.append(line)
                else:
                    (worse if (b[key] > a[key]) == lower_is_better else better).append(line)
        ca, cb = (a.get("usage") or {}).get("cost_usd"), (b.get("usage") or {}).get("cost_usd")
        if ca is not None and cb is not None and ca != cb:
            (worse if cb > ca else better).append(f"cost of the run: ${ca:.3f} -> ${cb:.3f}")
    return [f"WORSE  {line}" for line in worse] + [f"       {line}" for line in better]
