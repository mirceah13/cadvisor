"""A revised submission against the review before it: what was resolved, what stands, what is new."""
from app.grounding.revision import classify, files, summary


def rule(rule_id, drawing, status="pending", **more):
    return {"id": f"{rule_id}-{drawing}-{status}", "severity": "warning", "status": status,
            "evidence": {"rule": {"id": rule_id}, "location": f"{drawing} · A-WALL", "title": rule_id}, **more}


def inputs(**shas):
    return {"files": [{"name": name.replace("_", "."), "sha256": sha} for name, sha in shas.items()]}


def test_a_drawing_is_unchanged_revised_added_or_removed():
    before = inputs(plan_dxf="a", section_dxf="b", old_dxf="c")
    after = inputs(plan_dxf="a", section_dxf="B2", site_dxf="d")
    assert files(before, after) == [
        {"name": "old.dxf", "change": "removed", "was": None},
        {"name": "plan.dxf", "change": "unchanged", "was": None},
        {"name": "section.dxf", "change": "revised", "was": None},
        {"name": "site.dxf", "change": "added", "was": None},
    ]


def test_a_revision_under_a_new_name_is_still_the_drawing_it_replaces():
    before, after = inputs(plan_dxf="a"), {"files": [{"name": "plan rev B.dxf", "sha256": "b"}]}
    renamed = {"plan rev B.dxf": "plan.dxf"}
    assert files(before, after, renamed) == [{"name": "plan rev B.dxf", "change": "revised", "was": "plan.dxf"}]
    result = classify([rule("RO-FIRE-110", "plan.dxf", "accepted")], [rule("RO-FIRE-110", "plan rev B.dxf")],
                      before, after, renamed)
    assert len(result["matched"]) == 1 and result["new"] == [] and result["resolved"] == []
    # without the link, the same finding would look both resolved and new
    unlinked = classify([rule("RO-FIRE-110", "plan.dxf", "accepted")], [rule("RO-FIRE-110", "plan rev B.dxf")], before, after)
    assert len(unlinked["new"]) == 1 and len(unlinked["resolved"]) == 1


def test_a_decision_stands_only_on_a_drawing_that_has_not_changed():
    before = inputs(plan_dxf="a", section_dxf="b")
    after = inputs(plan_dxf="a", section_dxf="B2")
    earlier = [rule("R1", "plan.dxf", "accepted"), rule("R2", "plan.dxf", "rejected"), rule("R3", "plan.dxf", "pending"),
               rule("R4", "plan.dxf", "needs_info"), rule("R5", "section.dxf", "accepted"), rule("R6", "section.dxf", "rejected")]
    later = [rule(f"R{n}", "plan.dxf") for n in (1, 2, 3, 4)] + [rule("R5", "section.dxf"), rule("R6", "section.dxf")]
    result = classify(earlier, later, before, after)
    carried = {m["earlier"]["evidence"]["rule"]["id"]: m["carry"] for m in result["matched"]}
    assert carried == {"R1": True, "R2": True, "R3": False, "R4": False, "R5": False, "R6": False}
    assert summary(result) == {"resolved": 0, "resolved_confirmed": 0, "still_open": 2, "new": 0, "carried": 2,
                               "dismissed_again": 2}


def test_what_is_no_longer_reported_is_resolved_unless_it_had_been_dismissed():
    before, after = inputs(plan_dxf="a"), inputs(plan_dxf="b")
    earlier = [rule("R1", "plan.dxf", "accepted"), rule("R2", "plan.dxf", "rejected"), rule("R3", "plan.dxf", "needs_info")]
    result = classify(earlier, [rule("R9", "plan.dxf")], before, after)
    assert [f["evidence"]["rule"]["id"] for f in result["resolved"]] == ["R1", "R3"]
    assert [f["evidence"]["rule"]["id"] for f in result["new"]] == ["R9"]
    assert summary(result)["resolved_confirmed"] == 1


def test_a_finding_about_the_whole_building_rests_on_every_drawing():
    whole = lambda status="pending": {"id": status, "severity": "info", "status": status,          # noqa: E731
                                      "evidence": {"rule": {"id": "R7"}, "location": "Floor plans", "title": "R7"}}
    same = classify([whole("rejected")], [whole()], inputs(plan_dxf="a"), inputs(plan_dxf="a"))
    assert same["matched"][0]["carry"] is True
    revised = classify([whole("rejected")], [whole()], inputs(plan_dxf="a"), inputs(plan_dxf="b"))
    assert revised["matched"][0]["carry"] is False and revised["matched"][0]["drawing_changed"] is True


def test_nothing_is_carried_when_a_run_did_not_record_what_it_was_given():
    result = classify([rule("R1", "plan.dxf", "accepted")], [rule("R1", "plan.dxf")], None, inputs(plan_dxf="a"))
    assert result["matched"][0]["carry"] is False


def test_two_findings_of_one_rule_on_one_drawing_are_matched_in_order():
    before = after = inputs(plan_dxf="a")
    earlier = [rule("R1", "plan.dxf", "accepted"), rule("R1", "plan.dxf", "rejected")]
    result = classify(earlier, [rule("R1", "plan.dxf"), rule("R1", "plan.dxf"), rule("R1", "plan.dxf")], before, after)
    assert [m["earlier"]["status"] for m in result["matched"]] == ["accepted", "rejected"] and len(result["new"]) == 1


def test_the_run_comparison_follows_a_revision_under_a_new_name():
    from app.grounding.run_compare import compare
    before = {"files": [{"name": "plan.dxf", "sha256": "a"}]}
    after = {"files": [{"name": "plan rev B.dxf", "sha256": "b"}]}
    result = compare([rule("R1", "plan.dxf"), rule("R2", "plan.dxf")], [rule("R1", "plan rev B.dxf"), rule("R3", "plan rev B.dxf")],
                     before, after, {"plan rev B.dxf": "plan.dxf"})
    assert result["same"] == 1 and result["input_changes"] == ["plan.dxf was replaced between the two runs"]
    assert [f["why"] for f in result["gone"]] == ["plan.dxf was replaced by its revision, plan rev B.dxf."]
    assert [f["why"] for f in result["new"]] == ["plan rev B.dxf is a revision of plan.dxf."]
