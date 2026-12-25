"""Room areas, exits and escape lengths measured on a plan's own geometry."""
import pytest

ezdxf = pytest.importorskip("ezdxf")

from app.grounding.dxf_geometry import area_of, inside, point_within, read_geometry, sees  # noqa: E402
from app.grounding.dxf_measures import read_measures  # noqa: E402


def plan(rooms, doors, units=4, stairs=()):
    """Rooms are (name, corners in metres); doors are (x, y) in metres, drawn as a swing on a door layer."""
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = units
    msp = doc.modelspace()
    for name, corners in rooms:
        msp.add_lwpolyline([(x * 1000, y * 1000) for x, y in corners], close=True, dxfattribs={"layer": "A-AREA"})
        cx, cy = point_within(corners)
        msp.add_mtext(name, dxfattribs={"insert": (cx * 1000, cy * 1000), "char_height": 200})
    for x, y in doors:
        msp.add_lwpolyline([(x * 1000 - 450, y * 1000), (x * 1000 + 450, y * 1000), (x * 1000 + 450, y * 1000 + 100)],
                           dxfattribs={"layer": "A-DOOR"})
    return doc


def box(x, y, w, d):
    return [(x, y), (x + w, y), (x + w, y + d), (x, y + d)]


L_ROOM = [(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]


def test_plane_geometry():
    assert area_of(L_ROOM) == 64 and area_of(L_ROOM[::-1]) == -64
    assert inside(L_ROOM, (2, 8)) and not inside(L_ROOM, (8, 8))
    assert sees(L_ROOM, (1, 1), (9, 1), 0.01) and sees(L_ROOM, (0, 0), (10, 0), 0.01)   # along the outline
    assert not sees(L_ROOM, (9, 1), (2, 9), 0.01)                                        # across the notch
    assert inside(L_ROOM, point_within(L_ROOM)) and point_within(box(0, 0, 4, 2)) == (2, 1)


def test_the_walk_goes_around_a_corner_of_the_room():
    g = read_geometry(plan([("Sala", L_ROOM)], [(9, 0)]))
    room = g["rooms"][0]
    assert room["name"] == "Sala" and room["area_m2"] == 64.0 and room["doors"] == 1
    assert [e["kind"] for e in g["exits"]] == ["outside"] and g["ways_out"] == 1
    # door (9, 0.05) -> inner corner (4, 4) -> far corner (0, 10); the straight line would be 13.4 m
    assert room["escape_m"] == pytest.approx(13.6, abs=0.1) and room["inside_m"] == room["escape_m"]
    route = g["longest_escape"]["route"]
    assert route[0] == [0.0, 10000.0] and [4000.0, 4000.0] in route and route[-1] == [9000.0, 50.0]
    assert g["longest_escape"]["length_m"] == room["escape_m"]


FLOOR = [("Birou 1", box(0, 0, 5, 4)), ("Birou 2", box(5.2, 0, 5, 4)), ("Hol", box(0, 4.2, 10.2, 2))]
FLOOR_DOORS = [(2.5, 4.1), (7.7, 4.1), (0, 5.2)]


def test_rooms_are_walked_through_doors_to_the_exit():
    g = read_geometry(plan(FLOOR, FLOOR_DOORS))
    by_name = {r["name"]: r for r in g["rooms"]}
    assert g["floor_area_m2"] == 60.4 and g["ways_out"] == 1 and "exit_separation_m" not in g
    assert by_name["Hol"]["doors"] == 3 and by_name["Birou 2"]["doors"] == 1
    # far corner (10.2, 0) -> its door 4.8 m -> through the wall -> 7.7 m along the hall
    assert by_name["Birou 2"]["inside_m"] == pytest.approx(4.8, abs=0.1)
    assert by_name["Birou 2"]["escape_m"] == pytest.approx(12.8, abs=0.2)
    assert by_name["Birou 1"]["escape_m"] < by_name["Birou 2"]["escape_m"]
    assert g["longest_escape"]["room"] == "Birou 2" and g["notes"] == []


def test_a_stair_door_ends_the_walk_and_two_ways_out_are_told_apart():
    rooms = FLOOR + [("Casa scarii", box(10.4, 4.2, 3, 2))]
    g = read_geometry(plan(rooms, FLOOR_DOORS + [(10.3, 5.2)]))
    assert sorted(e["kind"] for e in g["exits"]) == ["outside", "stair"] and g["ways_out"] == 2
    assert g["exit_separation_m"]["max"] == pytest.approx(10.3, abs=0.1)
    by_name = {r["name"]: r for r in g["rooms"]}
    assert by_name["Casa scarii"]["stair"] and "escape_m" not in by_name["Casa scarii"]
    assert by_name["Birou 2"]["escape_m"] == pytest.approx(7.6, abs=0.2)      # now the stair is nearer


def test_a_hall_drawn_in_parts_is_one_hall():
    rooms = [("Birou 2", box(5.2, 0, 5, 4)), ("Hol vest", box(0, 4.2, 5, 2)), ("Hol est", box(5, 4.2, 5.2, 2))]
    g = read_geometry(plan(rooms, [(7.7, 4.1), (0, 5.2)]))
    by_name = {r["name"]: r for r in g["rooms"]}
    assert by_name["Birou 2"]["escape_m"] == pytest.approx(12.8, abs=0.3)
    # a wall between the two parts and no door: the far part has no way out
    apart = [("Birou 2", box(5.2, 0, 5, 4)), ("Hol vest", box(0, 4.2, 4.9, 2)), ("Hol est", box(5.1, 4.2, 5.1, 2))]
    g = read_geometry(plan(apart, [(7.7, 4.1), (0, 5.2)]))
    assert g["rooms_unreached"] == 2 and "rooms_without_a_way_out" in g["notes"]


def test_the_building_outline_gives_the_built_area_and_says_which_doors_lead_outside():
    doc = plan(FLOOR + [("Depozit", box(5.2, 6.4, 5, 3))], FLOOR_DOORS + [(7.7, 6.3)])
    doc.modelspace().add_lwpolyline([(x * 1000, y * 1000) for x, y in box(-0.3, -0.3, 10.8, 10)], close=True,
                                    dxfattribs={"layer": "AREA-GROSS"})
    g = read_geometry(doc)
    assert g["built_area_m2"] == 108.0 and len(g["rooms"]) == 4
    assert g["ways_out"] == 1 and g["exits"][0]["at"][0] == 0.0


def test_nothing_is_measured_that_the_plan_does_not_say():
    assert read_geometry(plan(FLOOR, FLOOR_DOORS, units=0)) == {"notes": ["unknown_units"]}
    bare = ezdxf.new("R2010")
    bare.header["$INSUNITS"] = 4
    bare.modelspace().add_lwpolyline([(0, 0), (9000, 0), (9000, 9000), (0, 9000)], close=True)   # not on a room layer
    assert read_geometry(bare)["notes"] == ["no_room_outlines"]
    assert read_geometry(plan(FLOOR, []))["notes"] == ["no_doors_located"]
    assert read_geometry(plan(FLOOR, FLOOR_DOORS[:2]))["notes"] == ["no_exit_identified"]
    # inches are converted
    assert read_geometry(plan([("Sala", box(0, 0, 10, 10))], [(5, 0)], units=1))["rooms"][0]["area_m2"] == pytest.approx(64516, rel=1e-3)
    assert read_measures(plan(FLOOR, FLOOR_DOORS))["geometry"]["ways_out"] == 1


def test_a_zone_stamp_names_the_room_and_site_zones_are_not_rooms():
    doc = plan([("EI 60", box(0, 0, 5, 4)), ("Hol", box(0, 4.2, 5, 2))], [(2.5, 4.1)])
    msp = doc.modelspace()
    stamp = doc.blocks.new("Casa scarii_02_1_1")
    stamp.add_attdef("NAME", (0, 0), "")
    stamp.add_attdef("FLOOR", (0, -300), "F: ")
    stamp.add_mtext("20.00 m2")
    stamp.add_lwpolyline([(1500, 500), (6500, 500), (6500, 4500), (1500, 4500)], close=True)   # the room's own outline
    # the stamp stands just outside its room; its outline says which room it is for
    msp.add_blockref("Casa scarii_02_1_1", (-1500, -500), dxfattribs={"layer": "zone.arh"})
    msp.add_lwpolyline([(20000, 0), (30000, 0), (30000, 9000)], close=True, dxfattribs={"layer": "spatiu verde.zona"})
    washer = doc.blocks.new("Masina de spalat")                     # an appliance with an attribute is not a stamp
    washer.add_attdef("TYPE", (0, 0), "DW")
    msp.add_blockref("Masina de spalat", (2000, 5000), dxfattribs={"layer": "mobilier"})
    g = read_geometry(doc)
    by_name = {r["name"]: r for r in g["rooms"]}
    assert set(by_name) == {"Casa scarii", "Hol"}                    # the note "EI 60" does not name the room
    assert by_name["Casa scarii"]["stair"] and [e["kind"] for e in g["exits"]] == ["stair"]
    assert by_name["Hol"]["escape_m"] == pytest.approx(3.2, abs=0.2)


def test_a_door_onto_a_gap_between_rooms_is_not_a_way_out():
    rooms = [("Birou", box(0, 0, 5, 4)), ("Arhiva", box(0, 5.5, 5, 4))]      # 1.5 m apart, no hall drawn between
    assert read_geometry(plan(rooms, [(2.5, 4.0)]))["notes"] == ["no_exit_identified"]
    g = read_geometry(plan(rooms, [(2.5, 4.0), (2.5, 0)]))                     # a door on the outer side is one
    assert g["ways_out"] == 1 and g["exits"][0]["at"][1] == 50.0 and g["rooms_unreached"] == 1
