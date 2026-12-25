"""The drawing view: where the plan is, what is where on it, and pins for findings."""
import pytest

from app.grounding import dxf_view as view


INDEX = {
    "texts": [
        {"text": "lungime de evacuare = 21 m", "at": [0.2, 0.3]},
        {"text": "ei 90-c", "at": [0.5, 0.5]},
        {"text": "rei 90", "at": [0.6, 0.6]},
        {"text": "scara metalica de serviciu (nu constituie cale de evacuare)", "at": [0.7, 0.2]},
    ],
    "doors": [{"tag": "Ui4", "at": [0.1, 0.1]}, {"tag": "Ui4", "at": [0.4, 0.1]}, {"tag": "Ui2", "at": [0.9, 0.9]}],
    "windows": [{"tag": "F2", "at": [0.3, 0.9]}],
    "stairs": [{"name": "Stair_1", "at": [0.8, 0.8]}],
}


def test_main_cluster_drops_what_lies_far_from_the_plan():
    values = [(float(v), i) for i, v in enumerate([1, 2, 3, 4, 5, 6, 7, 8, 9000, 9001])]
    assert sorted(view._largest_cluster(values)) == list(range(8))
    # Nothing far away: everything stays.
    assert len(view._largest_cluster([(float(v), v) for v in range(20)])) == 20


def test_positions_are_fractions_from_the_top_left():
    window = (0.0, 0.0, 200.0, 100.0)
    assert view.to_image(window, 0, 100) == [0.0, 0.0]
    assert view.to_image(window, 200, 0) == [1.0, 1.0]
    assert view.to_image(window, 50, 75) == [0.25, 0.25]
    assert view.to_image(window, 500, 50) is None


def test_an_annotation_is_found_by_its_text():
    points, more = view.place([{"text": "Lungime de evacuare = 21 m"}], INDEX)
    assert points == [[0.2, 0.3]] and more == 0
    # A note the parser cut short still finds the full text on the plan.
    points, _ = view.place([{"text": "Scară metalică de serviciu (nu constituie"}], INDEX)
    assert points == [[0.7, 0.2]]
    assert view.place([{"text": "nothing like this"}], INDEX) == ([], 0)


def test_a_label_inside_longer_texts_matches_whole_words_only():
    points, _ = view.place([{"text": "EI 90", "contains": True}], INDEX)
    assert points == [[0.5, 0.5]]          # "ei 90-c", but not "rei 90"


def test_doors_windows_and_stairs_are_found_by_tag():
    assert view.place([{"door": "ui4"}], INDEX)[0] == [[0.1, 0.1], [0.4, 0.1]]
    assert view.place([{"window": "F2"}], INDEX)[0] == [[0.3, 0.9]]
    assert view.place([{"stairs": True}], INDEX)[0] == [[0.8, 0.8]]
    assert view.place([{"door": "ZZ9"}], INDEX) == ([], 0)


def test_pins_for_one_finding_are_capped():
    index = {"texts": [{"text": "ei 60", "at": [i / 100, 0.5]} for i in range(30)]}
    points, more = view.place([{"text": "EI 60"}], index)
    assert len(points) == view.MAX_POINTS and more == 30 - view.MAX_POINTS


def test_a_model_finding_points_at_the_facts_it_cites():
    evidence = {"facts": [
        {"text": "Door Ui4: width 1.00 m as tagged on the plan", "file": "A.05 PLAN.dwg", "marks": [{"door": "Ui4"}]},
        {"text": "Lungime de evacuare = 21 m", "file": "A.05 PLAN.dxf"},
        {"text": "On another sheet", "file": "A.06 SECTION.dxf"},
    ]}
    # The DWG and the DXF of one drawing count as the same drawing.
    assert view.marks_of(evidence, "a.05 plan") == [{"door": "Ui4"}, {"text": "Lungime de evacuare = 21 m"}]
    assert view.marks_of(evidence, "a.06 section") == [{"text": "On another sheet"}]


def test_a_rule_finding_counts_for_the_drawing_it_names():
    known = ["a.05 plan", "a.06 section"]
    named = {"location": "A.05 PLAN.dxf", "marks": [{"door": "Ui2"}]}
    assert view.marks_of(named, "a.05 plan", known) == [{"door": "Ui2"}]
    assert view.marks_of(named, "a.06 section", known) == []
    # A finding about the building as a whole is offered to every drawing.
    general = {"location": "Declared by the submitter", "marks": [{"door": "Ui2"}]}
    assert view.marks_of(general, "a.06 section", known) == [{"door": "Ui2"}]
    assert view.marks_of({"location": "A.05 PLAN.dxf"}, "a.05 plan", known) == []


def _drawing():
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for i in range(12):                                   # the plan: a 100 x 50 grid
        msp.add_line((0, i * 50 / 11), (100, i * 50 / 11))
        msp.add_line((i * 100 / 11, 0), (i * 100 / 11, 50))
    msp.add_line((90000, 90000), (90010, 90010))          # a leftover far away
    msp.add_text("Lungime de evacuare = 21 m", dxfattribs={"insert": (50, 25)})

    marker = doc.blocks.new("D Marker 1")
    marker.add_mtext("Ui4").dxf.insert = (0, 0)
    marker.add_mtext("0.90 x 2.10").dxf.insert = (0, -1)
    door = doc.blocks.new("Door 1")
    door.add_blockref("D Marker 1", (5, 0))               # the tag sits 5 units into the door block
    msp.add_blockref("Door 1", (20, 40))

    stair = doc.blocks.new("Stair_1")
    for i in range(6):
        stair.add_line((0, i), (4, i))
    msp.add_blockref("Stair_1", (80, 10))
    return doc


def test_the_window_holds_the_plan_and_not_the_leftover():
    x0, y0, x1, y1 = view.plan_window(_drawing())
    assert -5 < x0 <= 0 and 100 <= x1 < 105
    assert -5 < y0 <= 0 and 50 <= y1 < 55


def test_things_are_located_through_nested_blocks():
    doc = _drawing()
    window = view.plan_window(doc)
    index = view.locate(doc, window)
    assert {"text": "lungime de evacuare = 21 m", "at": view.to_image(window, 50, 25)} in index["texts"]
    assert index["doors"] == [{"tag": "Ui4", "at": view.to_image(window, 25, 40)}]
    assert index["stairs"] == [{"name": "Stair_1", "at": view.to_image(window, 82, 12.5)}]


def test_the_plan_is_drawn_as_svg():
    built = view.build_view(_drawing())
    assert built["svg"].lstrip().startswith("<?xml") and "<svg" in built["svg"]
    assert 1.8 < built["aspect"] < 2.2
    assert built["index"]["doors"][0]["tag"] == "Ui4"


def test_a_drawing_in_both_formats_is_drawn_from_its_dxf(monkeypatch):
    drawing_view = pytest.importorskip("app.services.drawing_view")
    from types import SimpleNamespace as F

    files = [F(filename="A.05 PLAN.dwg"), F(filename="A.05 PLAN.dxf"), F(filename="A.06 SECTION.dwg"), F(filename="notes.pdf")]

    monkeypatch.setattr(drawing_view.dwg_convert, "available", lambda: True)
    assert [f.filename for f in drawing_view.pick_drawings(files)] == ["A.05 PLAN.dxf", "A.06 SECTION.dwg"]

    # Without the converter a DWG cannot be drawn.
    monkeypatch.setattr(drawing_view.dwg_convert, "available", lambda: False)
    assert [f.filename for f in drawing_view.pick_drawings(files)] == ["A.05 PLAN.dxf"]


def test_a_place_or_a_walk_given_in_drawing_units_is_put_on_the_image():
    index = {**INDEX, "window": [0.0, 0.0, 100.0, 50.0]}
    assert view.place([{"at": [25, 40]}], index)[0] == [[0.25, 0.2]]
    walk = {"route": [[10, 10], [50, 10], [50, 45]]}
    assert view.place([walk], index)[0] == [[0.1, 0.8]]                # pinned where the walk starts
    assert view.routes([walk, {"at": [1, 1]}], index) == [[[0.1, 0.8], [0.5, 0.8], [0.5, 0.1]]]
    # a view saved before places were known has no window: such marks are left out, not misplaced
    assert view.place([{"at": [25, 40]}, walk], INDEX) == ([], 0) and view.routes([walk], INDEX) == []
    assert view.place([{"at": [500, 500]}], index) == ([], 0)          # off the plan
