"""The evaluation set's rule answers hold, and match the saved baseline."""
import asyncio
import json

import pytest

pytest.importorskip("ezdxf")
# The reader and the rule evaluator load the storage and database clients, which CI does not install.
pytest.importorskip("app.services.cad_parser")

from evals import runner  # noqa: E402


def test_every_case_is_well_formed():
    cases = runner.load_cases()
    assert len(cases) >= 9
    for case in cases:
        assert case["id"] and case["title"] and case["about"] and case["drawings"]
        assert isinstance(case["expect"]["rules"], list)
        for matcher in (case["expect"].get("model") or {}).get("never", []) + (case["expect"].get("model") or {}).get("expect", []):
            assert matcher["id"] and set(matcher) - {"id"}


def test_the_rules_give_the_known_answers_and_the_baseline_is_current():
    report = asyncio.run(runner.run())
    ran = [r for r in report["results"] if not r.get("skipped")]
    failed = [f"{r['id']}: missed {r['rules']['missed']}, unexpected {r['rules']['unexpected']}"
              for r in ran if not r["rules"]["passed"]]
    assert not failed, failed
    # Figures printed on the real drawings are what the reader gets from them
    assert not [(r["id"], r["read"]["failed"]) for r in ran if r.get("read") and not r["read"]["passed"]]
    # A real DWG is skipped where the converter is not installed; the rest must still match
    baseline = json.loads(runner.BASELINE.read_text(encoding="utf-8"))
    snapshot = runner.rules_snapshot(report)
    assert snapshot["rulebooks"] == baseline["rulebooks"]
    read_here = {r["id"] for r in snapshot["results"]}
    skipped = {r["id"] for r in report["results"] if r.get("skipped") and not r.get("private")}
    assert {r["id"] for r in baseline["results"]} == read_here | skipped
    assert snapshot["results"] == [r for r in baseline["results"] if r["id"] in read_here], \
        "run `python -m evals --write-baseline` and commit the result"
    if not skipped:
        assert snapshot["summary"] == baseline["summary"]


def test_a_romanian_run_reports_the_same_rules_in_romanian():
    report = asyncio.run(runner.run(language="ro"))
    english = asyncio.run(runner.run())
    assert report["language"] == "ro"
    assert [(r["id"], r.get("rules")) for r in report["results"]] == [(r["id"], r.get("rules")) for r in english["results"]]
    wrong = [(r["id"], r["writing"]) for r in report["results"] if r.get("writing") and not r["writing"]["passed"]]
    assert not wrong, wrong
    assert report["summary"]["writing"]["findings"] > 40


def test_a_real_drawing_that_is_not_here_is_skipped_not_failed(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "DRAWINGS_DIR", tmp_path)
    report = asyncio.run(runner.run(only=["real-campus-floor"]))
    assert report["results"] == [{"id": "real-campus-floor", "title": report["results"][0]["title"],
                                  "skipped": "the drawing campus-floor-1.dwg is not here"}]
    assert report["summary"]["skipped"] == 1 and runner.rules_snapshot(report)["results"] == []
    assert "SKIP  real-campus-floor" in runner.render(report)


def test_cases_of_your_own_run_but_stay_out_of_the_shared_baseline(monkeypatch, tmp_path):
    (tmp_path / "cases").mkdir()
    shared = next(c for c in runner.load_cases() if c["id"] == "no-legend")
    (tmp_path / "cases" / "p1.json").write_text(json.dumps({**shared, "id": "mine"}), encoding="utf-8")
    monkeypatch.setattr(runner, "PRIVATE_DIR", tmp_path)
    report = asyncio.run(runner.run(only=["mine", "no-legend"]))
    assert [(r["id"], r.get("private", False), r["rules"]["passed"]) for r in report["results"]] == \
        [("no-legend", False, True), ("mine", True, True)]
    assert [r["id"] for r in runner.rules_snapshot(report)["results"]] == ["no-legend"]


def test_a_recorded_run_is_a_line_in_the_history(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "HISTORY", tmp_path / "history.jsonl")
    monkeypatch.setattr(runner, "RESULTS_DIR", tmp_path)
    assert runner.history() == []
    assert runner.main(["--record", "--note", "first"]) == 0
    assert runner.main(["--record", "--case", "no-legend"]) == 0          # a part of the set is not a score
    (line,) = runner.history()
    assert line["kind"] == "rules" and line["note"] == "first" and line["rules"]["passed"] == line["rules"]["cases"]
    assert line["rulebooks"]["ro-fire-p118"] and line["writing"]["untranslated"] == 0


def test_the_model_pass_is_scored_from_the_real_code_path(monkeypatch):
    """A stand-in for the model and the search: no network, no database."""
    from app.services import analysis

    class Search:
        async def semantic_search(self, **kwargs):
            return [{"chunk_id": "c1", "content": "Lățimea este de 80 cm pentru o unitate de trecere (flux) de evacuare.",
                     "similarity": 0.8, "source": {"title": "P 118"}}]

    class Model:
        plan = {}
        def choice(self, job=None):
            from app.grounding.model_plan import Choice
            return Choice("openai", "gpt-6.2-sol", "medium")
        def limits(self, choice):
            return {"fact_limit": 150, "excerpt_limit": 20, "context_window": 200_000, "answer_tokens": 16_000}
        async def analyze_compliance(self, check_type, submission_profile, regulations, facts, already_reported=None):
            door = next(f for f in facts if f["text"].startswith("Door U2"))
            return {"success": True, "model": "gpt-6.2-sol", "provider": "openai", "effort": "medium",
                    "usage": {"calls": 1, "input_tokens": 1000, "output_tokens": 100, "cost_usd": 0.003},
                    "not_assessed": [], "truncated": False,
                    "findings": [{"title": "Door U2 is narrower than one flow unit", "severity": "critical",
                                  "description": "0.70 m against 80 cm.", "recommendation": "Widen it.",
                                  "regulation_id": regulations[0]["id"],
                                  "regulation_quote": "80 cm pentru o unitate de trecere (flux) de evacuare",
                                  "evidence_ids": [door["id"]]}]}

    engine = analysis.AnalysisEngine.__new__(analysis.AnalysisEngine)
    engine.kb_service, engine.llm_service = Search(), Model()
    case = next(c for c in runner.load_cases() if c["id"] == "narrow-low-escape-door")
    files = runner.read_drawings(case)
    scored = asyncio.run(runner.run_model(engine, "org", case, files, runner.run_rules(case, files)))
    # The stand-in repeats what rule RO-FIRE-110 reported, which the case forbids
    assert scored["status"] == "assessed" and scored["findings"] == 1
    assert [b["id"] for b in scored["never_broken"]] == ["repeats-RO-FIRE-110"] and not scored["passed"]
    assert scored["usage"]["cost_usd"] == 0.003
