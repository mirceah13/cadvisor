"""
Measurements taken from a plan's own geometry: room areas, where the exits
are, and how far it is to walk from each room to the nearest exit.

A plan is measured only where it says what its shapes are: rooms are closed
outlines on a room or area layer, doors are the swings on a door layer or the
door tags, the building outline is the closed shape on a gross-area layer.
Nothing is traced from wall lines.

The walk is the shortest one through empty rooms: straight across a room
where the room's shape allows, around its corners where it does not, and
through doors. Furniture, and anything else that is not a room outline, is
not in the way. A real escape route is therefore never shorter than the
length measured here, which is what lets a rule say that a length over the
limit is certainly over it.
"""
import heapq
import math
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from app.grounding.dxf_measures import _STAIR_BLOCK, _UNIT_TO_M, _plain, marker_of

Point = Tuple[float, float]

_ROOM_LAYER = re.compile(r"area|room|incaper|camer|zon[ae]|suprafe", re.I)
_NOT_ROOMS = re.compile(r"verde|verzi|green|landscap|teren|site|parc|amenaj", re.I)   # zones of the site, not of the floor
_GROSS_LAYER = re.compile(r"gross|brut|construit|contur", re.I)
_DOOR_LAYER = re.compile(r"door|(^|[^a-z])us[ai]([^a-z]|$)|usi|tamplarie", re.I)
_STAIR_WORD = re.compile(r"\b(stairs?|stairwell|scara|scari|casa scarii)\b", re.I)
_AREA_TEXT = re.compile(r"^\s*(s\s*=\s*)?[\d.,\s]+(sf|mp|m2|m\^2|sqm|sq\.? ?ft)\.?\s*$", re.I)

MIN_ROOM_M2 = 1.0
DOOR_REACH_M = 1.0          # a door swing belongs to a room whose outline is this close to its middle
TAG_REACH_M = 0.45          # a door tag stands in the wall, so its rooms are closer than that
DOOR_SIZE_M = (0.4, 4.5)    # a door swing smaller or larger than this is something else
INSET_M = 0.05              # a doorway point sits this far inside its room
OPEN_GAP_M = 0.03           # outlines this close have no wall between them
OPEN_WIDTH_M = 0.6          # ... and are open to each other where they run together this long
BEYOND_M = 3.0              # a door leads outside when no other room follows this far beyond it
SAME_EXIT_M = 3.0           # exits of one room this close together count as one way out
MAX_ROOMS = 400
MAX_CORNERS = 80            # a room with more corners is crossed in a straight line
MAX_ROUTES = 25             # the walk is kept, point by point, for this many of the longest


# -- plane geometry -------------------------------------------------------------------------------

def _dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def area_of(polygon: Sequence[Point]) -> float:
    """Signed area: positive when the corners run counter-clockwise."""
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(polygon, list(polygon[1:]) + [polygon[0]]))


def _edges(polygon: Sequence[Point]) -> Iterable[Tuple[Point, Point]]:
    return zip(polygon, list(polygon[1:]) + [polygon[0]])


def inside(polygon: Sequence[Point], p: Point) -> bool:
    hit = False
    for a, b in _edges(polygon):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            hit = not hit
    return hit


def point_within(polygon: Sequence[Point]) -> Point:
    """A point inside the room to stand for it: the middle of its corners, or of its widest part at that height."""
    cx = sum(p[0] for p in polygon) / len(polygon)
    cy = sum(p[1] for p in polygon) / len(polygon)
    if inside(polygon, (cx, cy)):
        return (cx, cy)
    cuts = sorted((b[0] - a[0]) * (cy - a[1]) / (b[1] - a[1]) + a[0]
                  for a, b in _edges(polygon) if (a[1] > cy) != (b[1] > cy))
    spans = [(cuts[i + 1] - cuts[i], (cuts[i] + cuts[i + 1]) / 2) for i in range(0, len(cuts) - 1, 2)]
    return (max(spans)[1], cy) if spans else (cx, cy)


def _nearest_on_segment(p: Point, a: Point, b: Point) -> Point:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2))
    return (a[0] + t * dx, a[1] + t * dy)


def nearest_on_outline(polygon: Sequence[Point], p: Point) -> Tuple[float, Point, Tuple[Point, Point]]:
    """(distance, nearest point, the edge it lies on)."""
    best = None
    for a, b in _edges(polygon):
        q = _nearest_on_segment(p, a, b)
        d = _dist(p, q)
        if best is None or d < best[0]:
            best = (d, q, (a, b))
    return best


def _cross(o: Point, a: Point, b: Point) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _properly_cross(p: Point, q: Point, a: Point, b: Point, eps: float) -> bool:
    """The two segments cross at a point inside both; touching at an end does not count."""
    d1, d2, d3, d4 = _cross(a, b, p), _cross(a, b, q), _cross(p, q, a), _cross(p, q, b)
    return ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and ((d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps))


def sees(polygon: Sequence[Point], p: Point, q: Point, tol: float) -> bool:
    """Whether the straight line from p to q stays inside the room (its outline counts as inside)."""
    eps = tol * max(_dist(p, q), tol)
    for a, b in _edges(polygon):
        if _properly_cross(p, q, a, b, eps):
            return False
    for t in (0.25, 0.5, 0.75):
        m = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
        if not inside(polygon, m) and nearest_on_outline(polygon, m)[0] > tol:
            return False
    return True


def _is_convex(polygon: Sequence[Point]) -> bool:
    signs = set()
    n = len(polygon)
    for i in range(n):
        c = _cross(polygon[i], polygon[(i + 1) % n], polygon[(i + 2) % n])
        if abs(c) > 1e-9:
            signs.add(c > 0)
    return len(signs) <= 1


class _Room:
    """A room outline with the walking distances inside it."""

    def __init__(self, polygon: List[Point], tol: float):
        self.polygon = polygon
        self.tol = tol
        self.straight = _is_convex(polygon) or len(polygon) > MAX_CORNERS
        self.portals: List[Point] = []
        self._from: Dict[int, Tuple[List[float], List[int]]] = {}

    def add_portal(self, p: Point) -> int:
        self.portals.append(p)
        self._from.clear()
        return len(self.portals) - 1

    def _nodes(self) -> List[Point]:
        return self.polygon + self.portals

    def walk_from(self, portal: int) -> Tuple[List[float], List[int]]:
        """Walking distance from a doorway to every corner and doorway of the room, with the way back."""
        if portal in self._from:
            return self._from[portal]
        nodes = self._nodes()
        start = len(self.polygon) + portal
        if self.straight:
            result = ([_dist(nodes[start], n) for n in nodes], [start] * len(nodes))
        else:
            if not hasattr(self, "_seen"):
                self._seen: Dict[Tuple[int, int], bool] = {}
            best = [math.inf] * len(nodes)
            prev = [-1] * len(nodes)
            best[start], prev[start] = 0.0, start
            queue = [(0.0, start)]
            while queue:
                d, i = heapq.heappop(queue)
                if d > best[i]:
                    continue
                for j in range(len(nodes)):
                    if j == i:
                        continue
                    key = (min(i, j), max(i, j))
                    if key not in self._seen:
                        self._seen[key] = sees(self.polygon, nodes[i], nodes[j], self.tol)
                    if self._seen[key]:
                        nd = d + _dist(nodes[i], nodes[j])
                        if nd < best[j] - 1e-12:
                            best[j], prev[j] = nd, i
                            heapq.heappush(queue, (nd, j))
            # a corner the search could not reach is taken in a straight line: never longer than the truth
            for j, d in enumerate(best):
                if d == math.inf:
                    best[j], prev[j] = _dist(nodes[start], nodes[j]), start
            result = (best, prev)
        self._from[portal] = result
        return result

    def path(self, portal: int, node: int) -> List[Point]:
        """The walk from a doorway to a corner or doorway (by node index), as points."""
        _, prev = self.walk_from(portal)
        nodes, start = self._nodes(), len(self.polygon) + portal
        points, i, guard = [nodes[node]], node, 0
        while i != start and guard < len(nodes):
            i = prev[i]
            points.append(nodes[i])
            guard += 1
        return points[::-1]


# -- reading the drawing --------------------------------------------------------------------------

def _text_of(entity) -> str:
    try:
        raw = entity.plain_text() if entity.dxftype() == "MTEXT" else entity.dxf.text
    except Exception:
        return ""
    first = re.split(r"\\P|\^M|\^J|\n", str(raw or "").strip(), 1)[0]
    return _plain(first)


def _stamp(doc, insert, flatten: float) -> Optional[Tuple[str, List[Point]]]:
    """
    The room name a zone stamp carries, and the places to look for its room.

    A stamp is a block placed for one room: its first attribute is the room's
    name (the block is named after it too), and it may hold the room's own
    outline. It can sit beside a small room rather than in it, so the room is
    looked for at the outline first, then at the name, then at the stamp.
    """
    block = doc.blocks.get(insert.dxf.name)
    attribs = list(getattr(insert, "attribs", []))
    if block is None or not (attribs or block.query("ATTDEF")):
        return None
    name = _plain(attribs[0].dxf.get("text", "")) if attribs else ""
    if not re.search(r"[A-Za-z]", name):
        name = _plain(re.sub(r"(_\d+)+$", "", insert.dxf.name))
    if not re.search(r"[A-Za-z]", name):
        return None
    places: List[Point] = []
    try:
        matrix = insert.matrix44()
        for entity in block.query("LWPOLYLINE POLYLINE"):
            outline = _outline(entity, flatten)
            if outline:
                p = matrix.transform((*point_within(outline), 0))
                places.append((p[0], p[1]))
    except Exception:
        pass
    for at in [a.dxf.get("insert") for a in attribs[:1]] + [insert.dxf.get("insert")]:
        if at is not None:
            places.append((at[0], at[1]))
    return name[:80], places


def _outline(entity, flatten: float) -> Optional[List[Point]]:
    """The corners of a closed polyline, arcs flattened; None when it is not a closed shape."""
    try:
        kind = entity.dxftype()
        if kind == "LWPOLYLINE":
            raw = [(p[0], p[1]) for p in entity.get_points("xy")]
            closed = bool(entity.closed)
            curved = any(abs(p[0]) > 1e-9 for p in entity.get_points("b"))
        elif kind == "POLYLINE" and entity.is_2d_polyline:
            raw = [(v.dxf.location[0], v.dxf.location[1]) for v in entity.vertices]
            closed = bool(entity.is_closed)
            curved = any(abs(v.dxf.get("bulge", 0) or 0) > 1e-9 for v in entity.vertices)
        else:
            return None
        if curved:
            from ezdxf import path as ezpath
            raw = [(v[0], v[1]) for v in ezpath.make_path(entity).flattening(flatten)]
    except Exception:
        return None
    points: List[Point] = []
    for p in raw:
        if not points or _dist(points[-1], p) > 1e-9:
            points.append(p)
    if len(points) > 1 and _dist(points[0], points[-1]) <= 1e-9:
        points.pop()
        closed = True
    return points if closed and len(points) >= 3 else None


def _door_points(doc, scale: float) -> List[Dict[str, Any]]:
    """Doors with their place on the plan: [{"at": (x, y), "width_m", "tag"}], in drawing units."""
    from ezdxf import bbox
    from app.grounding.dxf_view import _walk

    boxes = []
    for entity in doc.modelspace():
        if entity.dxftype() not in ("LWPOLYLINE", "POLYLINE", "ARC", "LINE", "INSERT"):
            continue
        if not _DOOR_LAYER.search(_plain(entity.dxf.get("layer", ""))):
            continue
        if entity.dxftype() == "INSERT" and marker_of(doc, entity):
            continue
        try:
            box = bbox.extents([entity], fast=True)
        except Exception:
            continue
        if box.has_data:
            boxes.append([box.extmin[0], box.extmin[1], box.extmax[0], box.extmax[1]])

    # Leaves that touch are one door (a double door is two swings)
    gap = 0.05 / scale
    parent = list(range(len(boxes)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    order = sorted(range(len(boxes)), key=lambda i: boxes[i][0])
    for n, i in enumerate(order):
        for j in order[n + 1:]:
            if boxes[j][0] > boxes[i][2] + gap:
                break
            if boxes[j][1] <= boxes[i][3] + gap and boxes[i][1] <= boxes[j][3] + gap:
                parent[find(i)] = find(j)
    merged: Dict[int, List[float]] = {}
    for i, b in enumerate(boxes):
        m = merged.setdefault(find(i), list(b))
        m[0], m[1], m[2], m[3] = min(m[0], b[0]), min(m[1], b[1]), max(m[2], b[2]), max(m[3], b[3])

    doors: List[Dict[str, Any]] = []
    for b in merged.values():
        size = max(b[2] - b[0], b[3] - b[1]) * scale
        if DOOR_SIZE_M[0] <= size <= DOOR_SIZE_M[1]:
            doors.append({"at": ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), "width_m": round(size, 2), "tag": None})

    # Door tags: the tag names a door already found nearby, or stands for one that has no swing drawn
    for entity, point, _ in _walk(doc, doc.modelspace(), None, 0):
        if entity.dxftype() != "INSERT":
            continue
        marker = marker_of(doc, entity)
        if not marker or marker["kind"] != "door":
            continue
        at = (point[0], point[1])
        near = min(doors, key=lambda d: _dist(d["at"], at), default=None)
        if near is not None and _dist(near["at"], at) * scale <= 1.2 and not near["tag"]:
            near["tag"] = marker["tag"]
        else:
            doors.append({"at": at, "width_m": None, "tag": marker["tag"], "tag_only": True})
    return doors


def _open_stretches(a: Sequence[Point], b: Sequence[Point], gap: float, width: float) -> List[Point]:
    """Middles of the stretches where two outlines run together with no wall between."""
    found: List[Point] = []
    for p, q in _edges(a):
        length = _dist(p, q)
        if length < width:
            continue
        ux, uy = (q[0] - p[0]) / length, (q[1] - p[1]) / length
        for r, t in _edges(b):
            if abs(_cross(p, q, r)) / length > gap or abs(_cross(p, q, t)) / length > gap:
                continue
            lo = max(0.0, min((r[0] - p[0]) * ux + (r[1] - p[1]) * uy, (t[0] - p[0]) * ux + (t[1] - p[1]) * uy))
            hi = min(length, max((r[0] - p[0]) * ux + (r[1] - p[1]) * uy, (t[0] - p[0]) * ux + (t[1] - p[1]) * uy))
            if hi - lo >= width:
                mid = (lo + hi) / 2
                found.append((p[0] + ux * mid, p[1] + uy * mid))
    return found


def box_of(polygon: List[Point]) -> Optional[Tuple[float, float]]:
    """
    (long side, short side) of a room drawn as a plain rectangle, at any angle; None for any other shape.
    The rectangle is the tightest box along one of the outline's own edges that the room fills.
    """
    size = abs(area_of(polygon))
    best = None
    for a, b in _edges(polygon):
        length = _dist(a, b)
        if length <= 0:
            continue
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        along = [p[0] * ux + p[1] * uy for p in polygon]
        across = [-p[0] * uy + p[1] * ux for p in polygon]
        w, h = max(along) - min(along), max(across) - min(across)
        if best is None or w * h < best[0] * best[1]:
            best = (w, h)
    if not best or best[0] * best[1] <= 0 or size / (best[0] * best[1]) < 0.97:
        return None
    return max(best), min(best)


def _round(points: Iterable[Point]) -> List[List[float]]:
    return [[round(p[0], 3), round(p[1], 3)] for p in points]


def read_geometry(doc) -> Dict[str, Any]:
    """
    {"rooms": [{"name", "area_m2", "at", "doors", "stair", "escape_m", "inside_m", "route"}],
     "exits": [{"at", "kind", "tag"}], "ways_out", "floor_area_m2", "built_area_m2",
     "longest_escape": {"room", "length_m", "inside_m", "route"}, "exit_separation_m": {"min", "max"},
     "notes": [...]}

    Places ("at", "route") are in drawing units, lengths in metres. A key is
    missing when the plan does not carry what it takes to measure it; "notes"
    says why in a few fixed words.
    """
    scale = _UNIT_TO_M.get(doc.header.get("$INSUNITS", 0))
    if not scale:
        return {"notes": ["unknown_units"]}
    msp = doc.modelspace()
    flatten = 0.02 / scale
    tol = 0.01 / scale

    outlines: List[Tuple[List[Point], float]] = []
    built = None
    for entity in msp.query("LWPOLYLINE POLYLINE"):
        layer = _plain(entity.dxf.get("layer", ""))
        gross = _GROSS_LAYER.search(layer)
        room = _ROOM_LAYER.search(layer) and not _NOT_ROOMS.search(layer)
        if not (gross or room):
            continue
        polygon = _outline(entity, flatten)
        if polygon is None:
            continue
        signed = area_of(polygon)
        if signed < 0:
            polygon.reverse()
        size = abs(signed) * scale * scale
        if gross:
            if built is None or size > built[1]:
                built = (polygon, size)
        elif size >= MIN_ROOM_M2:
            outlines.append((polygon, size))
    result: Dict[str, Any] = {"notes": []}
    if built:
        result["built_area_m2"] = round(built[1], 1)
    if not outlines:
        result["notes"].append("no_room_outlines")
        return result
    outlines.sort(key=lambda o: -o[1])
    outlines = outlines[:MAX_ROOMS]

    # Each text names the smallest room it stands in
    labels: List[List[str]] = [[] for _ in outlines]
    stamps: List[Optional[str]] = [None] * len(outlines)
    stair_inside = [False] * len(outlines)

    def room_at(p: Point) -> Optional[int]:
        return next((i for i in range(len(outlines) - 1, -1, -1) if inside(outlines[i][0], p)), None)

    for entity in msp.query("TEXT MTEXT INSERT"):
        point = entity.dxf.get("insert")
        if point is None:
            continue
        if entity.dxftype() == "INSERT":
            on_room_layer = _ROOM_LAYER.search(_plain(entity.dxf.get("layer", "")))
            stamp = _stamp(doc, entity, flatten) if on_room_layer else None    # other blocks have attributes too
            if stamp:
                i = next((r for r in (room_at(p) for p in stamp[1]) if r is not None), None)
                if i is not None and stamps[i] is None:
                    stamps[i] = stamp[0]
                continue
        i = room_at((point[0], point[1]))
        if i is None:
            continue
        if entity.dxftype() == "INSERT":
            stair_inside[i] = stair_inside[i] or bool(_STAIR_BLOCK.search(entity.dxf.name))
            continue
        text = _text_of(entity)
        if text and len(labels[i]) < 8:
            labels[i].append(text[:80])

    rooms: List[Dict[str, Any]] = []
    shapes: List[_Room] = []
    for (polygon, size), texts, has_stair, stamp in zip(outlines, labels, stair_inside, stamps):
        words = [t for t in texts if re.search(r"[A-Za-z]{2}", t) and not _AREA_TEXT.match(t)]
        numbers = [t for t in texts if t not in words and not _AREA_TEXT.match(t)]
        name = stamp or (min(words, key=len) if words else (min(numbers, key=len) if numbers else None))
        texts = texts + ([stamp] if stamp else [])
        cx, cy = point_within(polygon)
        rooms.append({
            "name": name, "area_m2": round(size, 1), "at": [round(cx, 3), round(cy, 3)], "doors": 0,
            "stair": has_stair or any(_STAIR_WORD.search(t) for t in texts),
        })
        box = box_of(polygon)
        if box:     # a plain rectangle: its two sides, long then short
            rooms[-1]["size_m"] = [round(box[0] * scale, 2), round(box[1] * scale, 2)]
        shapes.append(_Room(polygon, tol))
    result["rooms"] = rooms
    result["floor_area_m2"] = round(sum(r["area_m2"] for r in rooms), 1)

    # Doors, and the rooms each one joins
    reach = DOOR_REACH_M / scale
    inset = INSET_M / scale
    links: List[Dict[str, Any]] = []      # {"at", "tag", "sides": [(room, portal, point)], "outside": bool}
    doors = _door_points(doc, scale)
    # Rooms whose outlines run together are open to each other there (a corridor drawn in parts)
    boxes = [(min(p[0] for p in s.polygon), min(p[1] for p in s.polygon),
              max(p[0] for p in s.polygon), max(p[1] for p in s.polygon)) for s in shapes]
    gap = OPEN_GAP_M / scale
    for i in range(len(shapes)):
        for j in range(i + 1, len(shapes)):
            a, b = boxes[i], boxes[j]
            if a[0] > b[2] + gap or b[0] > a[2] + gap or a[1] > b[3] + gap or b[1] > a[3] + gap:
                continue
            for mid in _open_stretches(shapes[i].polygon, shapes[j].polygon, gap, OPEN_WIDTH_M / scale):
                doors.append({"at": mid, "width_m": None, "tag": None, "open": True})
    for door in doors:
        near = []
        for i, shape in enumerate(shapes):
            d, q, (a, b) = nearest_on_outline(shape.polygon, door["at"])
            if d <= (gap if door.get("open") else TAG_REACH_M / scale if door.get("tag_only") else reach):
                near.append((d, i, q, a, b))
        near.sort(key=lambda n: n[0])
        sides = []
        for d, i, q, a, b in near[:2]:
            length = _dist(a, b) or 1.0
            normal = ((a[1] - b[1]) / length, (b[0] - a[0]) / length)   # points into a counter-clockwise room
            p = (q[0] + normal[0] * inset, q[1] + normal[1] * inset)
            if not inside(shapes[i].polygon, p):
                p = (q[0] - normal[0] * inset, q[1] - normal[1] * inset)
                normal = (-normal[0], -normal[1])
            if not inside(shapes[i].polygon, p):
                continue
            sides.append((i, shapes[i].add_portal(p), p, q, normal))
        if not sides:
            continue
        outside = False
        if door.get("open") and len(sides) < 2:
            continue
        if len(sides) == 1:
            i, _, _, q, normal = sides[0]
            if built:
                outside = nearest_on_outline(built[0], door["at"])[0] <= reach
            else:
                # Outside is where no other room follows within a few metres: a door onto a shaft
                # or a gap between rooms is not a way out
                # ... looking the way the door leads: from the room, through the door, onwards
                away = (-normal[0], -normal[1])
                gap_to_wall = _dist(door["at"], q)
                if gap_to_wall > inset:
                    sign = 1.0 if inside(shapes[i].polygon, door["at"]) else -1.0
                    away = (sign * (q[0] - door["at"][0]) / gap_to_wall, sign * (q[1] - door["at"][1]) / gap_to_wall)
                far = (q[0] + away[0] * BEYOND_M / scale, q[1] + away[1] * BEYOND_M / scale)
                near_by = (q[0] + away[0] * inset, q[1] + away[1] * inset)
                outside = room_at(far) is None and not any(
                    _properly_cross(near_by, far, a, b, 0.0)
                    for j, other in enumerate(shapes) if j != i for a, b in _edges(other.polygon))
        for i, *_ in sides:
            rooms[i]["doors"] += 1
        links.append({"at": door["at"], "tag": door["tag"], "sides": sides, "outside": outside})
    if not links:
        result["notes"].append("no_doors_located")
        return result

    # Where a walk ends: a door to the outside, or the door of a stair
    exits: List[Dict[str, Any]] = []
    best: Dict[Tuple[int, int], float] = {}
    came: Dict[Tuple[int, int], Optional[Tuple[int, int]]] = {}
    ends: Dict[Tuple[int, int], int] = {}
    queue: List[Tuple[float, Tuple[int, int]]] = []
    across: Dict[Tuple[int, int], List[Tuple[Tuple[int, int], float]]] = {}
    for link in links:
        sides = link["sides"]
        stairs = [s for s in sides if rooms[s[0]]["stair"]]
        starts = []
        if link["outside"] and not stairs:
            starts, kind = [sides[0]], "outside"
        elif stairs and len(stairs) < len(sides):
            starts, kind = [s for s in sides if s not in stairs], "stair"
        if starts:
            exits.append({"at": _round([link["at"]])[0], "kind": kind, "tag": link["tag"], "room": starts[0][0]})
            for s in starts:
                node = (s[0], s[1])
                best[node], came[node], ends[node] = 0.0, None, len(exits) - 1
                heapq.heappush(queue, (0.0, node))
        elif len(sides) == 2 and not stairs:
            a, b = sides
            gap = _dist(a[2], b[2])
            across.setdefault((a[0], a[1]), []).append(((b[0], b[1]), gap))
            across.setdefault((b[0], b[1]), []).append(((a[0], a[1]), gap))
    result["exits"] = exits
    if not exits:
        result["notes"].append("no_exit_identified")
        return result
    # Two leaves of one entrance are one way out
    ways: List[Dict[str, Any]] = []
    for e in exits:
        if not any(w["room"] == e["room"] and _dist(w["at"], e["at"]) * scale <= SAME_EXIT_M for w in ways):
            ways.append(e)
    result["ways_out"] = len(ways)
    if len(ways) > 1:
        gaps = [_dist(a["at"], b["at"]) * scale for n, a in enumerate(ways) for b in ways[n + 1:]]
        result["exit_separation_m"] = {"min": round(min(gaps), 1), "max": round(max(gaps), 1)}
    for e in exits:
        e.pop("room")

    while queue:
        d, node = heapq.heappop(queue)
        if d > best.get(node, math.inf):
            continue
        room, portal = node
        shape = shapes[room]
        walk, _ = shape.walk_from(portal)
        steps = [((room, other), walk[len(shape.polygon) + other]) for other in range(len(shape.portals)) if other != portal]
        for nxt, cost in steps + across.get(node, []):
            nd = d + cost
            if nd < best.get(nxt, math.inf) - 1e-12:
                best[nxt], came[nxt], ends[nxt] = nd, node, ends[node]
                heapq.heappush(queue, (nd, nxt))

    def route_of(i: int, corner: int, portal: int) -> List[List[float]]:
        shape = shapes[i]
        route = shape.path(portal, corner)[::-1]          # corner -> doorway
        node: Optional[Tuple[int, int]] = (i, portal)
        while node is not None and came.get(node) is not None:
            nxt = came[node]
            if nxt[0] == node[0]:                          # through the same room, around its corners
                route += shapes[node[0]].path(nxt[1], len(shapes[node[0]].polygon) + node[1])[::-1][1:]
            else:                                          # through a door
                route.append(shapes[nxt[0]].portals[nxt[1]])
            node = nxt
        exit_at = exits[ends[(i, portal)]]["at"]
        route.append((exit_at[0], exit_at[1]))
        return _round(route)

    measured: List[Tuple[float, int, int, int]] = []
    for i, (room, shape) in enumerate(zip(rooms, shapes)):
        if room["stair"]:
            continue
        worst = None
        corners = len(shape.polygon)
        reachable = [p for p in range(len(shape.portals)) if (i, p) in best]
        if not reachable:
            continue
        walks = {p: shape.walk_from(p)[0] for p in reachable}
        for corner in range(corners):
            p = min(reachable, key=lambda p: walks[p][corner] + best[(i, p)])
            total = walks[p][corner] + best[(i, p)]
            if worst is None or total > worst[0]:
                worst = (total, corner, p)
        total, corner, portal = worst
        room["escape_m"] = round(total * scale, 1)
        room["inside_m"] = round(walks[portal][corner] * scale, 1)
        measured.append((total, i, corner, portal))

    measured.sort(reverse=True)
    for total, i, corner, portal in measured[:MAX_ROUTES]:
        rooms[i]["route"] = route_of(i, corner, portal)
    if measured:
        i = measured[0][1]
        result["longest_escape"] = {
            "room": rooms[i]["name"], "length_m": rooms[i]["escape_m"], "inside_m": rooms[i]["inside_m"],
            "room_doors": rooms[i]["doors"], "route": rooms[i]["route"],
        }
    unreached = sum(1 for r in rooms if not r["stair"] and "escape_m" not in r)
    if unreached:
        result["notes"].append("rooms_without_a_way_out")
        result["rooms_unreached"] = unreached
    return result
