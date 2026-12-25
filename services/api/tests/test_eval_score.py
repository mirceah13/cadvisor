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


def test_what_was_read_from_a_drawing_is_checked_against_the_drawing():
    from app.grounding.eval_score import score_read
    files = [{"data": {"measures": {"geometry": {"rooms": [{}, {}, {}], "floor_area_m2": 139.4, "ways_out": 3},
                                    "travel_distances": [{"value_m": 21.0}], "doors": []}}}]
    good = [
        {"id": "rooms", "path": "measures.geometry.rooms", "count": True, "is": 3},
        {"id": "area", "path": "measures.geometry.floor_area_m2", "near": 139.21, "within": 1.0},
        {"id": "exits", "path": "measures.geometry.ways_out", "at_least": 1, "at_most": 4},
        {"id": "note", "path": "measures.travel_distances.0.value_m", "is": 21.0},
        {"id": "doors", "path": "measures.doors", "count": True, "is": 0},
    ]
    assert score_read(good, files) == {"checks": 5, "failed": [], "passed": True}
    bad = score_read([
        {"id": "area", "path": "measures.geometry.floor_area_m2", "near": 150, "within": 1.0},
        {"id": "exits", "path": "measures.geometry.ways_out", "at_least": 4},
        {"id": "gone", "path": "measures.geometry.nothing", "is": 1},
        {"id": "other-file", "file": 1, "path": "measures", "count": True, "is": 1},
        {"id": "not-a-number", "path": "measures.geometry.rooms", "at_least": 1},
    ], files)
    assert not bad["passed"] and [f["id"] for f in bad["failed"]] == ["area", "exits", "gone", "other-file", "not-a-number"]
    assert bad["failed"][0] == {"id": "area", "got": 139.4, "want": "150 ± 1.0"} and bad["failed"][1]["want"] == "at least 4"
    assert score_read(None, files)["passed"]


def test_rule_findings_must_be_written_in_the_language_of_the_run():
    from app.grounding.eval_score import score_writing
    def finding(rule, title, description="", recommendation=""):
        return {"rule": {"id": rule}, "title": title, "description": description, "recommendation": recommendation}
    english = [finding("R1", "Door too narrow", "Door U2 is 0.70 m wide."), finding("R2", "No legend")]
    romanian = [finding("R1", "Ușă prea îngustă", "Ușa U2 are 0,70 m."), finding("R2", "Fără legendă")]
    assert score_writing("ro", romanian, english)["passed"] and score_writing("en", english, english)["passed"]
    left = score_writing("ro", [finding("R1", "Ușă prea îngustă", "Door U2 is 0.70 m wide."), romanian[1]], english)
    assert left["untranslated"] == ["R1 description"] and not left["passed"]
    gap = score_writing("en", [finding("R1", "Door {tag} too narrow")], [finding("R1", "Door {tag} too narrow")])
    assert gap["unfilled"] == ["R1 title"] and not gap["passed"]
    other = score_writing("ro", romanian[:1], english)             # the language must not change what is reported
    assert not other["same_rules"] and not other["passed"]


def test_a_model_finding_in_the_wrong_language_fails_the_case():
    from app.grounding.eval_score import written_in
    english = "The door is narrower than the regulation asks for and it must be widened."
    romanian = "Ușa este mai îngustă decât cere normativul și trebuie lărgită pentru evacuare."
    assert written_in("en", english) and written_in("ro", romanian)
    assert not written_in("ro", english) and not written_in("en", romanian)
    assert written_in("ro", "EI 90-C") and written_in("ro", "")      # too short to tell
    kept = [{"title": "Door U2 is narrower than it must be", "description": english, "recommendation": "Widen the door.",
             "severity": "warning", "facts": [{"id": "E7", "text": "Ușa U2: lățime liberă 0,70 m"}],
             "citation": {"quote": "80 cm"}}]
    expect = {"expect": [{"id": "door", "fact": "Door U2", "quote": "80 cm"}]}
    coverage = {"status": "assessed"}
    scored = score_model(expect, kept, coverage, language="ro", fact_text={"E7": "Door U2: clear width 0.70 m"})
    assert scored["missed"] == [] and scored["wrong_language"] == ["Door U2 is narrower than it must be"] and not scored["passed"]
    assert score_model(expect, kept, coverage, language="ro")["missed"] == ["door"]     # without the English facts
    kept[0].update(title="Ușa U2 este prea îngustă", description=romanian, recommendation="Lărgește ușa.")
    assert score_model(expect, kept, coverage, language="ro", fact_text={"E7": "Door U2: clear width 0.70 m"})["passed"]
    assert summarise([{"rules": score_rules([], []), "model": scored}])["model"]["wrong_language"] == 1
