"""What a run records about its inputs, and when it counts as out of date."""
from app.grounding.run_record import inputs, outdated, prompt_version


def record(**over):
    base = dict(
        files=[{"id": 1, "name": "plan.dxf", "sha256": "aa", "size_bytes": 10}],
        declared={"exits_floor": 2},
        rulebooks=[{"id": "p118", "version": "1.0.0", "regulation": "P 118"}],
        regulations=[{"id": 7, "title": "P 118", "excerpts": 40}],
        prompt="Check the drawing.",
    )
    base.update(over)
    return inputs(**base)


def test_the_same_inputs_are_not_out_of_date_whatever_their_order():
    two = [{"id": 1, "name": "a.dxf", "sha256": "aa"}, {"id": 2, "name": "b.dxf", "sha256": "bb"}]
    assert outdated(record(files=two), record(files=two[::-1])) == []
    assert record(files=two) == record(files=two[::-1])


def test_a_run_from_before_inputs_were_recorded_is_never_called_out_of_date():
    assert outdated(None, record()) == []
    assert outdated({}, record()) == []


def test_a_replaced_an_added_and_a_removed_drawing_are_told_apart():
    now = record(files=[{"id": 3, "name": "plan.dxf", "sha256": "cc"}, {"id": 4, "name": "etaj.dxf", "sha256": "dd"}])
    assert outdated(record(), now) == ["etaj.dxf was added after this run", "plan.dxf was replaced after this run"]
    assert outdated(record(), record(files=[])) == ["plan.dxf was removed after this run"]


def test_changed_building_details_name_the_fields():
    assert outdated(record(), record(declared={"exits_floor": 3, "sprinklers": True})) == [
        "The building details changed after this run: exits_floor, sprinklers"]


def test_a_new_rule_book_version_and_new_instructions_are_reasons():
    now = record(rulebooks=[{"id": "p118", "version": "1.1.0"}], prompt="Check the drawing carefully.")
    assert outdated(record(), now) == [
        "Rule book p118 changed from version 1.0.0 to 1.1.0",
        "The model's instructions changed after this run",
    ]


def test_regulations_added_reread_and_removed_are_reasons():
    assert outdated(record(), record(regulations=[{"id": 7, "title": "P 118", "excerpts": 55}])) == [
        'The regulation "P 118" was read again after this run']
    assert outdated(record(), record(regulations=[{"id": 8, "title": "NP 051", "excerpts": 3}])) == [
        'The regulation "NP 051" was added after this run', 'The regulation "P 118" was removed after this run']


def test_the_prompt_version_follows_the_wording():
    assert prompt_version("a") == prompt_version("a") != prompt_version("b")
    assert len(prompt_version("a")) == 12
