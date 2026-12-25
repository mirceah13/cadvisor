import copy
import json

import pytest

from app.rules.library import (
    LOCK_FILE, check_lock, fingerprint, load_rulebooks, lock_state, read_books, rule_index, validate,
)


def test_the_shipped_rulebooks_are_valid_and_match_the_lock():
    books = read_books()
    assert books and [e for b in books for e in validate(b)] == []
    lock = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
    # A failure here means a rule was edited without a new version: bump it,
    # bump the rulebook, add a changelog entry and run scripts/rules_lock.py.
    assert check_lock(books, lock) == []


def test_a_rule_cannot_change_without_a_new_version():
    books = read_books()
    lock = lock_state(books)
    edited = copy.deepcopy(books)
    rule = edited[0]["rules"][0]
    rule["severity"] = "info" if rule["severity"] != "info" else "warning"
    errors = check_lock(edited, lock)
    assert any("changed without a new version" in e for e in errors)
    assert any("still version" in e for e in errors)

    rule["version"] += 1
    edited[0]["version"] = "9.0.0"
    assert check_lock(edited, lock) == []

    removed = copy.deepcopy(books)
    removed[0]["rules"].pop(0)
    removed[0]["version"] = "9.0.0"
    assert any("retired, not removed" in e for e in check_lock(removed, lock))

    retired = copy.deepcopy(books)
    retired[0]["rules"][0]["status"] = "retired"
    assert check_lock(retired, lock) == [] and fingerprint(retired[0]["rules"][0]) == fingerprint(books[0]["rules"][0])


def test_what_a_rulebook_may_not_contain():
    book = copy.deepcopy(next(b for b in read_books() if b["id"] == "ro-fire-p118"))
    house = next(r for r in book["rules"] if r["basis"] == "practice")
    cited = next(r for r in book["rules"] if r["basis"] == "regulation")
    house["severity"] = "critical"
    cited["citation"]["quote"] = "too short"
    book["rules"].append(dict(house, citation={"clause": "Art. 1", "quote": "x" * 30}))
    errors = validate(book)
    assert any("only a rule based on the regulation may be critical" in e for e in errors)
    assert any("names its clause and quotes it" in e for e in errors)
    assert any("must not cite a clause" in e for e in errors)
    assert any("used twice" in e for e in errors)


def test_a_finding_carries_its_rule():
    rules = rule_index("fire_safety")
    finding = rules["RO-FIRE-110"].finding(location="plan.dxf", tag="Ui2", width="0.70", minimum="0.80")
    assert finding["severity"] == "critical" and "Ui2" in finding["title"] and "0.70 m" in finding["description"]
    assert finding["references"] == ["P 118-1/2025, Art. 2.5.11.1. (1) a)"]
    book = load_rulebooks()["ro-fire-p118"]
    assert finding["rule"] == {
        "id": "RO-FIRE-110", "version": 1, "title": rules["RO-FIRE-110"].title,
        "rulebook": "ro-fire-p118", "rulebook_version": book.version, "basis": "regulation",
        "citation": {"clause": "Art. 2.5.11.1. (1) a)", "quote": "80 cm pentru o unitate de trecere (flux) de evacuare"},
        "values": {"tag": "Ui2", "width": "0.70", "minimum": "0.80"},   # kept so it can be worded in another language
    }
    house = rules["RO-FIRE-001"].finding(location="All drawings")
    assert house["references"] == [] and house["rule"]["basis"] == "practice" and house["rule"]["citation"] is None


def _analyzer(rules=None):
    # app.services loads the storage and database clients, which CI does not install.
    module = pytest.importorskip("app.services.fire_safety_analyzer")
    return module.FireSafetyAnalyzer(rules=rules)


def _plan(doors):
    return [{"file_name": "plan.dxf", "file_type": "dxf", "data": {"measures": {"doors": doors}}}]


def test_declared_escape_route_rules():
    plan = _plan([{"tag": "Ui2", "width_m": 0.70, "height_m": 2.00}, {"tag": "Ui4", "width_m": 1.00, "height_m": 2.10}])
    check = _analyzer()._check_declared_escape
    ids = lambda declared: [f["rule"]["id"] for f in check(declared, plan)]

    assert ids(None) == [] and ids({}) == []
    assert ids({"occupants_floor": 180, "exits_floor": 1}) == ["RO-FIRE-101"]
    assert ids({"occupants_floor": 100, "exits_floor": 1}) == ["RO-FIRE-101"]
    assert ids({"occupants_floor": 60, "exits_floor": 1}) == ["RO-FIRE-102"]
    assert ids({"occupants_floor": 10, "exits_floor": 1}) == []
    assert ids({"occupants_floor": 180, "exits_floor": 2}) == []
    assert ids({"occupants_floor": 180}) == []  # the number of exits is unknown, nothing is assumed
    assert ids({"escape_doors": "ui2, Ui4; X9"}) == ["RO-FIRE-110", "RO-FIRE-111", "RO-FIRE-112", "RO-FIRE-113"]
    assert ids({"escape_doors": "Ui4"}) == ["RO-FIRE-113"]  # exactly at the minimum passes; its flows are counted


def test_escape_doors_are_counted_in_flow_units():
    plan = _plan([{"tag": "U1", "width_m": 0.70, "height_m": 2.10}, {"tag": "U2", "width_m": 0.90, "height_m": 2.10},
                  {"tag": "U3", "width_m": 1.10, "height_m": 2.10, "count": 2}, {"tag": "U4", "width_m": 1.59, "height_m": 2.10},
                  {"tag": "U5", "width_m": 2.60, "height_m": 2.10}])
    found = _analyzer()._check_declared_escape({"escape_doors": "U1 U2 U3 U4 U5 U2"}, plan)
    flows = next(f for f in found if f["rule"]["id"] == "RO-FIRE-113")
    # under one unit: 0; between steps: the lower number; two doors of a kind count twice; a tag named twice, once
    assert flows["rule"]["values"]["flows"] == 0 + 1 + 2 * 2 + 2 + 5
    assert "U3 (1.10 m x 2): 4" in flows["description"] and "U4 (1.59 m): 2" in flows["description"]
    assert flows["severity"] == "info"


def test_tall_buildings_and_narrow_escape_stairs():
    check = _analyzer()._check_declared_escape
    ids = lambda declared, plan=_plan([]): [f["rule"]["id"] for f in check(declared, plan)]

    assert ids({"building_height_m": 28, "exits_floor": 1}) == []  # at the limit is not over it
    assert ids({"building_height_m": 31.5}) == ["RO-FIRE-131"]
    assert ids({"building_height_m": 31.5, "exits_floor": 2}) == ["RO-FIRE-131"]
    assert ids({"building_height_m": 31.5, "exits_floor": 1}) == ["RO-FIRE-131", "RO-FIRE-103"]
    assert ids({"building_height_m": 31.5, "exits_floor": 1, "occupants_floor": 5}) == ["RO-FIRE-131", "RO-FIRE-103"]

    stairs = lambda *widths: [{"file_name": "plan.dxf", "data": {"measures": {
        "stairs": [{"name": f"S{i}", "flight_width_m": w} for i, w in enumerate(widths)]}}}]
    assert ids({"escape_stairs": 1}, stairs(0.75)) == ["RO-FIRE-114"]
    assert ids({"escape_stairs": 1}, stairs(0.80)) == []
    assert ids({"escape_stairs": 2}, stairs(0.75, 1.20)) == ["RO-FIRE-114"]
    # one escape stair among two drawn: which one is not known, so neither is judged
    assert ids({"escape_stairs": 1}, stairs(0.75, 1.20)) == []
    assert ids({}, stairs(0.75)) == []


def _sheet(table, noted=(), **measures):
    return [{"file_name": "plan.dxf", "file_type": "dxf", "data": {
        "measures": {"building_data": [{"label": k, "value": v} for k, v in table.items()], **measures},
        "evacuation": [{"type": "travel_distance", "value": v, "unit": u, "text": f"Lungime de evacuare = {v} {u}"}
                       for v, u in noted]}}]


def test_a_noted_travel_distance_is_held_against_the_table_for_the_use():
    check = _analyzer()._check_travel_distance
    ids = lambda declared, sheet: [f["rule"]["id"] for f in check(declared, sheet)]
    offices = {"Grad de rezistență la foc": "II", "Destinația": "Clădire de birouri"}

    assert ids({}, _sheet(offices, [(40, "m")])) == []                           # within 45 m
    assert ids({}, _sheet(offices, [(46, "m")])) == ["RO-FIRE-120"]
    assert ids({"exits_floor": 2}, _sheet(offices, [(30, "m")])) == []
    assert ids({"exits_floor": 1}, _sheet(offices, [(30, "m")])) == ["RO-FIRE-120"]  # dead end: 23 m
    assert ids({"exits_floor": 1}, _sheet(offices, [(23, "m")])) == []
    assert ids({}, _sheet(offices, [(46000, "mm")])) == ["RO-FIRE-120"]
    # a note read from the drawing itself; the same note from both readers is reported once
    read = {"travel_distances": [{"value_m": 46.0, "text": "Lungime de evacuare = 46 m"}]}
    assert ids({}, _sheet(offices, travel_distances=read["travel_distances"])) == ["RO-FIRE-120"]
    assert ids({}, _sheet(offices, [(46, "m")], travel_distances=read["travel_distances"])) == ["RO-FIRE-120"]
    # the use may come from what the submitter declared; the level only from the plan
    level_only = {"Nivel de stabilitate la incendiu": "III"}
    assert ids({"building_use": "Hotel"}, _sheet(level_only, [(31, "m")])) == ["RO-FIRE-123"]
    assert ids({"building_use": "locuințe colective"}, _sheet(level_only, [(26, "m")])) == ["RO-FIRE-121"]
    assert ids({"building_use": "magazin"}, _sheet(level_only, [(22, "m")])) == ["RO-FIRE-122"]
    # nothing is assumed: no level, no known use, a tall building
    assert ids({"building_use": "birouri"}, _sheet({}, [(90, "m")])) == []
    assert ids({"building_use": "spital"}, _sheet(level_only, [(90, "m")])) == []
    assert ids({"building_use": "birouri", "building_height_m": 30}, _sheet(level_only, [(90, "m")])) == []

    finding = check({"exits_floor": 1}, _sheet(offices, [(30, "m")]))[0]
    assert finding["rule"]["values"] == {"value": "30", "level": "II", "two": 45, "one": 23, "limit": 23, "exits": 1}
    assert "Table 60" in finding["description"] and finding["references"] == ["P 118-1/2025, Art. 3.2.2.9., Tabelul 60"]


def test_the_built_area_is_held_against_the_compartment_table():
    check = _analyzer()._check_compartment_area
    ids = lambda floors, table: [f["rule"]["id"] for f in check({"building": {"floors": floors}}, {}, _sheet(table))]

    assert ids(1, {"Grad de rezistenta la foc": "II", "Suprafata construita": "3.500 mp"}) == []
    assert ids(1, {"Grad de rezistenta la foc": "II", "Suprafata construita": "3.600 mp"}) == ["RO-FIRE-140"]
    assert ids(1, {"Grad de rezistenta la foc": "IV", "Suprafata construita": "1 800 mp"}) == []
    assert ids(3, {"Grad de rezistenta la foc": "IV", "Suprafata construita": "1 800 mp"}) == ["RO-FIRE-140"]
    assert ids(0, {"Grad de rezistenta la foc": "IV", "Suprafata construita": "1 800 mp"}) == []  # storeys unknown
    assert ids(3, {"Suprafata construita": "9.000 mp"}) == []                                    # level unknown
    assert ids(3, {"Grad de rezistenta la foc": "V", "Suprafata desfasurata": "9.000 mp"}) == []  # not the built area


def test_a_retired_rule_reports_nothing_and_thresholds_come_from_the_book():
    rules = dict(rule_index("fire_safety"))
    profile = {"building": {"floors": 3, "area": 500, "room_count": 0}}
    analyzer = _analyzer(rules)
    assert [f["rule"]["id"] for f in analyzer._check_means_of_egress(profile, _plan([]))] == ["RO-FIRE-020"]
    assert analyzer._required_minutes("RO-FIRE-030", 3) == 60 and analyzer._required_minutes("RO-FIRE-030", 12) == 120

    del rules["RO-FIRE-020"]
    retired = _analyzer(rules)
    assert retired._check_means_of_egress(profile, _plan([])) == []
    assert retired._check_declared_escape({"occupants_floor": 180, "exits_floor": 1}, _plan([]))


def test_quotes_are_looked_up_word_for_word():
    from app.rules.citations import find_quotes
    documents = [
        ("Other", "Nimic relevant aici."),
        ("P 118", "Art. 2.5.15.2.1. (1) Înălţimea liberă a căilor de evacuare\n trebuie să fie de minimum 2,10 m, cu excepţiile"),
    ]
    found = find_quotes([
        "Înălțimea liberă a căilor de evacuare trebuie să fie de minimum 2,10 m",   # other diacritics, other spacing
        "Înălţimea liberă a căilor de evacuare trebuie să fie de minimum 2,50 m",   # another number
        "",
    ], documents)
    assert found["Înălțimea liberă a căilor de evacuare trebuie să fie de minimum 2,10 m"] == {"verified": True, "source": "P 118"}
    assert found["Înălţimea liberă a căilor de evacuare trebuie să fie de minimum 2,50 m"] == {"verified": False}
    assert found[""] == {"verified": False}


def test_a_rating_is_read_as_written_and_a_room_number_is_not_a_legend():
    module = pytest.importorskip("app.services.fire_safety_analyzer")
    detector = module.FireSafetyLegendDetector()
    classes = lambda *texts: sorted(e["class"] for e in detector._parse_resistance_elements_from_texts(
        [{"content": t} for t in texts]))
    assert classes("Pereti portanti REI 60") == ["REI 60"]                 # not also EI 60
    assert classes("usi EI 150") == []                                      # not EI 15
    assert classes("{\\fArial|b0|i0;planseu rezistent la foc^I^I^IREI 30 }", "pereti^IEI-15") == ["EI 15", "REI 30"]

    plan = lambda *texts: {"text_annotations": {"sample_texts": [{"content": t} for t in texts]}}
    assert detector.detect_legend(plan("Dormitor 2", "Birou 12", "Etaj 1")) is None
    assert detector.detect_legend(plan("Dormitor 2", "Pereti REI 120"))["found"]


def _measured(rooms, ways_out=1, table=None):
    table = table or {"Grad de rezistenta la foc": "II", "Destinatia": "Cladire de birouri"}   # Table 60: 45 m / 23 m
    return _sheet(table, geometry={"ways_out": ways_out, "rooms": rooms})


def test_measured_escape_lengths_are_held_against_the_table():
    check = _analyzer()._check_measured_escape
    ids = lambda declared, sheet: [f["rule"]["id"] for f in check(declared, sheet)]
    near = {"name": "Birou 1", "doors": 1, "escape_m": 30.0, "inside_m": 6.0, "at": [1, 1]}
    far = {"name": "Birou 9", "doors": 2, "escape_m": 52.0, "inside_m": 6.0, "at": [9, 9], "route": [[9, 9], [0, 0]]}

    assert ids({"exits_floor": 2}, _measured([near, far], ways_out=2)) == ["RO-FIRE-125"]
    assert ids({"exits_floor": 2}, _measured([near], ways_out=2)) == []
    # counted from the room's door while the walk inside is within the dead-end length: 52 - 8 = 44 m
    assert ids({"exits_floor": 2}, _measured([{**far, "inside_m": 8.0}], ways_out=2)) == []
    # one exit: everything is one direction, 23 m
    assert ids({"exits_floor": 1}, _measured([near])) == ["RO-FIRE-125"]
    # an exit may have been missed, or the number of exits is not declared: the length to an exit is not judged
    assert ids({"exits_floor": 2}, _measured([far], ways_out=1)) == []
    assert ids({}, _measured([far], ways_out=2)) == []
    # no known use or level, a tall building, a room that was not reached
    assert ids({"exits_floor": 2}, _measured([far], 2, table={"Destinatia": "Birouri"})) == []
    assert ids({"exits_floor": 2, "building_height_m": 30}, _measured([far], ways_out=2)) == []
    assert ids({"exits_floor": 2}, _measured([{"name": "Arhiva", "doors": 0, "at": [1, 1]}], ways_out=2)) == []

    finding = check({"exits_floor": 2}, _measured([near, far], ways_out=2))[0]
    assert finding["rule"]["values"] == {
        "room": "Birou 9", "total": "52", "inside": "6", "value": "46", "level": "II", "table": "Tabelul 60",
        "two": 45, "one": 23, "exits": 2, "limit": 45, "count": 1, "found": 2}
    assert finding["marks"] == [{"route": [[9, 9], [0, 0]]}]


def test_a_room_with_one_way_out_and_a_long_walk_to_it():
    check = _analyzer()._check_measured_escape
    ids = lambda declared, sheet: [f["rule"]["id"] for f in check(declared, sheet)]
    hall = {"name": "Sala", "doors": 1, "escape_m": 31.0, "inside_m": 30.0, "at": [5, 5]}

    assert ids({}, _measured([hall])) == ["RO-FIRE-126"]                  # does not depend on the exits
    assert ids({}, _measured([{**hall, "doors": 2}])) == []
    assert ids({}, _measured([{**hall, "inside_m": 23.0}])) == []
    assert ids({"exits_floor": 1}, _measured([hall])) == ["RO-FIRE-126", "RO-FIRE-125"]
    finding = check({}, _measured([hall, {**hall, "name": "Depozit", "inside_m": 25.0}]))[0]
    assert finding["rule"]["values"]["count"] == 2 and finding["rule"]["values"]["room"] == "Sala"
    assert finding["marks"] == [{"at": [5, 5]}]


def test_a_book_that_groups_its_rules_groups_each_of_them_once():
    for book in read_books():
        assert validate(book) == [] and book["topics"], book["id"]
        placed = [rid for topic in book["topics"] for rid in topic["rules"]]
        assert sorted(placed) == sorted(r["id"] for r in book["rules"])
    book = copy.deepcopy(next(b for b in read_books() if b["id"] == "ro-access-np051"))
    book["topics"][0]["rules"].append("RO-ACC-150")
    book["topics"][1]["rules"] = ["RO-ACC-120", "RO-ACC-999"]
    errors = " ".join(validate(book))
    assert "RO-ACC-150: is in more than one topic" in errors and "RO-ACC-121: is in no topic" in errors
    assert "RO-ACC-999: a topic names a rule that does not exist" in errors
    fire = load_rulebooks()["ro-fire-p118"]
    assert fire.sections("en")[0]["title"] == "Fire resistance legend"
    assert fire.sections("ro")[0] == {"id": "legend", "title": "Legenda rezistenței la foc",
                                      "rules": ["RO-FIRE-001", "RO-FIRE-002", "RO-FIRE-004", "RO-FIRE-005"]}
