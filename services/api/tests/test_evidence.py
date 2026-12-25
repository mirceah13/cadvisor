from app.grounding.evidence import (
    build_evidence, classify, clean_cad_text, format_fact, select_for_check,
)


def test_mtext_codes_are_removed():
    assert clean_cad_text(r"\A1;{\pqr;\fArial|b0|i0|c0|p34;EI 90-C}") == "EI 90-C"
    assert clean_cad_text(r"\A1;{\W0.900000x;\pqr;\fArial|b0|i0|c0|p34;Usa\fArial|b0|i0|c0|p34; \fArial|b0|i0|c0|p34;C}") == "Usa C"
    assert clean_cad_text(r"{\fArial|b0|i0|c0|p34;1.85 m{\H0.66x;\S2^  ;}}") == "1.85 m2"


def test_code_cut_off_by_truncation_is_dropped():
    assert clean_cad_text(r"usa cu deschidere automata\fArial|b0|i0|c0|p") == "usa cu deschidere automata"


def test_plain_text_is_left_alone():
    assert clean_cad_text("Lungime de evacuare = 21 m") == "Lungime de evacuare = 21 m"
    assert clean_cad_text(None) == ""


def test_classify():
    assert classify("Lungime de evacuare = 21 m") == "evacuation"
    assert classify("EI 90-C") == "fire_rating"
    assert classify("perete REI 120") == "fire_rating"
    assert classify("22 trepte 17.27x12...32 cm") == "stairs"
    assert classify("Ușă C") == "door"            # diacritics do not matter
    assert classify("Balustrada h= 100 cm") == "dimension"
    assert classify("corp iluminat exterior") == "annotation"


DWG = {
    "file_name": "A.05 PLAN.dwg",
    "data": {
        "evacuation": [{"text": "Lungime de evacuare = 21 m", "type": "travel_distance",
                        "unit": "m", "value": 21.0, "layer": "text.arh"}],
        "rooms": {"count": 1, "rooms": [{"name": "Hol", "height_m": 3.5, "layer": "zone.arh",
                                          "floor_covering": "rasina epoxidica"}]},
        "text_annotations": {"items": [
            {"text": "EI 90-C", "layer": "text.arh"},
            {"text": "EI 90-C", "layer": "text.arh"},
            {"text": "usa cu deschidere automata din CI pentru desfumare hol", "layer": "text.arh"},
            {"text": "#LayID", "layer": "0"},
            {"text": "--", "layer": "0"},
        ]},
        "structural_elements": {"beams": {"count": 450}, "slabs": []},
    },
}
DXF = {
    "file_name": "A.05 PLAN.dxf",
    "data": {"text_annotations": {"sample_texts": [
        {"content": r"\A1;{\pqr;\fArial|b0|i0|c0|p34;EI 90-C}", "layer": "text.arh"},
        {"content": r"usa cu deschidere automata din CI\fArial|b0", "layer": "text.arh"},
    ]}},
}


def by_text(facts):
    return {f["text"]: f for f in facts}


def test_facts_from_each_section():
    facts = by_text(build_evidence([DWG]))
    assert facts["Lungime de evacuare = 21 m"]["kind"] == "evacuation"
    assert facts["Lungime de evacuare = 21 m"]["value"] == 21.0
    assert facts["Room 'Hol', clear height 3.5 m, floor finish: rasina epoxidica"]["kind"] == "room"
    assert facts["450 beams modelled"]["kind"] == "structure"


def test_repeats_are_counted_and_placeholders_skipped():
    facts = by_text(build_evidence([DWG]))
    assert facts["EI 90-C"]["count"] == 2
    assert "#LayID" not in facts and "--" not in facts


def test_same_drawing_in_two_formats_is_not_doubled():
    facts = build_evidence([DXF, DWG])
    ratings = [f for f in facts if f["text"] == "EI 90-C"]
    assert len(ratings) == 1
    doors = [f for f in facts if f["kind"] == "door"]
    assert len(doors) == 1
    # the reading that was cut short gives way to the full one
    assert doors[0]["text"] == "usa cu deschidere automata din CI pentru desfumare hol"


def test_different_drawings_keep_their_own_facts():
    other = {"file_name": "A.06 PLAN.dwg", "data": {"text_annotations": {"items": [{"text": "EI 90-C"}]}}}
    assert len([f for f in build_evidence([DWG, other]) if f["text"] == "EI 90-C"]) == 2


def test_ids_are_unique_and_sequential():
    facts = build_evidence([DWG, DXF])
    assert [f["id"] for f in facts] == [f"E{i}" for i in range(1, len(facts) + 1)]


def test_unreadable_metadata_gives_no_facts():
    assert build_evidence([{"file_name": "x.dwg", "data": None}, {"file_name": "y.dwg", "data": "oops"}]) == []
    assert build_evidence([{"file_name": "z.dwg", "data": {"rooms": "bad", "text_annotations": []}}]) == []


def test_select_for_check_filters_and_orders():
    facts = build_evidence([DWG])
    chosen = select_for_check(facts, "accessibility")
    kinds = [f["kind"] for f in chosen]
    assert "fire_rating" not in kinds and "structure" not in kinds
    assert kinds[0] == "door"                      # most specific kind for this check first
    assert len(select_for_check(facts, "accessibility", limit=1)) == 1


def test_format_fact():
    fact = build_evidence([DWG])[0]
    assert format_fact(fact) == "[E1] Lungime de evacuare = 21 m"
    assert format_fact(fact, where=True) == "[E1] Lungime de evacuare = 21 m — A.05 PLAN.dwg, layer text.arh"


# ---- retrieval ----------------------------------------------------------------

from app.grounding.evidence import merge_excerpts, retrieval_queries


def test_retrieval_queries_quote_the_drawing():
    facts = select_for_check(build_evidence([DWG]), "fire_safety")
    queries = retrieval_queries("fire_safety", facts)
    assert queries[0].startswith("lungimea căilor de evacuare") and "Lungime de evacuare = 21 m" in queries[0]
    assert any("EI 90-C" in q for q in queries)
    assert len(queries) <= 4


def test_no_facts_no_queries():
    assert retrieval_queries("fire_safety", []) == []


def test_merge_excerpts_interleaves_and_removes_repeats():
    a = [{"chunk_id": "1"}, {"chunk_id": "2"}, {"chunk_id": "3"}]
    b = [{"chunk_id": "2"}, {"chunk_id": "9"}]
    assert [c["chunk_id"] for c in merge_excerpts([a, b], 10)] == ["1", "2", "9", "3"]
    assert len(merge_excerpts([a, b], 2)) == 2
    assert merge_excerpts([], 5) == []


def test_declared_details_become_marked_facts():
    from app.grounding.evidence import DECLARED_SOURCE, build_evidence, declared_facts, select_for_check
    declared = {"building_use": " offices ", "occupants_floor": 40, "exits_floor": 2,
                "escape_doors": "Ui4, Ui5;", "building_height_m": 8.5, "sprinklers": False}
    facts = declared_facts(declared)
    texts = [f["text"] for f in facts]
    assert texts == [
        "Declared: building use: offices",
        "Declared: building height 8.5 m",
        "Declared: the building has no sprinklers",
        "Declared: 40 people use this floor",
        "Declared: 2 exits from this floor",
        "Declared: doors on the escape route: Ui4, Ui5",
    ]
    assert all(f["file"] == DECLARED_SOURCE and f["source"] == "declared" for f in facts)

    numbered = build_evidence([], declared=declared)
    assert [f["id"] for f in numbered] == [f"E{i}" for i in range(1, 7)]
    assert len(select_for_check(numbered, "fire_safety")) == 6


def test_unanswered_questions_produce_no_facts():
    from app.grounding.evidence import build_evidence, declared_facts
    assert declared_facts(None) == [] and declared_facts({}) == []
    assert declared_facts({"building_use": "  ", "occupants_floor": None, "escape_doors": ""}) == []
    assert build_evidence([], declared=None) == []


def _f(kind, text, **extra):
    return {"id": "E1", "kind": kind, "text": text, "file": "plan.dxf", **extra}


def test_sizing_rules_are_searched_for_when_there_is_something_to_size():
    from app.grounding.evidence import SIZING_QUERIES as Q, retrieval_queries, sizing_queries
    plain = [_f("evacuation", "Lungime de evacuare = 21 m"), _f("fire_rating", "EI 60")]
    assert sizing_queries("fire_safety", plain) == []
    assert len(retrieval_queries("fire_safety", plain)) == 2

    door = plain + [_f("door", "Door Ui4: width 1.00 m", measure="door_width")]
    assert sizing_queries("fire_safety", door) == [Q["widths"]]

    stair = plain + [_f("stairs", "Stair flight width 1.20 m", measure="stair_flight_width")]
    assert sizing_queries("fire_safety", stair) == [Q["widths"], Q["stairs"]]

    declared = plain + [_f("evacuation", "Declared: 60 people use this floor", source="declared")]
    assert sizing_queries("fire_safety", declared) == [
        Q["widths"], Q["users_civil"], Q["users_production"], Q["routes"]]


def test_sizing_searches_come_on_top_of_the_usual_ones_and_only_where_they_apply():
    from app.grounding.evidence import SIZING_QUERIES, retrieval_queries, sizing_queries
    facts = [
        _f("evacuation", "Declared: 60 people use this floor", source="declared"),
        _f("fire_rating", "EI 60"), _f("room", "Room 'Hol'"),
        _f("stairs", "Stair flight width 1.20 m", measure="stair_flight_width"),
        _f("door", "Door Ui4: width 1.00 m", measure="door_width"),
    ]
    queries = retrieval_queries("fire_safety", facts, max_queries=4)
    assert len(queries) == 4 + 5 and queries[-5:] == list(SIZING_QUERIES.values())
    assert sizing_queries("electrical_code", facts) == []
    # a declared building use alone gives nothing to size
    assert sizing_queries("fire_safety", [_f("building", "Declared: building use: offices", source="declared")]) == []


def test_the_building_use_adds_a_search_for_its_own_chapter():
    from app.grounding.evidence import building_use, declared_facts, retrieval_queries, use_queries

    declared = declared_facts({"building_use": "școală gimnazială", "occupants_floor": 60})
    assert building_use(declared) == "școală gimnazială"
    table = [{"id": "E1", "kind": "building", "text": "Destinatia: Invatamant - scoala", "file": "plan.dxf"}]
    assert building_use(table) == "Invatamant - scoala"
    assert building_use([{"id": "E1", "kind": "building", "text": "Risc de incendiu: mic", "file": "plan.dxf"}]) is None

    queries = use_queries("fire_safety", declared)
    assert len(queries) == 1 and "școală gimnazială" in queries[0] and "rampelor" in queries[0]
    assert use_queries("electrical_code", declared) == [] and use_queries("fire_safety", []) == []
    assert retrieval_queries("fire_safety", declared)[-1] == queries[0]


def test_what_was_measured_on_the_plan_becomes_a_few_facts():
    from app.grounding.evidence import _geometry_facts
    geometry = {
        "rooms": [{"name": "Birou 1"}, {"name": "Hol"}], "floor_area_m2": 60.4, "built_area_m2": 72.0, "ways_out": 2,
        "longest_escape": {"room": "Birou 1", "length_m": 12.8, "inside_m": 4.8, "route": [[0, 0], [5, 5]]},
        "exit_separation_m": {"min": 6.0, "max": 10.3},
    }
    facts = _geometry_facts("plan.dxf", geometry)
    assert [f["measure"] for f in facts] == ["floor_area", "built_area", "escape_length", "exit_separation"]
    walk = facts[2]
    assert walk["value"] == 12.8 and walk["unit"] == "m" and "Birou 1" in walk["text"] and "12.8 m" in walk["text"]
    assert walk["marks"] == [{"route": [[0, 0], [5, 5]]}]
    assert _geometry_facts("plan.dxf", {"notes": ["no_room_outlines"]}) == [] and _geometry_facts("plan.dxf", None) == []
