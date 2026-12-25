"""
A drawing as the browser shows it: the plan as an image, and where things on it are.

Positions are fractions of the image, (0, 0) at the top left and (1, 1) at the
bottom right, so a pin can be placed whatever size the image is shown at.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.grounding.dxf_measures import _STAIR_BLOCK, marker_of
from app.grounding.evidence import clean_cad_text, strip_diacritics

VIEW_VERSION = 3
PAGE_WIDTH_MM = 420.0          # line weights are drawn as on an A3 sheet
FILL_ALPHA = "38"              # opacity of solid fills, as two hex digits (about 22%)
MAX_TEXTS = 20000
MAX_DEPTH = 6
MAX_POINTS = 12                # pins shown for one finding

Window = Tuple[float, float, float, float]


def norm(text: Any) -> str:
    return re.sub(r"\s+", " ", strip_diacritics(clean_cad_text(text)).lower()).strip()


# --- the part of model space that holds the plan -----------------------------

def _largest_cluster(values: List[Tuple[float, int]]) -> List[int]:
    """
    Indices of the densest run of values. Drawings often keep a legend, a key
    plan or leftovers far from the plan; a gap wider than twice the middle
    half of the values separates them.
    """
    if not values:
        return []
    values = sorted(values)
    only = [v for v, _ in values]
    iqr = only[(3 * (len(only) - 1)) // 4] - only[(len(only) - 1) // 4]
    gap = 2 * iqr
    if gap <= 0:
        return [i for _, i in values]
    runs, run = [], [values[0]]
    for prev, cur in zip(values, values[1:]):
        if cur[0] - prev[0] > gap:
            runs.append(run)
            run = []
        run.append(cur)
    runs.append(run)
    return [i for _, i in max(runs, key=len)]


def plan_window(doc) -> Optional[Window]:
    """The rectangle (x0, y0, x1, y1), in drawing units, that holds the plan."""
    from ezdxf import bbox

    cache = bbox.Cache()
    boxes = []
    for entity in doc.modelspace():
        try:
            box = bbox.extents([entity], fast=True, cache=cache)
        except Exception:
            continue
        if box.has_data:
            boxes.append((box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y))
    if not boxes:
        return None

    keep = list(range(len(boxes)))
    for lo, hi in ((0, 2), (1, 3)):
        keep = _largest_cluster([((boxes[i][lo] + boxes[i][hi]) / 2, i) for i in keep])
    centres_x = [(boxes[i][0] + boxes[i][2]) / 2 for i in keep]
    centres_y = [(boxes[i][1] + boxes[i][3]) / 2 for i in keep]
    span = max(max(centres_x) - min(centres_x), max(centres_y) - min(centres_y), 1e-9)

    # An entity far larger than the plan (a stray hatch or line) must not stretch the window.
    sized = [boxes[i] for i in keep if max(boxes[i][2] - boxes[i][0], boxes[i][3] - boxes[i][1]) <= 1.5 * span]
    if not sized:
        sized = [boxes[i] for i in keep]
    x0, y0 = min(b[0] for b in sized), min(b[1] for b in sized)
    x1, y1 = max(b[2] for b in sized), max(b[3] for b in sized)
    pad = 0.02 * max(x1 - x0, y1 - y0)
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    return (x0 - pad, y0 - pad, x1 + pad, y1 + pad)


def to_image(window: Window, x: float, y: float) -> Optional[List[float]]:
    """Drawing coordinates -> fractions of the image; None when outside it."""
    x0, y0, x1, y1 = window
    u, v = (x - x0) / (x1 - x0), (y1 - y) / (y1 - y0)
    if not (0 <= u <= 1 and 0 <= v <= 1):
        return None
    return [round(u, 5), round(v, 5)]


# --- the image ---------------------------------------------------------------

def _wash_fills(entity, properties) -> None:
    """
    Draw solid fills as a light wash. A fill chosen for a black CAD screen (a
    near-black footprint, say) would otherwise cover the lines under it on white.
    """
    if entity.dxftype() in ("HATCH", "MPOLYGON", "SOLID") and len(properties.color) == 7:
        properties.color = properties.color + FILL_ALPHA


def _repair_mtext(doc) -> None:
    """
    Mend formatting codes some exporters write short ("\\A1" without its
    semicolon, "\\H.66x;" without the zero), which would otherwise be drawn
    as stray characters. Only the copy in memory changes.
    """
    layouts = [doc.modelspace()] + list(doc.blocks)
    for layout in layouts:
        for entity in layout.query("MTEXT"):
            try:
                text = entity.text
                mended = re.sub(r"\\A([012])(?!;)", r"\\A\1;", text)
                mended = re.sub(r"\\([HW])\.(\d)", r"\\\g<1>0.\2", mended)
                if mended != text:
                    entity.text = mended
            except Exception:
                continue


def render_svg(doc, window: Window) -> str:
    """
    The plan inside the window as an SVG, in the drawing's own colours on white.

    Colours matter: large pale fills (a road, the building footprint) would
    cover the plan if everything were drawn black.
    """
    from ezdxf.addons.drawing import Frontend, RenderContext, layout, svg
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
    from ezdxf.math import BoundingBox2d

    x0, y0, x1, y1 = window
    backend = svg.SVGBackend()
    config = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.COLOR)
    _repair_mtext(doc)
    frontend = Frontend(RenderContext(doc), backend, config=config)
    frontend.push_property_override_function(_wash_fills)
    frontend.draw_layout(doc.modelspace())
    page = layout.Page(PAGE_WIDTH_MM, PAGE_WIDTH_MM * (y1 - y0) / (x1 - x0), layout.Units.mm,
                       margins=layout.Margins.all(0))
    return backend.get_string(
        page,
        settings=layout.Settings(fit_page=True, crop_at_margins=True),
        render_box=BoundingBox2d([(x0, y0), (x1, y1)]),
    )


# --- where things are --------------------------------------------------------

def _text_of(entity) -> str:
    try:
        return entity.text if entity.dxftype() == "MTEXT" else entity.dxf.text
    except Exception:
        return ""


def _walk(doc, layout, matrix, depth: int) -> Iterable[Tuple[Any, Any, Any]]:
    """Every text and block reference with its position in model space: (entity, point, matrix)."""
    for entity in layout:
        kind = entity.dxftype()
        if kind in ("TEXT", "MTEXT"):
            point = entity.dxf.get("insert")
            if point is not None:
                yield entity, (matrix.transform(point) if matrix is not None else point), matrix
        elif kind == "INSERT":
            point = entity.dxf.get("insert")
            if point is None:
                continue
            try:
                own = entity.matrix44()
            except Exception:
                continue
            world = own if matrix is None else own * matrix
            yield entity, (matrix.transform(point) if matrix is not None else point), world
            for attrib in getattr(entity, "attribs", []):
                at = attrib.dxf.get("insert")
                if at is not None:
                    yield attrib, (matrix.transform(at) if matrix is not None else at), matrix
            block = doc.blocks.get(entity.dxf.name)
            if block is not None and depth < MAX_DEPTH:
                yield from _walk(doc, block, world, depth + 1)


def locate(doc, window: Window) -> Dict[str, List[Dict[str, Any]]]:
    """
    Where the texts, door and window tags and stairs are on the image:
    {"texts": [{"text", "at"}], "doors": [{"tag", "at"}], "windows": [...], "stairs": [{"name", "at"}]}
    """
    from ezdxf import bbox

    found: Dict[str, List[Dict[str, Any]]] = {"texts": [], "doors": [], "windows": [], "stairs": []}
    found["window"] = [float(v) for v in window]     # so a place given in drawing units can be put on the image
    stair_centres: Dict[str, Any] = {}

    for entity, point, matrix in _walk(doc, doc.modelspace(), None, 0):
        at = to_image(window, point[0], point[1])
        kind = entity.dxftype()
        if kind != "INSERT":
            text = norm(_text_of(entity))
            if at and text and len(found["texts"]) < MAX_TEXTS:
                found["texts"].append({"text": text[:400], "at": at})
            continue

        marker = marker_of(doc, entity)
        if marker and marker["tag"] and at:
            found["doors" if marker["kind"] == "door" else "windows"].append({"tag": marker["tag"], "at": at})

        name = entity.dxf.name
        if _STAIR_BLOCK.search(name):
            if name not in stair_centres:
                block = doc.blocks.get(name)
                box = bbox.extents(block, fast=True) if block is not None else None
                stair_centres[name] = box.center if box is not None and box.has_data else None
            centre = stair_centres[name]
            if centre is not None:
                world = matrix.transform(centre)
                at = to_image(window, world[0], world[1])
            if at:
                found["stairs"].append({"name": name, "at": at})
    return found


def build_view(doc) -> Optional[Dict[str, Any]]:
    """Everything the browser needs for one drawing, or None when nothing is drawn."""
    window = plan_window(doc)
    if window is None:
        return None
    x0, y0, x1, y1 = window
    return {
        "version": VIEW_VERSION,
        "aspect": round((x1 - x0) / (y1 - y0), 5),
        "svg": render_svg(doc, window),
        "index": locate(doc, window),
        "measured": measured(doc, window),
    }


def measured(doc, window: Window) -> Optional[Dict[str, Any]]:
    """
    What was measured on the plan's geometry, placed on the image: how many
    rooms, their area, where the ways out are and the longest walk to one.
    None when the plan has no room outlines to measure.
    """
    try:
        from app.grounding.dxf_geometry import read_geometry
        geometry = read_geometry(doc)
    except Exception:
        return None
    if not geometry.get("rooms"):
        return None

    def line(points: Any) -> List[List[float]]:
        return [at for at in (to_image(window, float(p[0]), float(p[1])) for p in points or []) if at]

    longest = geometry.get("longest_escape") or {}
    return {
        "rooms": len(geometry["rooms"]),
        "floor_area_m2": geometry.get("floor_area_m2"),
        "built_area_m2": geometry.get("built_area_m2"),
        "ways_out": geometry.get("ways_out") or 0,
        "exits": line(e["at"] for e in geometry.get("exits") or []),
        "rooms_unreached": geometry.get("rooms_unreached") or 0,
        "longest": {"room": longest.get("room"), "length_m": longest.get("length_m"),
                    "route": line(longest.get("route"))} if longest.get("length_m") is not None else None,
    }


# --- pins for a finding ------------------------------------------------------

def _same_text(a: str, b: str) -> bool:
    """Equal, or one is the other cut short (parsers truncate long notes)."""
    shorter, longer = sorted((a, b), key=len)
    return shorter == longer or (len(shorter) >= 8 and longer.startswith(shorter))


def _contains(text: str, part: str) -> bool:
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(part) + r"(?![a-z0-9])", text))


def place(marks: List[Dict[str, Any]], index: Dict[str, List[Dict[str, Any]]]) -> Tuple[List[List[float]], int]:
    """
    Points for what a finding refers to, and how many more were left out.

    A mark is {"text": "..."} (an annotation, word for word), {"text": "...",
    "contains": True} (a label inside longer texts), {"door": "Ui4"},
    {"window": "F2"}, {"stairs": True}, {"at": [x, y]} (a place in drawing
    units) or {"route": [[x, y], ...]} (a walk, pinned where it starts).
    """
    window = index.get("window")
    points: List[List[float]] = []

    def add(at: List[float]) -> None:
        if at not in points:
            points.append(at)

    for mark in marks or []:
        if not isinstance(mark, dict):
            continue
        if mark.get("text"):
            wanted = norm(mark["text"])
            if not wanted:
                continue
            for item in index.get("texts") or []:
                if _contains(item["text"], wanted) if mark.get("contains") else _same_text(item["text"], wanted):
                    add(item["at"])
        for key, group in (("door", "doors"), ("window", "windows")):
            if mark.get(key):
                tag = str(mark[key]).strip().upper()
                for item in index.get(group) or []:
                    if str(item["tag"]).strip().upper() == tag:
                        add(item["at"])
        if mark.get("stairs"):
            for item in index.get("stairs") or []:
                add(item["at"])
        spot = mark.get("at") or (mark.get("route") or [None])[0]
        if spot and window:
            at = to_image(tuple(window), float(spot[0]), float(spot[1]))
            if at:
                add(at)
    return points[:MAX_POINTS], max(0, len(points) - MAX_POINTS)


def routes(marks: List[Dict[str, Any]], index: Dict[str, Any]) -> List[List[List[float]]]:
    """The walks a finding refers to, as lines on the image."""
    window = index.get("window")
    lines: List[List[List[float]]] = []
    for mark in marks or []:
        if not window or not isinstance(mark, dict) or not mark.get("route"):
            continue
        line = [to_image(tuple(window), float(p[0]), float(p[1])) for p in mark["route"]]
        line = [p for p in line if p]
        if len(line) > 1 and len(lines) < 3:
            lines.append(line)
    return lines


def drawing_name(file_name: Any) -> str:
    """'A.05 PLAN.dwg' and 'A.05 PLAN.dxf' are one drawing."""
    return re.sub(r"\.[A-Za-z0-9]{2,4}$", "", str(file_name or "")).strip().lower()


def marks_of(evidence: Any, drawing: str, known: Iterable[str] = ()) -> List[Dict[str, Any]]:
    """
    What a saved finding refers to on one drawing.

    A model finding points at the facts it cites: a fact carries its own marks
    (a door tag, the stairs) or is an annotation, found by its text. A rule
    finding carries marks; they count for the drawing it names, or for every
    drawing when it names none.
    """
    if not isinstance(evidence, dict):
        return []
    marks: List[Dict[str, Any]] = []
    for fact in evidence.get("facts") or []:
        if isinstance(fact, dict) and drawing_name(fact.get("file")) == drawing:
            marks.extend(fact.get("marks") or [{"text": fact.get("text")}])

    own = evidence.get("marks") or []
    if own:
        named = drawing_name(str(evidence.get("location") or "").split(" · ")[0])
        if named == drawing or named not in set(known):
            marks.extend(own)
    return marks
