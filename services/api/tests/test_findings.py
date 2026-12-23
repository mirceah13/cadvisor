import json

from app.grounding.findings import (
    build_prompt, clean_not_assessed, fit_to_budget, location_of, parse_response,
    quote_match, regulation_ids, schema_for, validate_findings,
)

EXCERPT = (
    "Art. 4.2.50. Ușile de evacuare au lățimea liberă de minimum 0,90 m. "
    "Lungimea de evacuare într-o direcție este de maximum 25 m pentru clădirile civile."
)
REGS = regulation_ids([
    {"chunk_id": "c1", "content": EXCERPT, "similarity": 0.9, "source": {"title": "P 118-1/2025"}},
    {"chunk_id": "c2", "content": "Balustradele au înălțimea de minimum 1,00 m.", "similarity": 0.7,
     "source": {"title": "NP 063"}},
])
FACTS = [
    {"id": "E1", "kind": "door", "text": "Usa 0.80 m", "file": "plan.dwg", "layer": "usi"},
    {"id": "E2", "kind": "evacuation", "text": "Lungime de evacuare = 21 m", "file": "plan.dwg", "layer": None},
]


def finding(**changes):
    base = {
        "severity": "critical",
        "title": "Evacuation door narrower than the minimum",
        "description": "The door is 0.80 m wide; the minimum is 0.90 m.",
        "evidence_ids": ["E1"],
        "regulation_id": "R1",
        "regulation_quote": "Ușile de evacuare au lățimea liberă de minimum 0,90 m",
        "recommendation": "Widen the door to at least 0.90 m.",
    }
    base.update(changes)
    return base


def reasons(discarded):
    return [d["reason"] for d in discarded]


# ---- validation ---------------------------------------------------------------

def test_a_grounded_finding_is_kept_with_its_citation_and_facts():
    kept, discarded = validate_findings([finding()], REGS, FACTS)
    assert discarded == []
    assert len(kept) == 1
    k = kept[0]
    assert k["severity"] == "critical"
    assert k["citation"]["source"] == "P 118-1/2025"
    assert k["citation"]["chunk_id"] == "c1"
    assert k["citation"]["quote_match"] == 1.0
    assert [f["id"] for f in k["facts"]] == ["E1"]
    assert 0 < k["confidence"] <= 0.75


def test_quote_without_diacritics_or_with_other_spacing_still_matches():
    kept, _ = validate_findings(
        [finding(regulation_quote="usile de evacuare  au latimea libera\nde minimum 0,90 m")], REGS, FACTS)
    assert len(kept) == 1


def test_invented_quote_is_discarded():
    kept, discarded = validate_findings(
        [finding(regulation_quote="Ușile de evacuare au lățimea liberă de minimum 1,20 m în toate cazurile")],
        REGS, FACTS)
    assert kept == []
    assert "not in the regulation it cites" in reasons(discarded)[0]


def test_quote_with_a_changed_number_is_discarded():
    # every word right, one number wrong: the most dangerous kind of misquote
    kept, discarded = validate_findings(
        [finding(regulation_quote="Ușile de evacuare au lățimea liberă de minimum 0,80 m")], REGS, FACTS)
    assert kept == [] and "not in the regulation it cites" in reasons(discarded)[0]


def test_quote_from_a_different_excerpt_is_discarded():
    kept, discarded = validate_findings(
        [finding(regulation_id="R2")], REGS, FACTS)
    assert kept == [] and "not in the regulation it cites (NP 063)" in reasons(discarded)[0]


def test_short_or_missing_quote_is_discarded():
    for quote in ("", "0,90 m"):
        kept, discarded = validate_findings([finding(regulation_quote=quote)], REGS, FACTS)
        assert kept == [] and "too short" in reasons(discarded)[0]


def test_unknown_regulation_is_discarded():
    for rid in ("R9", "", "IBC 1011.1"):
        kept, discarded = validate_findings([finding(regulation_id=rid)], REGS, FACTS)
        assert kept == [] and "Cites no regulation" in reasons(discarded)[0]


def test_finding_without_a_real_fact_is_discarded():
    for ids in ([], ["E99"], None):
        kept, discarded = validate_findings([finding(evidence_ids=ids)], REGS, FACTS)
        assert kept == [] and "no fact" in reasons(discarded)[0]


def test_unknown_fact_ids_are_ignored_when_a_real_one_is_cited():
    kept, _ = validate_findings([finding(evidence_ids=["E99", "[e1]", "E1"])], REGS, FACTS)
    assert [f["id"] for f in kept[0]["facts"]] == ["E1"]


def test_bad_severity_and_empty_text_are_discarded():
    kept, discarded = validate_findings(
        [finding(severity="catastrophic"), finding(title=" "), "not an object"], REGS, FACTS)
    assert kept == [] and len(discarded) == 3


def test_duplicates_are_collapsed():
    kept, discarded = validate_findings([finding(), finding()], REGS, FACTS)
    assert len(kept) == 1 and reasons(discarded) == ["Duplicate of another finding"]


def test_confidence_rewards_more_evidence_and_closer_excerpts():
    one, _ = validate_findings([finding()], REGS, FACTS)
    two, _ = validate_findings([finding(evidence_ids=["E1", "E2"])], REGS, FACTS)
    assert two[0]["confidence"] > one[0]["confidence"]


# ---- quote matching -----------------------------------------------------------

def test_quote_match_scores():
    assert quote_match("lățimea liberă de minimum 0,90 m", EXCERPT) == 1.0
    assert quote_match("the door shall be at least ninety centimetres", EXCERPT) < 0.85
    assert quote_match("", EXCERPT) == 0.0
    # two real passages joined with an ellipsis still count
    joined = "Ușile de evacuare au lățimea liberă de minimum 0,90 m... maximum 25 m pentru clădirile civile"
    assert quote_match(joined, EXCERPT) >= 0.85


# ---- parsing ------------------------------------------------------------------

def test_parse_well_formed_answer():
    data = parse_response(json.dumps({"findings": [finding()], "not_assessed": []}))
    assert len(data["findings"]) == 1 and data["truncated"] is False


def test_parse_rejects_prose_and_wrong_shapes():
    assert parse_response(None) is None
    assert parse_response("") is None
    assert parse_response("1. CRITICAL: the building is unsafe") is None
    assert parse_response('{"findings": "none"}') is None
    assert parse_response('["a"]') is None


def test_parse_never_invents_a_finding_from_free_text():
    # the old parser turned any reply into an "Analysis Complete" finding
    assert parse_response("Analysis complete. Everything looks compliant.") is None


def test_cut_off_answer_keeps_only_finished_items():
    whole = json.dumps({"findings": [finding(), finding(title="Second")], "not_assessed": []})
    cut = whole[: whole.index('"Second"') + 20]
    data = parse_response(cut)
    assert data["truncated"] is True
    assert [f["title"] for f in data["findings"]] == ["Evacuation door narrower than the minimum"]


def test_missing_not_assessed_defaults_to_empty():
    assert parse_response('{"findings": []}')["not_assessed"] == []


def test_clean_not_assessed():
    items = clean_not_assessed([{"topic": " Ramp slope ", "reason": "No slope is annotated"}, {"reason": "x"}, "junk"])
    assert items == [{"topic": "Ramp slope", "reason": "No slope is annotated"}]
    assert len(clean_not_assessed([{"topic": str(i)} for i in range(20)])) == 8


# ---- prompt and budget --------------------------------------------------------

def test_prompt_lists_facts_and_regulations_by_id():
    prompt = build_prompt("fire_safety", {"building": {"floors": 2, "type": "unknown"}}, REGS, FACTS)
    assert "[E1] Usa 0.80 m" in prompt and "[R1] P 118-1/2025" in prompt
    assert "floors: 2" in prompt and "unknown" not in prompt
    assert "plan.dwg" not in prompt               # file and layer are for people, not the model


def test_schema_only_allows_ids_on_offer():
    props = schema_for(REGS, FACTS)["properties"]["findings"]["items"]["properties"]
    assert props["evidence_ids"]["items"]["enum"] == ["E1", "E2"]
    assert props["evidence_ids"]["minItems"] == 1
    assert props["regulation_id"]["enum"] == ["R1", "R2"]


def test_fit_to_budget_leaves_a_small_prompt_alone():
    regs, facts = fit_to_budget(REGS, FACTS, context_window=4096, answer_tokens=1000)
    assert regs == REGS and facts == FACTS


def test_fit_to_budget_trims_least_useful_first():
    regs = regulation_ids([
        {"chunk_id": str(i), "content": "x" * 1500, "similarity": 0.9 - i / 10, "source": {"title": "T"}}
        for i in range(4)
    ])
    facts = [{"id": f"E{i}", "kind": "room", "text": "fact " * 10, "file": "f", "layer": None} for i in range(1, 61)]
    kept_regs, kept_facts = fit_to_budget(regs, facts, context_window=4096, answer_tokens=1000)
    assert 1 <= len(kept_regs) < 4
    assert kept_regs == regs[: len(kept_regs)]            # best excerpts survive
    assert kept_facts == facts[: len(kept_facts)]         # best facts survive
    assert len(kept_facts) >= 20
    size = sum(len(r["text"]) for r in kept_regs) + sum(len(f["text"]) for f in kept_facts)
    assert size <= (4096 - 1000 - 500) * 2.2


def test_location_of():
    assert location_of(FACTS) == "plan.dwg · layer usi; plan.dwg"
    assert location_of([]) is None
