"""The accessibility rules: what the drawings say against clauses of NP 051-2012."""
import pytest

from app.core import i18n

# The analyzers live with the services, which load the storage and database clients
pytest.importorskip("app.services.accessibility_analyzer")
from app.services.accessibility_analyzer import AccessibilityAnalyzer  # noqa: E402


def plan(**measures):
    notes = measures.pop("notes", [])
    return [{"file_name": "plan.dxf", "data": {"text_annotations": {"items": [{"text": t} for t in notes]},
                                               "measures": measures}}]


def ids(files, declared=None):
    return [f["rule"]["id"] for f in AccessibilityAnalyzer().analyze({}, files, declared)["findings"]]


def test_a_plan_that_says_nothing_gets_no_accessibility_finding():
    assert ids(plan()) == [] and ids([]) == [] and ids([{"file_name": "x.dwg", "data": None}]) == []
    sound = plan(doors=[{"tag": "U1", "width_m": 0.9, "height_m": 2.1}], stairs=[{"flight_width_m": 1.25, "tread_depth_m": 0.3}],
                 ramps=[{"slope_pct": 8.0, "text": "Rampa p=8%"}], notes=["Grup sanitar", "GS persoane cu dizabilitati"])
    assert ids(sound) == []


def test_doors_under_80_cm_wide_or_2_m_high():
    files = plan(doors=[{"tag": "U1", "width_m": 0.9, "height_m": 2.1}, {"tag": "U3", "width_m": 0.75, "height_m": 2.1},
                        {"tag": "U2", "width_m": 0.7, "height_m": 1.95}, {"tag": "U9", "width_m": None, "height_m": None}])
    narrow, low = AccessibilityAnalyzer().analyze({}, files)["findings"]
    assert narrow["rule"]["id"] == "RO-ACC-100" and "U2 (0.70 m), U3 (0.75 m)" in narrow["title"]
    assert narrow["rule"]["citation"]["clause"] == "V.4.1. (1)" and narrow["marks"] == [{"text": "U2"}, {"text": "U3"}]
    assert low["rule"]["id"] == "RO-ACC-101" and "U2 (1.95 m)" in low["title"] and "U3" not in low["title"]
    assert ids(plan(doors=[{"tag": "U1", "width_m": 0.8, "height_m": 2.0}])) == []          # at the limit is fine


def test_one_stair_wide_enough_is_enough_and_a_dwelling_may_have_one_metre():
    narrow = [{"flight_width_m": 1.0, "tread_depth_m": 0.28}, {"flight_width_m": 1.1}]
    (finding,) = AccessibilityAnalyzer().analyze({}, plan(stairs=narrow))["findings"]
    assert finding["rule"]["id"] == "RO-ACC-120" and "1.10 m" in finding["description"] and "1.20 m" in finding["title"]
    assert ids(plan(stairs=narrow + [{"flight_width_m": 1.2}])) == []
    assert ids(plan(stairs=narrow), {"building_use": "Locuință unifamilială"}) == []
    assert ids(plan(stairs=[{"flight_width_m": 0.95}], building_data=[{"label": "Destinația", "value": "bloc de locuinte"}])) == ["RO-ACC-120"]
    assert ids(plan(stairs=[{"flight_width_m": 1.3, "tread_depth_m": 0.36}])) == ["RO-ACC-121"]


def test_a_ramp_over_8_percent_warns_and_over_15_is_never_allowed():
    files = plan(ramps=[{"slope_pct": 6.0, "text": "Rampa p=6%"}, {"slope_pct": 12.0, "text": "Rampa acces p=12%"},
                        {"slope_pct": 18.0, "text": "Rampa p=18%"}])
    warn, never = AccessibilityAnalyzer().analyze({}, files)["findings"]
    assert (warn["rule"]["id"], warn["severity"]) == ("RO-ACC-140", "warning") and "12%" in warn["title"]
    assert (never["rule"]["id"], never["severity"]) == ("RO-ACC-141", "critical") and never["marks"] == [{"text": "Rampa p=18%"}]


def test_a_corridor_is_measured_only_when_named_one_and_drawn_as_a_rectangle():
    rooms = [{"name": "Coridor", "size_m": [12.0, 1.0], "at": [1, 2]}, {"name": "Culoar acces", "size_m": [5.0, 1.15], "at": [3, 4]},
             {"name": "Coridor 2", "size_m": [8.0, 1.2]}, {"name": "Coridor L"}, {"name": "Depozit", "size_m": [3.0, 0.9]}]
    files = plan(geometry={"rooms": rooms}, notes=["GS persoane cu handicap"])
    (finding,) = AccessibilityAnalyzer().analyze({}, files)["findings"]
    assert finding["rule"]["id"] == "RO-ACC-130" and "Coridor (1.00 m), Culoar acces (1.15 m)" in finding["title"]
    assert finding["marks"] == [{"at": [1, 2]}, {"at": [3, 4]}]
    assert ids(files, {"building_use": "locuinta"}) == []


def test_toilets_with_none_adapted_in_a_building_that_is_not_a_dwelling():
    files = plan(notes=["Grup sanitar F", "GS B", "Birou"], geometry={"rooms": [{"name": "WC"}]})
    (finding,) = AccessibilityAnalyzer().analyze({}, files)["findings"]
    assert finding["rule"]["id"] == "RO-ACC-150" and "3 toilet" in finding["description"]
    assert ids(plan(notes=["Grup sanitar F", "Grup sanitar persoane cu dizabilități"])) == []
    assert ids(plan(notes=["WC", "Baie"]), {"building_use": "apartamente"}) == []
    assert ids(plan(notes=["Birou", "Sala de sedinte"])) == []                     # no toilet on this plan: nothing to say
    two = plan(notes=["WC"]) + plan(notes=["GS PMR"])                                 # the adapted one is on another drawing
    assert ids(two) == []


def test_findings_are_written_in_romanian_too():
    files = plan(stairs=[{"flight_width_m": 1.0}], doors=[{"tag": "U2", "width_m": 0.7, "height_m": 2.1}])
    with i18n.use("ro"):
        door, stair = AccessibilityAnalyzer().analyze({}, files)["findings"]
    assert door["title"] == "Uși mai înguste de 0.80 m: U2 (0.70 m)"
    assert "clădirea nu este de locuit" in stair["description"] and "{" not in stair["description"]


def test_ramp_notes_and_rectangular_rooms_are_read_from_a_drawing():
    ezdxf = pytest.importorskip("ezdxf")
    from app.grounding.dxf_geometry import box_of, read_geometry
    from app.grounding.dxf_measures import read_ramps

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    for text in ("Rampa acces p = 12%", "Rampă persoane, pantă 6,5 %", "Rampa auto garaj p=16%", "panta 8% rampa exterioara",
                 "Panta acoperis 30%", "Birou 12%"):
        msp.add_mtext(text)
    assert sorted(r["slope_pct"] for r in read_ramps(doc)) == [6.5, 8.0, 12.0]

    assert box_of([(0, 0), (12, 0), (12, 1), (0, 1)]) == (12, 1)
    long, short = box_of([(0, 0), (3, 4), (2.2, 4.6), (-0.8, 0.6)])            # a rectangle 5 x 1, turned
    assert round(long, 3) == 5 and round(short, 3) == 1
    assert box_of([(0, 0), (4, 0), (4, 2), (2, 2), (2, 4), (0, 4)]) is None     # an L is not a rectangle
    msp.add_lwpolyline([(0, 0), (12000, 0), (12000, 1000), (0, 1000)], close=True, dxfattribs={"layer": "A-AREA"})
    msp.add_mtext("Coridor", dxfattribs={"insert": (6000, 500)})
    (room,) = read_geometry(doc)["rooms"]
    assert room["name"] == "Coridor" and room["size_m"] == [12.0, 1.0]
