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
    failed = [f"{r['id']}: missed {r['rules']['missed']}, unexpected {r['rules']['unexpected']}"
              for r in report["results"] if not r["rules"]["passed"]]
    assert not failed, failed
    baseline = json.loads(runner.BASELINE.read_text(encoding="utf-8"))
    assert runner.rules_snapshot(report) == baseline, "run `python -m evals --write-baseline` and commit the result"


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
