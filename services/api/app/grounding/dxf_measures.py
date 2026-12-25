"""
Measurements read from a DXF drawing's own geometry and tags.

The annotations on a plan rarely say "door 0.90 m". The sizes live elsewhere:
in the door and window tags that sit inside wall blocks, in the tread lines of
a stair, and in the building data table where a label and its value are two
separate texts on one row. This module reads those, and nothing it cannot
read plainly: no size is inferred from wall geometry.
"""
import math
import re
import unicodedata
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Tuple

# $INSUNITS -> metres per drawing unit. Unknown units are not guessed.
_UNIT_TO_M = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0}

_DOOR_MARKER = re.compile(r"^d marker|door marker|marcaj us", re.I)
_WINDOW_MARKER = re.compile(r"^w marker|window marker|marcaj fereastr", re.I)
_STAIR_BLOCK = re.compile(r"^(stair|scara)", re.I)
_NUMBER = r"(\d+(?:[.,]\d+)?)"
_SIZE = re.compile(_NUMBER + r"\s*[xX×]\s*" + _NUMBER)
# "Lungime de evacuare = 23 m", "Lungimea maxima de evacuare: 18,5 m", "Travel distance 30 m"
_TRAVEL = re.compile(
    r"(?:lungime[a]?(?: maxima)?(?: a caii)? de evacuare|distanta(?: maxima)? de evacuare|travel distance)"
    r"\s*[=:]?\s*" + _NUMBER + r"\s*(mm|cm|ml|m)?\b", re.I)
# "Rampa p = 8%", "panta rampei 10 %", "ramp 1:12 (8.3%)": a ramp named with its slope in percent
_RAMP = re.compile(r"\b(?:ramp[aei]|rampa|ramp)\w*\b[^%]{0,60}?" + _NUMBER + r"\s*%|"
                   r"\b(?:panta|slope|p)\s*[=:]?\s*" + _NUMBER + r"\s*%[^%]{0,40}?\bramp", re.I)
_NOT_FOR_PEOPLE = re.compile(r"\b(auto|garaj|carosabil|parcare|parking|vehicul|car ramp|acoperis|invelitoare|roof)", re.I)
_SILL = re.compile(r"\bhp\s*=?\s*" + _NUMBER, re.I)

# Labels of a building data table, without diacritics, as a row starts.
TABLE_LABELS = (
    "grad de rezistenta la foc", "nivel de stabilitate la foc", "nivel de stabilitate la incendiu",
    "risc de incendiu", "aria construita",
    "clasa de importanta", "categoria de importanta",
    "suprafata construita", "suprafata utila", "suprafata desfasurata",
    "regim de inaltime", "inaltimea cladirii", "numar de persoane", "numar maxim de utilizatori",
    "destinatia",
)


def _plain(text: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", str(text or "")) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.replace("^", " ")).strip()


def _text_of(entity) -> str:
    try:
        if entity.dxftype() == "MTEXT":
            return _plain(entity.plain_text())
        return _plain(entity.dxf.text)
    except Exception:
        return ""


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def block_uses(doc) -> Counter:
    """How many times each block is drawn, counting blocks placed inside other blocks."""
    uses: Counter = Counter()

    def visit(layout, times: int, depth: int) -> None:
        if depth > 8:
            return
        for ins in layout.query("INSERT"):
            name = ins.dxf.name
            uses[name] += times
            block = doc.blocks.get(name)
            if block is not None:
                visit(block, times, depth + 1)

    visit(doc.modelspace(), 1, 0)
    return uses


def _placed_inserts(doc, uses: Counter) -> Iterable[Tuple[Any, int]]:
    """Every block reference with how many times it ends up on the drawing."""
    for ins in doc.modelspace().query("INSERT"):
        yield ins, 1
    for name, times in uses.items():
        block = doc.blocks.get(name)
        if block is None:
            continue
        for ins in block.query("INSERT"):
            yield ins, times


def _marker_texts(doc, ins) -> List[str]:
    block = doc.blocks.get(ins.dxf.name)
    texts = [_text_of(e) for e in block.query("MTEXT TEXT")] if block is not None else []
    texts += [_plain(a.dxf.text) for a in getattr(ins, "attribs", [])]
    return [t for t in texts if t]


def marker_of(doc, ins) -> Optional[Dict[str, Any]]:
    """The door or window tag a block reference stands for, or None: {"kind", "tag", "texts"}."""
    label = f"{ins.dxf.name} {ins.dxf.get('layer', '')}"
    is_door, is_window = bool(_DOOR_MARKER.search(label)), bool(_WINDOW_MARKER.search(label))
    if not (is_door or is_window):
        return None
    texts = _marker_texts(doc, ins)
    tag = next((t for t in texts if re.search(r"[A-Za-z]", t) and not _SILL.search(t)
                and not _SIZE.search(t)), None)
    return {"kind": "door" if is_door else "window", "tag": tag, "texts": texts}


def read_openings(doc, uses: Optional[Counter] = None) -> Dict[str, List[Dict[str, Any]]]:
    """
    Doors and windows as tagged on the plan: {"doors": [...], "windows": [...]}.

    A door tag reads like "Ui4" + "1.00 x 2.10" (width x height, metres).
    A window tag lists its two sizes and, often, a sill height "hp 0.90".
    Equal tags are merged with a count.
    """
    uses = uses if uses is not None else block_uses(doc)
    doors: Dict[tuple, Dict[str, Any]] = {}
    windows: Dict[tuple, Dict[str, Any]] = {}

    for ins, times in _placed_inserts(doc, uses):
        marker = marker_of(doc, ins)
        if marker is None:
            continue
        is_door, tag, texts = marker["kind"] == "door", marker["tag"], marker["texts"]
        joined = " | ".join(texts)
        size = _SIZE.search(joined)
        sill = _SILL.search(joined)

        if is_door:
            if not size:
                continue
            item = {"tag": tag, "width_m": _num(size.group(1)), "height_m": _num(size.group(2))}
            bucket = doors
        else:
            if size:
                sizes = [_num(size.group(1)), _num(size.group(2))]
            else:
                sizes = [_num(t) for t in texts if re.fullmatch(_NUMBER, t)][:2]
            if len(sizes) != 2:
                continue
            item = {"tag": tag, "sizes_m": sizes, "sill_m": _num(sill.group(1)) if sill else None}
            bucket = windows

        key = tuple(sorted((k, str(v)) for k, v in item.items()))
        if key in bucket:
            bucket[key]["count"] += times
        else:
            bucket[key] = {**item, "count": times}

    return {"doors": list(doors.values()), "windows": list(windows.values())}


def _segment_lengths(block) -> List[float]:
    out = []
    for line in block.query("LINE"):
        s, e = line.dxf.start, line.dxf.end
        out.append(math.hypot(e.x - s.x, e.y - s.y))
    for pl in block.query("LWPOLYLINE"):
        pts = list(pl.get_points("xy"))
        out += [math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:])]
    return out


def _most_common(lengths_m: List[float], low: float, high: float, at_least: int) -> Optional[Tuple[float, int]]:
    counts = Counter(round(v, 2) for v in lengths_m if low <= v <= high)
    if not counts:
        return None
    value, n = counts.most_common(1)[0]
    return (value, n) if n >= at_least else None


def read_stairs(doc, uses: Optional[Counter] = None) -> List[Dict[str, Any]]:
    """
    Flight width and tread depth of each stair drawn as a block.

    A stair in plan is a run of parallel tread lines: their common length is
    the flight width, and the short edges between them are the tread depth.
    Skipped when the drawing does not state its units.
    """
    scale = _UNIT_TO_M.get(doc.header.get("$INSUNITS", 0))
    if not scale:
        return []
    uses = uses if uses is not None else block_uses(doc)
    stairs = []
    for name in sorted(n for n in uses if _STAIR_BLOCK.search(n)):
        block = doc.blocks.get(name)
        if block is None:
            continue
        lengths = [v * scale for v in _segment_lengths(block)]
        width = _most_common(lengths, 0.6, 3.0, at_least=5)
        if not width:
            continue
        going = _most_common(lengths, 0.2, 0.45, at_least=5)
        stairs.append({
            "name": name,
            "flight_width_m": width[0],
            "lines_measured": width[1],
            "tread_depth_m": going[0] if going else None,
        })
    return stairs


def read_table(doc) -> List[Dict[str, str]]:
    """
    Label and value pairs of the building data table, e.g.
    {"label": "Grad de rezistenta la foc", "value": "II"}.

    The value is the nearest text to the right of a known label on its row.
    """
    texts = []
    for e in doc.modelspace().query("MTEXT TEXT"):
        text = _text_of(e)
        if not text:
            continue
        pos = e.dxf.get("insert")
        if pos is None:
            continue
        height = e.dxf.get("char_height", None) if e.dxftype() == "MTEXT" else e.dxf.get("height", None)
        texts.append({"text": text, "x": pos.x, "y": pos.y, "h": float(height or 0)})

    def is_label(t: str) -> bool:
        return t.lower().startswith(TABLE_LABELS)

    pairs, seen = [], set()
    for label in texts:
        if not is_label(label["text"]):
            continue
        reach = max(label["h"], 1.0) * 1.2
        row = [t for t in texts if t is not label and t["x"] > label["x"]
               and abs(t["y"] - label["y"]) <= reach and not is_label(t["text"]) and len(t["text"]) <= 40]
        if not row:
            continue
        value = min(row, key=lambda t: t["x"] - label["x"])["text"]
        key = (label["text"].lower(), value.lower())
        if key not in seen:
            seen.add(key)
            pairs.append({"label": label["text"], "value": value})
    return pairs


def read_travel_distances(doc) -> List[Dict[str, Any]]:
    """
    Escape lengths as the designer noted them: {"value_m": 23.0, "text": "Lungime de evacuare = 23 m"}.
    Only a note that says what the number is counts; a bare dimension is not read as one.
    """
    notes, seen = [], set()
    for e in doc.modelspace().query("MTEXT TEXT"):
        text = _text_of(e)
        for found in _TRAVEL.finditer(_plain(text)) if text else ():
            metres = _num(found.group(1)) * {"mm": 0.001, "cm": 0.01}.get((found.group(2) or "m").lower(), 1.0)
            if (metres, text) not in seen:
                seen.add((metres, text))
                notes.append({"value_m": round(metres, 3), "text": text})
    return notes


def read_ramps(doc) -> List[Dict[str, Any]]:
    """
    Ramp slopes as the designer noted them: {"slope_pct": 8.0, "text": "Rampa acces p=8%"}.
    Only a note that names a ramp counts, and not one for cars or a roof slope.
    """
    notes, seen = [], set()
    for e in doc.modelspace().query("MTEXT TEXT"):
        text = _text_of(e)
        if not text or _NOT_FOR_PEOPLE.search(text):
            continue
        for found in _RAMP.finditer(text):
            slope = _num(found.group(1) or found.group(2))
            if 0 < slope <= 100 and (slope, text) not in seen:
                seen.add((slope, text))
                notes.append({"slope_pct": round(slope, 2), "text": text[:120]})
    return notes


def _geometry(doc) -> Dict[str, Any]:
    """Room areas, exits and escape lengths (app.grounding.dxf_geometry); never fails a reading."""
    try:
        from app.grounding.dxf_geometry import read_geometry
        return read_geometry(doc)
    except Exception:
        import logging
        logging.getLogger(__name__).warning("The plan's geometry could not be measured", exc_info=True)
        return {"notes": ["not_measured"]}


def read_measures(doc) -> Dict[str, Any]:
    """Everything this module reads, in the shape stored with the parsed file."""
    uses = block_uses(doc)
    openings = read_openings(doc, uses)
    return {
        "doors": openings["doors"],
        "windows": openings["windows"],
        "stairs": read_stairs(doc, uses),
        "building_data": read_table(doc),
        "travel_distances": read_travel_distances(doc),
        "ramps": read_ramps(doc),
        "geometry": _geometry(doc),
    }
