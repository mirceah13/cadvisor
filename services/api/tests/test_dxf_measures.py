"""Sizes read from a drawing's tags and geometry, on small drawings built in memory."""
import pytest

ezdxf = pytest.importorskip("ezdxf")

from app.grounding.dxf_measures import (  # noqa: E402
    read_measures, read_openings, read_stairs, read_table, read_travel_distances,
)
from app.grounding.evidence import build_evidence  # noqa: E402
from app.grounding.findings import numeric_check  # noqa: E402


def drawing(units=4):
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = units
    return doc


def door_marker(doc, name, tag, size):
    block = doc.blocks.new(name)
    block.add_mtext(tag)
    block.add_mtext(size)
    return block


def test_door_tags_inside_wall_blocks_are_read_and_counted():
    doc = drawing()
    door_marker(doc, "D Marker 25_1", "Ui4", "1.00^  x 2.10^ ")
    door_marker(doc, "D Marker 25_2", "Ui2", "0,90 x 2,10")
    wall = doc.blocks.new("Wall_1_1")
    wall.add_blockref("D Marker 25_1", (0, 0))
    wall.add_blockref("D Marker 25_1", (5000, 0))
    wall.add_blockref("D Marker 25_2", (9000, 0))
    doc.modelspace().add_blockref("Wall_1_1", (0, 0))

    doors = {d["tag"]: d for d in read_openings(doc)["doors"]}
    assert doors["Ui4"] == {"tag": "Ui4", "width_m": 1.0, "height_m": 2.1, "count": 2}
    assert doors["Ui2"]["width_m"] == 0.9 and doors["Ui2"]["count"] == 1


def test_a_tag_without_a_size_is_not_a_door():
    doc = drawing()
    block = doc.blocks.new("D Marker 25_1")
    block.add_mtext("Ui4")
    doc.modelspace().add_blockref("D Marker 25_1", (0, 0))
    assert read_openings(doc)["doors"] == []


def test_window_tag_with_stacked_sizes_and_sill():
    doc = drawing()
    block = doc.blocks.new("W Marker 25_1")
    for text in ("F9", "1.80^ ", "2.10^ ", "hp 0.90^ "):
        block.add_mtext(text)
    doc.modelspace().add_blockref("W Marker 25_1", (0, 0))
    assert read_openings(doc)["windows"] == [{"tag": "F9", "sizes_m": [1.8, 2.1], "sill_m": 0.9, "count": 1}]


def stair(doc, name="Stair_1_1", width=1200, going=280, treads=10):
    block = doc.blocks.new(name)
    for i in range(treads):
        block.add_line((i * going, 0), (i * going, width))            # tread line
        block.add_line((i * going, 0), ((i + 1) * going, 0))          # stringer edge
    block.add_line((0, 0), (treads * going, width))                   # an odd diagonal
    doc.modelspace().add_blockref(name, (0, 0))


def test_stair_width_and_tread_depth_come_from_the_tread_lines():
    doc = drawing(units=4)
    stair(doc)
    assert read_stairs(doc) == [
        {"name": "Stair_1_1", "flight_width_m": 1.2, "lines_measured": 10, "tread_depth_m": 0.28}
    ]


def test_stairs_are_skipped_when_units_are_not_stated():
    doc = drawing(units=0)
    stair(doc)
    assert read_stairs(doc) == []


def test_table_value_is_the_text_on_the_same_row_to_the_right():
    doc = drawing()
    msp = doc.modelspace()
    msp.add_mtext("Grad de rezistență la foc", dxfattribs={"insert": (0, 0), "char_height": 250})
    msp.add_mtext("II", dxfattribs={"insert": (15000, 56), "char_height": 250})
    msp.add_mtext("Clasa de importanta", dxfattribs={"insert": (0, 1200), "char_height": 250})
    msp.add_mtext("III", dxfattribs={"insert": (15000, 1256), "char_height": 250})
    msp.add_mtext("Risc de incendiu", dxfattribs={"insert": (0, 5000), "char_height": 250})   # no value on its row
    msp.add_mtext("something unrelated", dxfattribs={"insert": (15000, 9000), "char_height": 250})
    assert read_table(doc) == [
        {"label": "Grad de rezistenta la foc", "value": "II"},
        {"label": "Clasa de importanta", "value": "III"},
    ]


def test_measures_become_facts_a_limit_can_be_checked_against():
    doc = drawing()
    door_marker(doc, "D Marker 25_1", "Ui0", "0.80 x 2.10")
    doc.modelspace().add_blockref("D Marker 25_1", (0, 0))
    stair(doc)
    doc.modelspace().add_mtext("Grad de rezistenta la foc", dxfattribs={"insert": (0, 90000), "char_height": 250})
    doc.modelspace().add_mtext("II", dxfattribs={"insert": (15000, 90000), "char_height": 250})

    facts = build_evidence([{"file_name": "plan.dxf", "data": {"measures": read_measures(doc)}}])
    by_kind = {}
    for f in facts:
        by_kind.setdefault(f["kind"], []).append(f["text"])
    assert by_kind["building"] == ["Grad de rezistenta la foc: II"]
    assert by_kind["door"] == ["Door Ui0: width 0.80 m as tagged on the plan, height 2.10"]
    assert len(by_kind["stairs"]) == 2

    # one length with a unit per fact, so the comparison can be redone in code
    check = numeric_check(by_kind["door"], "usile au latimea libera de minimum 0,90 m")
    assert check and check["result"] == "violates" and check["measured_m"] == 0.8
    width = [t for t in by_kind["stairs"] if "flight width" in t]
    assert numeric_check(width, "latimea rampei de minimum 1,10 m")["result"] == "meets"


def test_a_noted_escape_length_is_read_and_a_bare_number_is_not():
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for i, text in enumerate(["Lungime de evacuare = 23 m", "Lungimea maximă de evacuare: 18,5 m",
                              "Distanta de evacuare 4500 mm", "Hol evacuare", "23 m", "Lungime de evacuare"]):
        msp.add_mtext(text, dxfattribs={"insert": (0, i * 500), "char_height": 200})
    assert [(n["value_m"], n["text"]) for n in read_travel_distances(doc)] == [
        (23.0, "Lungime de evacuare = 23 m"), (18.5, "Lungimea maxima de evacuare: 18,5 m"),  # read without diacritics
        (4.5, "Distanta de evacuare 4500 mm")]
    assert read_measures(doc)["travel_distances"][0]["value_m"] == 23.0
