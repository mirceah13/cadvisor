"""
Runs the evaluation set: every case's drawing goes through the real reader, the
real rules and, when asked, the real model pass. Nothing is saved to the database.

    python -m evals                      rules only: free, no network, a second or two
    python -m evals --live               also the model pass (spends on the model account)
    python -m evals --live --plan '{"fire_safety": {"effort": "high"}}' --label high
    python -m evals --compare evals/results/default.json evals/results/high.json
    python -m evals --language ro        the same cases, written for a Romanian reader
    python -m evals --record             also add the scores to evals/history.jsonl
    python -m evals --history            the recorded scores over time

A case's drawing is either built from a description (evals/drawings.py) or a real
file in evals/drawings/. Cases and drawings of your own that must not be shared go
in evals/private/ (cases/ and drawings/), which git ignores.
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

from app.core import i18n
from app.grounding import eval_history
from app.grounding.eval_score import compare, score_model, score_read, score_rules, score_writing, summarise

HERE = Path(__file__).resolve().parent
CASES_DIR = HERE / "cases"
RESULTS_DIR = HERE / "results"
DRAWINGS_DIR = HERE / "drawings"
PRIVATE_DIR = HERE / "private"
BASELINE = HERE / "baseline.json"
HISTORY = HERE / "history.jsonl"
CHECK = "fire_safety"


class Unreadable(Exception):
    """A case's drawing cannot be read here (the file or the DWG converter is missing)."""


def load_cases(only: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(CASES_DIR.glob("*.json"))]
    for path in sorted((PRIVATE_DIR / "cases").glob("*.json")):
        cases.append({**json.loads(path.read_text(encoding="utf-8")), "private": True})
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
    """
    Read the case's drawings with the parser an upload goes through.

    A drawing with a `file` is a real one, read from disk. A DWG is read with the
    local converter only: an evaluation never sends a drawing to the Autodesk service.
    """
    from app.services.cad_parser import DXFParser
    from evals.drawings import build

    files = []
    with tempfile.TemporaryDirectory() as folder:
        for spec in case["drawings"]:
            if not spec.get("file"):
                path = build(spec, os.path.join(folder, spec["name"]))
                data = DXFParser().parse(path)
            else:
                path = str((PRIVATE_DIR / "drawings" if case.get("private") else DRAWINGS_DIR) / spec["file"])
                if not os.path.exists(path):
                    raise Unreadable(f"the drawing {spec['file']} is not here")
                if path.lower().endswith(".dwg"):
                    data = DXFParser()._with_local_dwg_reading(path, None)
                    if not data:
                        raise Unreadable("the DWG converter (dwg2dxf) is not installed or could not read the file")
                else:
                    data = DXFParser().parse(path)
                if data.get("error"):
                    raise Unreadable(f"the drawing could not be read: {data['error']}")
            kind = "dwg" if spec["name"].lower().endswith(".dwg") else "dxf"
            files.append({"file_name": spec["name"], "file_type": kind, "data": data})
    return files


def run_rules(case: Dict[str, Any], files: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from app.services.fire_safety_analyzer import FireSafetyAnalyzer

    analysis = FireSafetyAnalyzer().analyze_fire_safety(
        submission_profile={"building": case["building"]},
        cad_files_metadata=files,
        kb_context=[],
        declared=case.get("declared"),
    )
    from app.services.accessibility_analyzer import AccessibilityAnalyzer

    access = AccessibilityAnalyzer().analyze(
        submission_profile={"building": case["building"]},
        cad_files_metadata=files,
        declared=case.get("declared"),
    )
    return analysis["findings"] + access["findings"]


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
    language, fact_text = i18n.current(), None
    if language != "en":   # the cases name facts in English
        with i18n.use("en"):
            fact_text = {f["id"]: f["text"] for f in build_evidence(files, declared=case.get("declared"))}
    return score_model(case["expect"].get("model"), result["kept"], result["coverage"],
                       language=language, fact_text=fact_text)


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
              org: Optional[str] = None, repeat: int = 1, label: str = "run",
              language: str = "en") -> Dict[str, Any]:
    cases = load_cases(only)
    engine = db = org_id = None
    language = i18n.normalise(language)
    report: Dict[str, Any] = {"label": label, "when": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                              "language": language}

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
    speaking = i18n.enter(language)
    try:
        for case in cases:
            result: Dict[str, Any] = {"id": case["id"], "title": case["title"]}
            if case.get("private"):
                result["private"] = True
            results.append(result)
            try:
                files = read_drawings(case)
            except Unreadable as e:
                result["skipped"] = str(e)
                continue
            rule_findings = run_rules(case, files)
            result["rules"] = score_rules(case["expect"]["rules"], [f["rule"]["id"] for f in rule_findings])
            if case["expect"].get("read"):
                result["read"] = score_read(case["expect"]["read"], files)
            with i18n.use("en"):
                in_english = rule_findings if language == "en" else run_rules(case, files)
            result["writing"] = score_writing(language, rule_findings, in_english)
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
    finally:
        i18n.leave(speaking)
        if db is not None:
            db.close()

    report["results"] = results
    report["summary"] = summarise(results)
    return report


def rules_snapshot(report: Dict[str, Any]) -> Dict[str, Any]:
    """
    The part of a report that never changes between two runs of the same code:
    the rule answers of the shared cases that could be read. With `only`, just those cases.
    """
    kept = [r for r in report["results"] if r.get("rules") and not r.get("private")]
    return {
        "rulebooks": report["rulebooks"],
        "results": [{"id": r["id"], "rules": r["rules"]} for r in kept],
        "summary": {"cases": len(kept), "rules": summarise(kept)["rules"]},
    }


def current_commit() -> Optional[str]:
    """The commit the code is at, when git can tell (it cannot inside the API container)."""
    import subprocess
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE, capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None if out.returncode == 0 else os.environ.get("EVAL_COMMIT")
    except (OSError, subprocess.SubprocessError):
        return os.environ.get("EVAL_COMMIT")


def history() -> List[Dict[str, Any]]:
    return eval_history.load(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []


def record(report: Dict[str, Any], note: Optional[str] = None) -> Dict[str, Any]:
    """Add a run's scores to the history. Cases of your own are left out: the history is shared."""
    shared = [r for r in report["results"] if not r.get("private")]
    line = eval_history.entry({**report, "results": shared, "summary": summarise(shared)},
                              commit=current_commit(), note=note)
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")
    return line


def render(report: Dict[str, Any]) -> str:
    lines = []
    model = report.get("model")
    if model:
        lines.append(f"Model pass: {model['model']}" + (f", {model['effort']} effort" if model.get("effort") else ""))
    if report.get("language", "en") != "en":
        lines.append(f"Language: {i18n.NAMES.get(report['language'], report['language'])}")
    for r in report["results"]:
        if r.get("skipped"):
            lines.append(f"SKIP  {r['id']:<26} {r['skipped']}")
            continue
        rules = r["rules"]
        line = f"{'PASS' if rules['passed'] else 'FAIL'}  {r['id']:<26} rules {rules['reported']}/{rules['expected']}"
        if rules["missed"]:
            line += f"  missed {', '.join(rules['missed'])}"
        if rules["unexpected"]:
            line += f"  unexpected {', '.join(rules['unexpected'])}"
        lines.append(line)
        read = r.get("read")
        if read and not read["passed"]:
            lines.append(f"FAIL  {'':<26} read from the drawing: " + "; ".join(
                f"{f['id']} is {f['got']}" + (f", expected {f['want']}" if f.get("want") else "") for f in read["failed"]))
        writing = r.get("writing")
        if writing and not writing["passed"]:
            lines.append(f"FAIL  {'':<26} wording: " + "; ".join(
                ([] if writing["same_rules"] else ["reports different rules than in English"])
                + [f"not translated: {x}" for x in writing["untranslated"]]
                + [f"value not filled in: {x}" for x in writing["unfilled"]]))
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
                              ("needless_notes", "note that nothing is wrong"),
                              ("wrong_language", "not written in the run's language")):
                if m.get(key):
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
                 f"({s['rules']['missed']} missed, {s['rules']['unexpected']} unexpected)"
                 + (f"; {s['skipped']} skipped" if s.get("skipped") else ""))
    if s.get("read"):
        read = s["read"]
        lines.append(f"Reading: {read['checks'] - read['failed']} of {read['checks']} figures read from real drawings are right")
    if s.get("writing"):
        w = s["writing"]
        wrong = w["untranslated"] + w["unfilled"] + w["cases_reporting_differently"]
        lines.append(f"Wording ({w['language']}): {w['findings']} rule findings, "
                     + ("all written in full" if not wrong else
                        f"{w['untranslated']} not translated, {w['unfilled']} with a value missing, "
                        f"{w['cases_reporting_differently']} cases reporting other rules than in English"))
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
    parser.add_argument("--language", default="en", help="language the findings are written in: en (default) or ro")
    parser.add_argument("--record", action="store_true", help="add this run's scores to evals/history.jsonl")
    parser.add_argument("--note", help="a few words kept with the recorded run")
    parser.add_argument("--history", action="store_true", help="show the recorded scores over time and stop")
    args = parser.parse_args(argv)

    if args.history:
        print(eval_history.table(history()))
        return 0

    if args.compare:
        before, after = (json.loads(Path(p).read_text(encoding="utf-8")) for p in args.compare)
        changes = compare(before, after)
        print("\n".join(changes) if changes else "No case changed.")
        return 1 if any(line.startswith("WORSE") for line in changes) else 0

    language = i18n.normalise(args.language)
    label = args.label or ("live" if args.live else "rules") + ("" if language == "en" else f"-{language}")
    try:
        report = asyncio.run(run(only=args.case, live=args.live, plan=args.plan, org=args.org,
                                 repeat=args.repeat, label=label, language=language))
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
    if args.record:
        if args.case:
            print("Not recorded: the history keeps runs of the whole set.")
        else:
            line = record(report, note=args.note)
            verdict = eval_history.change(line, history()[:-1])
            print("Recorded in evals/history.jsonl" + (f" ({verdict} than the run before)" if verdict else ""))

    summary = report["summary"]
    failed = summary["rules"]["cases_passed"] < summary["rules"]["cases"]
    failed = failed or bool((summary.get("read") or {}).get("failed"))
    writing = summary.get("writing") or {}
    failed = failed or bool(writing.get("untranslated") or writing.get("unfilled") or writing.get("cases_reporting_differently"))
    if summary.get("model"):
        failed = failed or summary["model"]["cases_passed"] < summary["model"]["cases"]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
