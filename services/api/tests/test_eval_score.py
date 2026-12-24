"""Scoring of the evaluation set."""
from app.grounding.eval_score import compare, matches, score_model, score_rules, summarise


def finding(title="Door too narrow", severity="critical", fact="Door U2: width 0.70 m", quote="80 cm pentru o unitate de trecere", **extra):
    return {"title": title, "description": "…", "severity": severity, "facts": [{"text": fact}],
            "citation": {"quote": quote}, "verified": "citation", "numeric_check": None, **extra}


def test_rules_are_compared_as_a_list_with_repeats():
    assert score_rules(["A", "B"], ["B", "A"])["passed"]
    twice = score_rules(["A"], ["A", "A", "C"])
    assert twice["unexpected"] == ["A", "C"] and twice["missed"] == [] and not twice["passed"]
    assert score_rules(["A", "B"], ["A"])["missed"] == ["B"]


def test_a_matcher_needs_every_key_it_gives_to_fit():
    f = finding(quote="Înălţimea liberă … minimum 2,10 m")
    assert matches({"fact": "door u2"}, f)
    assert matches({"fact": "Door U2", "quote": "inaltimea libera"}, f)      # case and diacritics do not matter
    assert not matches({"fact": "Door U2", "quote": "80 cm"}, f)
    assert matches({"severity": ["critical", "warning"]}, f) and not matches({"severity": "info"}, f)
    assert not matches({}, f)                                                 # an empty matcher fits nothing


def test_model_pass_is_held_to_expectations():
    coverage = {"status": "assessed", "model": "m", "discarded": [{"title": "x", "reason": "y"}],
                "usage": {"calls": 1, "input_tokens": 10, "output_tokens": 5, "cost_usd": 0.01}}
    kept = [finding()]
    ok = score_model({"expect": [{"id": "narrow", "fact": "Door U2", "quote": "80 cm"}]}, kept, coverage)
    assert ok["passed"] and ok["grounded_rate"] == 0.5 and ok["findings"] == 1 and ok["discarded"] == 1

    assert score_model({"expect": [{"id": "stairs", "fact": "Stair"}]}, kept, coverage)["missed"] == ["stairs"]
    repeated = score_model({"never": [{"id": "repeats-110", "fact": "Door U2", "quote": "80 cm"}]}, kept, coverage)
    assert repeated["never_broken"] == [{"id": "repeats-110", "finding": "Door too narrow"}] and not repeated["passed"]
    alarm = score_model({"max_critical": 0}, kept, coverage)
    assert alarm["false_alarms"] == ["Door too narrow"] and not alarm["passed"]
    assert score_model({"max_critical": 0}, [finding(severity="warning")], coverage)["passed"]


def test_a_finding_whose_own_numbers_meet_the_limit_counts_against_the_model():
    f = finding(severity="warning", numeric_check={"result": "meets"}, verified="numbers")
    scored = score_model({}, [f], {"status": "assessed"})
    assert scored["contradicted"] == ["Door too narrow"] and not scored["passed"]
    assert score_model({}, [finding(numeric_check={"result": "violates"})], {"status": "assessed"})["passed"]


def test_a_model_pass_that_did_not_run_never_passes():
    scored = score_model({}, [], {"status": "failed", "reason": "no credit"})
    assert not scored["passed"] and scored["reason"] == "no credit" and scored["grounded_rate"] is None


def report(rules_passed=True, model_passed=True, kept=2, discarded=0, cost=0.02):
    model = score_model({}, [finding(severity="info")] * kept,
                        {"status": "assessed" if model_passed else "failed",
                         "discarded": [{"title": "t", "reason": "r"}] * discarded,
                         "usage": {"calls": 1, "input_tokens": 100, "output_tokens": 10, "cost_usd": cost}})
    results = [{"id": "case", "rules": score_rules(["A"], ["A"] if rules_passed else []), "model": model}]
    return {"results": results, "summary": summarise(results)}


def test_summary_and_comparison():
    before, after = report(), report(rules_passed=False, kept=1, discarded=1, cost=0.05)
    assert before["summary"]["rules"] == {"cases_passed": 1, "cases": 1, "expected": 1, "missed": 0, "unexpected": 0}
    assert after["summary"]["model"]["grounded_rate"] == 0.5 and after["summary"]["model"]["usage"]["cost_usd"] == 0.05
    changes = compare(before, after)
    assert changes[0] == "WORSE  case: rules passed before, fails now"
    assert any("survived checking: 1.0 -> 0.5" in c and c.startswith("WORSE") for c in changes)
    assert any("cost of the run: $0.020 -> $0.050" in c for c in changes)
    assert compare(before, before) == []


def test_a_note_that_nothing_is_wrong_fails_a_case_that_allows_none():
    note = finding(title="Exit count matches the minimum", severity="info")
    scored = score_model({"max_info": 0}, [note], {"status": "assessed"})
    assert scored["info_notes"] == 1 and scored["needless_notes"] == ["Exit count matches the minimum"]
    assert not scored["passed"]
    assert score_model({}, [note], {"status": "assessed"})["passed"]     # counted, but not held against the case
