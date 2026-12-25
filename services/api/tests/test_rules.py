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
    book = copy.deepcopy(read_books()[0])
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
    assert ids({"escape_doors": "ui2, Ui4; X9"}) == ["RO-FIRE-110", "RO-FIRE-111", "RO-FIRE-112"]
    assert ids({"escape_doors": "Ui4"}) == []  # exactly at the minimum passes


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
