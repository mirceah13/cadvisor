"""Matching the findings of two runs and saying why they differ."""
from app.grounding.run_compare import MODEL_SAW_OTHER, MODEL_VARIES, UNNUMBERED, compare, drawing, key
from app.grounding.run_record import inputs


def rule(rule_id, file="plan.dwg", severity="warning", title=None):
    return {"id": f"{rule_id}-{file}", "severity": severity,
            "evidence": {"rule": {"id": rule_id}, "title": title or f"Rule {rule_id}", "location": file}}


def model(title, facts, file="plan.dwg", severity="info"):
    return {"id": title, "severity": severity,
            "evidence": {"method": "model_grounded", "title": title, "location": f"{file} · layer A-TEXT",
                         "facts": [{"id": f"E{i}", "text": t} for i, t in enumerate(facts)]}}


def given(files=("plan.dwg",), declared=None, version="1.0.0"):
    return inputs(files=[{"id": n, "name": n, "sha256": n} for n in files], declared=declared or {},
                  rulebooks=[{"id": "p118", "version": version}], regulations=[], prompt="p")


def test_a_rule_finding_is_the_same_whatever_its_wording():
    assert key(rule("R1", title="Old title")) == key(rule("R1", title="New title"))
    assert key(rule("R1")) != key(rule("R1", file="etaj.dwg")) != key(rule("R2"))


def test_a_model_finding_is_matched_by_the_facts_it_cites_not_its_title():
    a = model("Service stair designated as non-egress", ["scara de serviciu (nu constituie cale de evacuare)"])
    b = model("Service stair is not an evacuation route", ["Scara de serviciu (nu constituie cale de evacuare)"])
    assert key(a) == key(b)
    result = compare([a], [b], given(), given())
    assert result["same"] == 1 and not result["new"] and not result["gone"]
    assert result["summary"] == "The same findings as the earlier run."


def test_a_model_finding_that_comes_and_goes_on_the_same_input_is_put_down_to_the_model():
    stair = model("Service stair is not an evacuation route", ["scara de serviciu"])
    result = compare([rule("R1"), stair], [rule("R1")], given(), given())
    assert [f["title"] for f in result["gone"]] == ["Service stair is not an evacuation route"]
    assert result["gone"][0]["why"] == MODEL_VARIES and result["gone"][0]["source"] == "model"
    assert result["summary"] == "1 no longer reported; 1 unchanged."
    assert compare([rule("R1")], [rule("R1"), stair], given(), given())["new"][0]["why"] == MODEL_VARIES


def test_findings_of_a_drawing_that_was_removed_say_so():
    earlier = [rule("R1", "plan.dwg"), rule("R1", "plan.dxf"), rule("R2", "plan.dxf")]
    result = compare(earlier, [rule("R1", "plan.dwg")], given(("plan.dwg", "plan.dxf")), given(("plan.dwg",)))
    assert result["same"] == 1 and len(result["gone"]) == 2
    assert all(f["why"] == "plan.dxf was not part of this run." for f in result["gone"])
    assert result["input_changes"] == ["plan.dxf was removed between the two runs"]


def test_an_older_run_without_a_record_still_shows_which_drawings_it_read():
    earlier = [rule("R1", "plan.dwg"), rule("R1", "plan.dxf")]
    result = compare(earlier, [rule("R1", "plan.dwg")], None, given(("plan.dwg",)))
    assert result["inputs_known"] is False
    assert result["input_changes"] == ["plan.dxf was analysed in the earlier run but not in this one"]
    assert result["gone"][0]["why"] == "plan.dxf was not part of this run."


def test_changed_details_or_rule_books_are_given_as_the_cause():
    result = compare([rule("R1")], [rule("R1"), rule("R7")], given(declared={"exits_floor": 2}),
                     given(declared={"exits_floor": 1}, version="1.1.0"))
    why = result["new"][0]["why"]
    assert "building details changed" in why and "version 1.0.0 to 1.1.0" in why


def test_a_rule_finding_that_differs_on_the_same_input_points_at_the_product():
    result = compare([rule("R1")], [rule("R1"), rule("R7")], given(), given())
    assert "the way the product reads the drawing or applies this rule changed" in result["new"][0]["why"]
    unrecorded = compare([rule("R1"), rule("R9")], [rule("R1")], None, None)
    assert "did not record what it was given" in unrecorded["gone"][0]["why"]


def test_a_changed_severity_is_not_a_new_finding():
    result = compare([rule("R1", severity="info")], [rule("R1", severity="critical")], given(), given())
    assert not result["new"] and not result["gone"]
    assert [(c["from"], c["to"]) for c in result["severity_changed"]] == [("info", "critical")]
    assert result["summary"] == "1 with a different severity; 1 unchanged."


def test_two_findings_of_one_rule_on_one_drawing_are_counted_separately():
    result = compare([rule("R1"), rule("R1")], [rule("R1")], given(), given())
    assert result["same"] == 1 and len(result["gone"]) == 1


def test_the_worst_differences_come_first():
    result = compare([], [rule("R1", severity="info"), rule("R2", severity="critical")], given(), given())
    assert [f["severity"] for f in result["new"]] == ["critical", "info"]


def test_a_place_on_the_drawing_is_not_taken_for_a_file():
    assert drawing({"evidence": {"location": "plan.dwg · layer A-TEXT"}}) == "plan.dwg"
    assert drawing({"evidence": {"location": "Floor plans"}}) == ""
    assert drawing({"evidence": {}}) == ""


def test_runs_from_before_rule_numbers_say_they_cannot_be_matched():
    old = {"id": "1", "severity": "info", "evidence": {"title": "Evacuation Distance Annotated", "location": "plan.dwg"}}
    result = compare([old], [rule("R3")], None, None)
    assert result["new"][0]["why"] == UNNUMBERED and result["gone"][0]["why"] == UNNUMBERED


def test_a_model_finding_is_not_blamed_on_chance_alone_when_the_drawings_differed():
    stair = model("Service stair is not an evacuation route", ["scara de serviciu"])
    result = compare([stair, rule("R1", "plan.dxf")], [], given(("plan.dwg", "plan.dxf")), given(("plan.dwg",)))
    assert {f["title"]: f["why"] for f in result["gone"]} == {
        "Service stair is not an evacuation route": MODEL_SAW_OTHER,
        "Rule R1": "plan.dxf was not part of this run.",
    }
