"""
Runs the evaluation set: every case's drawing goes through the real reader, the
real rules and, when asked, the real model pass. Nothing is saved to the database.

    python -m evals                      rules only: free, no network, a second or two
    python -m evals --live               also the model pass (spends on the model account)
    python -m evals --live --plan '{"fire_safety": {"effort": "high"}}' --label high
    python -m evals --compare evals/results/default.json evals/results/high.json
"""

import argparse
import asyncio
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.grounding.eval_score import compare, score_model, score_rules, summarise

HERE = Path(__file__).resolve().parent
CASES_DIR = HERE / "cases"
RESULTS_DIR = HERE / "results"
BASELINE = HERE / "baseline.json"
CHECK = "fire_safety"


def load_cases(only: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(CASES_DIR.glob("*.json"))]
    ids = [c["id"] for c in cases]
    if len(set(ids)) != len(ids):
        raise ValueError("Two evaluation cases share an id")
    if only:
        unknown = set(only) - set(ids)
        if unknown:
            raise ValueError(f"No such case: {', '.join(sorted(unknown))}")
        cases = [c for c in cases if c["id"] in only]
    return cases


def read_drawings(case: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Build the case's drawings and read them with the parser an upload goes through."""
    from app.services.cad_parser import DXFParser
    from evals.drawings import build

    files = []
    with tempfile.TemporaryDirectory() as folder:
        for spec in case["drawings"]:
            path = build(spec, os.path.join(folder, spec["name"]))
            files.append({"file_name": spec["name"], "file_type": "dxf", "data": DXFParser().parse(path)})
    return files


def run_rules(case: Dict[str, Any], files: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from app.services.fire_safety_analyzer import FireSafetyAnalyzer

    analysis = FireSafetyAnalyzer().analyze_fire_safety(
        submission_profile={"building": case["building"]},
        cad_files_metadata=files,
        kb_context=[],
        declared=case.get("declared"),
    )
    return analysis["findings"]


async def run_model(engine: Any, org_id: Any, case: Dict[str, Any], files: List[Dict[str, Any]],
                    rule_findings: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The model pass of the fire check, as the analysis runs it, told what the rules reported."""
    from app.grounding.evidence import build_evidence

    result = await engine.model_pass(
        build_evidence(files, declared=case.get("declared")),
        {"building": case["building"]},
        CHECK,
        org_id,
        already_reported=[f.get("title") for f in rule_findings],
    )
    return score_model(case["expect"].get("model"), result["kept"], result["coverage"])


def regulation_org(db: Any, wanted: Optional[str]) -> Any:
    """The organization whose knowledge base the model pass searches."""
    from sqlalchemy import text

    if wanted:
        return wanted
    row = db.execute(text(
        "SELECT org_id FROM knowledge_sources GROUP BY org_id ORDER BY count(*) DESC LIMIT 1"
    )).first()
    if row is None:
        raise SystemExit("No organization has a regulation in its knowledge base, so the model pass has nothing to cite.")
    return row[0]


async def run(only: Optional[List[str]] = None, live: bool = False, plan: Any = None,
              org: Optional[str] = None, repeat: int = 1, label: str = "run") -> Dict[str, Any]:
    cases = load_cases(only)
    engine = db = org_id = None
    report: Dict[str, Any] = {"label": label, "when": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    if live:
        from app.core.database import SessionLocal
        from app.services.analysis import AnalysisEngine
        from app.services.llm import LLMService

        db = SessionLocal()
        org_id = regulation_org(db, org)
        engine = AnalysisEngine(db)
        engine.llm_service = LLMService(plan=plan if plan is not None else None)
        choice = engine.llm_service.choice(CHECK)
        report["model"] = {"provider": choice.provider, "model": choice.model, "effort": choice.effort}
        report["plan"] = engine.llm_service.plan

    from app.rules.library import load_rulebooks
    report["rulebooks"] = [book.summary() for book in load_rulebooks().values()]

    results = []
    try:
        for case in cases:
            files = read_drawings(case)
            rule_findings = run_rules(case, files)
            result: Dict[str, Any] = {
                "id": case["id"],
                "title": case["title"],
                "rules": score_rules(case["expect"]["rules"], [f["rule"]["id"] for f in rule_findings]),
            }
            if live and "model" in case["expect"]:
                runs = [await run_model(engine, org_id, case, files, rule_findings) for _ in range(max(1, repeat))]
                result["model"] = runs[0]
                if len(runs) > 1:
                    result["repeats"] = [
                        {"passed": r["passed"], "findings": r["findings"], "titles": r["titles"]} for r in runs[1:]
                    ]
                    result["model"]["stable"] = len({r["passed"] for r in runs}) == 1
                    for extra in runs[1:]:   # the cost of the run counts every call
                        from app.grounding.model_plan import add_usage
                        result["model"]["usage"] = add_usage(result["model"].get("usage"), extra.get("usage"))
            results.append(result)
    finally:
        if db is not None:
            db.close()

    report["results"] = results
    report["summary"] = summarise(results)
    return report


def rules_snapshot(report: Dict[str, Any]) -> Dict[str, Any]:
    """The part of a report that never changes between two runs of the same code."""
    return {
        "rulebooks": report["rulebooks"],
        "results": [{"id": r["id"], "rules": r["rules"]} for r in report["results"]],
        "summary": {"cases": report["summary"]["cases"], "rules": report["summary"]["rules"]},
    }


def render(report: Dict[str, Any]) -> str:
    lines = []
    model = report.get("model")
    if model:
        lines.append(f"Model pass: {model['model']}" + (f", {model['effort']} effort" if model.get("effort") else ""))
    for r in report["results"]:
        rules = r["rules"]
        line = f"{'PASS' if rules['passed'] else 'FAIL'}  {r['id']:<26} rules {rules['reported']}/{rules['expected']}"
        if rules["missed"]:
            line += f"  missed {', '.join(rules['missed'])}"
        if rules["unexpected"]:
            line += f"  unexpected {', '.join(rules['unexpected'])}"
        lines.append(line)
        m = r.get("model")
        if m:
            if m["status"] != "assessed":
                lines.append(f"FAIL  {'':<26} model did not run: {m.get('reason')}")
                continue
            cost = (m.get("usage") or {}).get("cost_usd")
            line = (f"{'PASS' if m['passed'] else 'FAIL'}  {'':<26} model {m['findings']} kept, "
                    f"{m['discarded']} discarded, {m['not_assessed']} left open"
                    + (f", ${cost:.3f}" if cost is not None else ""))
            for key, word in (("missed", "missed"), ("false_alarms", "false alarm"), ("contradicted", "contradicts itself"),
                              ("needless_notes", "note that nothing is wrong")):
                if m[key]:
                    line += f"  {word}: {'; '.join(str(x) for x in m[key])}"
            if m["never_broken"]:
                line += "  must never report: " + "; ".join(f"{b['id']} ({b['finding']})" for b in m["never_broken"])
            if m.get("stable") is False:
                line += "  (result changed between repeats)"
            lines.append(line)
            lines.extend(f"      {title}" for title in m["titles"])

    s = report["summary"]
    lines.append("")
    lines.append(f"Rules: {s['rules']['cases_passed']} of {s['rules']['cases']} cases pass "
                 f"({s['rules']['missed']} missed, {s['rules']['unexpected']} unexpected)")
    if s.get("model"):
        m = s["model"]
        usage = m.get("usage") or {}
        cost = usage.get("cost_usd")
        lines.append(
            f"Model: {m['cases_passed']} of {m['cases']} cases pass; {m['findings']} findings kept, "
            f"{m['discarded']} discarded"
            + (f" ({m['grounded_rate']:.0%} survived checking)" if m.get("grounded_rate") is not None else "")
            + f"; {usage.get('input_tokens', 0):,} tokens in, {usage.get('output_tokens', 0):,} out"
            + (f", ${cost:.3f}" if cost is not None else ", cost unknown")
            + (f", {usage['seconds']:.0f} s" if usage.get("seconds") is not None else "")
        )
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="also run the model pass (spends on the model account)")
    parser.add_argument("--plan", help="MODEL_PLAN to try, as JSON, in place of the configured one")
    parser.add_argument("--label", default=None, help="name of the saved result (default: rules or live)")
    parser.add_argument("--case", action="append", help="run only this case id (repeatable)")
    parser.add_argument("--repeat", type=int, default=1, help="model passes per case, to see how stable the answer is")
    parser.add_argument("--org", help="organization id whose knowledge base is searched (default: the largest)")
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"), help="say what changed between two saved results")
    parser.add_argument("--write-baseline", action="store_true", help="save the rule results as the expected baseline")
    args = parser.parse_args(argv)

    if args.compare:
        before, after = (json.loads(Path(p).read_text(encoding="utf-8")) for p in args.compare)
        changes = compare(before, after)
        print("\n".join(changes) if changes else "No case changed.")
        return 1 if any(line.startswith("WORSE") for line in changes) else 0

    label = args.label or ("live" if args.live else "rules")
    try:
        report = asyncio.run(run(only=args.case, live=args.live, plan=args.plan, org=args.org,
                                 repeat=args.repeat, label=label))
    except ValueError as e:   # a mistyped plan or case id
        print(e)
        return 2
    print(render(report))

    RESULTS_DIR.mkdir(exist_ok=True)
    saved = RESULTS_DIR / f"{label}.json"
    saved.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nSaved to evals/results/{saved.name}")
    if args.write_baseline:
        BASELINE.write_text(json.dumps(rules_snapshot(report), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("Baseline written to evals/baseline.json")

    summary = report["summary"]
    failed = summary["rules"]["cases_passed"] < summary["rules"]["cases"]
    if summary.get("model"):
        failed = failed or summary["model"]["cases_passed"] < summary["model"]["cases"]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
