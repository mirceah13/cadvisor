"""
Turn parsed drawing metadata into a flat list of facts the model can point at.

A fact is one thing that was actually read from a file: a room label, a fire
rating written on the plan, an annotated travel distance. Every fact gets a
stable id (E1, E2, ...) so a finding can say exactly which ones it rests on.
"""
from app.core.i18n import tr
import re
import unicodedata
from typing import Any, Dict, Iterable, List, Optional

# Kinds of fact, in the order they are listed for the model.
KINDS = (
    "building", "evacuation", "fire_rating", "stairs", "door", "room",
    "dimension", "structure", "annotation",
)

# Which kinds matter for which check. A check never sees unrelated facts.
CHECK_KINDS: Dict[str, tuple] = {
    "fire_safety": ("evacuation", "fire_rating", "stairs", "door", "room", "structure", "building"),
    "accessibility": ("door", "stairs", "room", "dimension", "evacuation", "building"),
    "general_compliance": ("room", "dimension", "stairs", "door", "structure", "building"),
    "residential_code": ("room", "dimension", "stairs", "door", "building"),
    "commercial_code": ("room", "dimension", "stairs", "door", "evacuation", "building"),
    "electrical_code": ("annotation", "room"),
    "plumbing_code": ("annotation", "room"),
    "mechanical_code": ("annotation", "room"),
}

_FIRE_RATING = re.compile(r"\b(REI|REW|EI|EW|RE|R|E)\s?-?\s?(15|20|30|45|60|90|120|180|240)\b(\s?-?\s?[CS]\w*)?", re.I)
_MEASURE = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:mm|cm|m2|mp|m²|m)\b", re.I)
_STAIRS = re.compile(r"\b(trepte|treapta|scara|scari|rampa|stair|step|riser)", re.I)
_DOOR = re.compile(r"\b(usa|usi|door)\b", re.I)
_EVACUATION = re.compile(r"\b(evacuare|evacuation|iesire|exit|egress)", re.I)


def strip_diacritics(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def clean_cad_text(text: Any) -> str:
    """Remove AutoCAD MTEXT formatting codes, leaving what a person reads on the plan."""
    s = str(text or "")
    s = re.sub(r"\\S([^;^/#]*)[\^/#]([^;]*);", r"\1\2", s)   # stacked text: \S2^ ; -> 2
    s = re.sub(r"\\[fFHWQTCApL][^;\\{}]*;", "", s)            # \fArial|b0;  \H0.66x;  \A1;
    s = re.sub(r"\\p[^;]*;", "", s)                           # paragraph settings
    s = s.replace("\\P", " ").replace("\\~", " ")
    s = re.sub(r"\\[LlOoKk]", "", s)
    s = re.sub(r"\\[A-Za-z][^;\\{} ]*$", "", s)                # a code cut off by truncation
    s = re.sub(r"\^[IJM]", " ", s)                            # ^I is a tab, ^J and ^M line ends
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", s).strip()


def classify(text: str) -> str:
    """Pick the kind for a free-text annotation."""
    plain = strip_diacritics(text)
    if _EVACUATION.search(plain):
        return "evacuation"
    if _FIRE_RATING.search(plain):
        return "fire_rating"
    if _STAIRS.search(plain):
        return "stairs"
    if _DOOR.search(plain):
        return "door"
    if _MEASURE.search(plain):
        return "dimension"
    return "annotation"


def _fact(kind: str, text: str, file: str, layer: Optional[str] = None, **extra) -> Dict[str, Any]:
    fact = {"kind": kind, "text": text, "file": file, "layer": layer or None}
    fact.update({k: v for k, v in extra.items() if v is not None})
    return fact


def _annotations(data: Dict[str, Any]) -> Iterable[Dict[str, Any]]:
    """Text annotations come in two shapes, depending on which parser read the file."""
    block = data.get("text_annotations") or {}
    if not isinstance(block, dict):
        return []
    out = []
    for item in block.get("items") or []:
        if isinstance(item, dict):
            out.append({"text": item.get("text"), "layer": item.get("layer")})
    for item in block.get("sample_texts") or []:
        if isinstance(item, dict):
            out.append({"text": item.get("content") or item.get("text"), "layer": item.get("layer")})
    return out


def _facts_for_file(file_name: str, data: Dict[str, Any]) -> List[Dict[str, Any]]:
    facts: List[Dict[str, Any]] = []

    for item in data.get("evacuation") or []:
        if isinstance(item, dict) and item.get("text"):
            facts.append(_fact(
                "evacuation", clean_cad_text(item["text"]), file_name, item.get("layer"),
                value=item.get("value"), unit=item.get("unit"), measure=item.get("type"),
            ))

    fire = data.get("fire_elements") or {}
    for item in (fire.get("items") if isinstance(fire, dict) else None) or []:
        if not isinstance(item, dict):
            continue
        label = item.get("text") or item.get("rating") or item.get("class")
        if label:
            facts.append(_fact("fire_rating", clean_cad_text(label), file_name, item.get("layer")))

    rooms = data.get("rooms") or {}
    for room in (rooms.get("rooms") if isinstance(rooms, dict) else None) or []:
        if not isinstance(room, dict) or not room.get("name"):
            continue
        parts = [tr("Room '{name}'", name=clean_cad_text(room['name']))]
        if room.get("height_m") is not None:
            parts.append(tr("clear height {height} m", height=room['height_m']))
        if room.get("area_sqm") is not None:
            parts.append(tr("area {area} m²", area=room['area_sqm']))
        if room.get("floor_covering"):
            parts.append(tr("floor finish: {finish}", finish=clean_cad_text(room['floor_covering'])))
        facts.append(_fact("room", ", ".join(parts), file_name, room.get("layer"),
                           value=room.get("height_m"), unit="m" if room.get("height_m") is not None else None,
                           marks=[{"text": room["name"]}]))

    facts.extend(_measure_facts(file_name, data.get("measures")))

    for item in _annotations(data):
        text = clean_cad_text(item.get("text"))
        # Skip empty labels and unfilled title-block placeholders such as "#LayID"
        if len(text) < 2 or text.startswith("#") or not re.search(r"[A-Za-z0-9]", text):
            continue
        facts.append(_fact(classify(text), text, file_name, item.get("layer")))

    structure = data.get("structural_elements") or {}
    if isinstance(structure, dict):
        for name in ("beams", "slabs", "columns", "walls"):
            block = structure.get(name)
            count = block.get("count") if isinstance(block, dict) else (len(block) if isinstance(block, list) else block)
            if isinstance(count, (int, float)) and count:
                facts.append(_fact("structure", tr("{count} {elements} modelled", count=int(count), elements=tr(name)),
                                   file_name, value=int(count)))

    return facts


def _times(count: Any) -> str:
    return tr(", {count} on this drawing", count=int(count)) if isinstance(count, (int, float)) and count > 1 else ""


def _measure_facts(file_name: str, measures: Any) -> List[Dict[str, Any]]:
    """
    Sizes read from the drawing's own tags and geometry (app.grounding.dxf_measures).

    Each fact states one length with its unit, so a regulation limit can be
    compared with it in code; the other size of a door is given without a unit.
    """
    if not isinstance(measures, dict):
        return []
    facts: List[Dict[str, Any]] = []

    for door in measures.get("doors") or []:
        if not isinstance(door, dict) or door.get("width_m") is None:
            continue
        tag = f" {door['tag']}" if door.get("tag") else ""
        height = tr(", height {height:.2f}", height=door['height_m']) if door.get("height_m") is not None else ""
        facts.append(_fact(
            "door", tr("Door{tag}: width {width:.2f} m as tagged on the plan{height}{times}",
                       tag=tag, width=door['width_m'], height=height, times=_times(door.get('count'))),
            file_name, tr("door tags"), value=door["width_m"], unit="m", measure="door_width",
            marks=[{"door": door["tag"]}] if door.get("tag") else None,
        ))

    for stair in measures.get("stairs") or []:
        if not isinstance(stair, dict) or stair.get("flight_width_m") is None:
            continue
        facts.append(_fact(
            "stairs", tr("Stair flight width {width:.2f} m, measured from the treads drawn on the plan",
                         width=stair['flight_width_m']),
            file_name, tr("stair geometry"), value=stair["flight_width_m"], unit="m", measure="stair_flight_width",
            marks=[{"stairs": True}],
        ))
        if stair.get("tread_depth_m"):
            facts.append(_fact(
                "stairs", tr("Stair tread depth {depth:.0f} cm, measured from the treads drawn on the plan",
                             depth=stair['tread_depth_m'] * 100),
                file_name, tr("stair geometry"), value=stair["tread_depth_m"], unit="m", measure="stair_tread_depth",
                marks=[{"stairs": True}],
            ))

    for window in measures.get("windows") or []:
        sizes = window.get("sizes_m") if isinstance(window, dict) else None
        if not sizes or len(sizes) != 2:
            continue
        tag = f" {window['tag']}" if window.get("tag") else ""
        sill = tr(", sill height {sill:.2f} m", sill=window['sill_m']) if window.get("sill_m") is not None else ""
        facts.append(_fact(
            "dimension", tr("Window{tag}: tagged {a:.2f} x {b:.2f}{sill}{times}",
                            tag=tag, a=sizes[0], b=sizes[1], sill=sill, times=_times(window.get('count'))),
            file_name, tr("window tags"), marks=[{"window": window["tag"]}] if window.get("tag") else None,
        ))

    for row in measures.get("building_data") or []:
        if isinstance(row, dict) and row.get("label") and row.get("value"):
            facts.append(_fact("building", f"{row['label']}: {row['value']}", file_name, tr("building data table")))

    facts.extend(_geometry_facts(file_name, measures.get("geometry")))
    return facts


def _geometry_facts(file_name: str, geometry: Any) -> List[Dict[str, Any]]:
    """What was measured on the plan's own geometry (app.grounding.dxf_geometry), a few facts for the whole plan."""
    if not isinstance(geometry, dict) or not geometry.get("rooms"):
        return []
    source = tr("plan geometry")
    facts = [_fact("building", tr("{count} room outlines on the plan, {area:.0f} m² of floor area in all",
                                  count=len(geometry["rooms"]), area=geometry.get("floor_area_m2") or 0),
                   file_name, source, value=geometry.get("floor_area_m2"), unit="m²", measure="floor_area")]
    if geometry.get("built_area_m2"):
        facts.append(_fact("building", tr("Built area {area:.0f} m², measured from the building outline",
                                          area=geometry["built_area_m2"]),
                           file_name, source, value=geometry["built_area_m2"], unit="m²", measure="built_area"))
    longest = geometry.get("longest_escape")
    if isinstance(longest, dict) and longest.get("length_m") is not None:
        facts.append(_fact(
            "evacuation",
            tr("Longest escape length measured on the plan: {length:.1f} m, from room {room} to the nearest of "
               "{ways} way(s) out found; {inside:.1f} m of it is inside the room. Measured straight across empty "
               "rooms, so the real route is not shorter",
               length=longest["length_m"], room=longest.get("room") or "-", ways=geometry.get("ways_out") or 0,
               inside=longest.get("inside_m") or 0),
            file_name, source, value=longest["length_m"], unit="m", measure="escape_length",
            marks=[{"route": longest["route"]}] if longest.get("route") else None,
        ))
    apart = geometry.get("exit_separation_m")
    if isinstance(apart, dict) and apart.get("max") is not None:
        facts.append(_fact("evacuation", tr("The ways out found on the plan are between {low:.1f} and {high:.1f} m apart",
                                            low=apart["min"], high=apart["max"]),
                           file_name, source, value=apart["max"], unit="m", measure="exit_separation"))
    return facts


def _drawing(file_name: str) -> str:
    """'A.05 PLAN.dwg' and 'A.05 PLAN.dxf' are the same drawing in two formats."""
    return re.sub(r"\.[A-Za-z0-9]{2,4}$", "", file_name).strip().lower()


DECLARED_SOURCE = "Declared by the submitter"


def declared_facts(declared: Any) -> List[Dict[str, Any]]:
    """
    What the submitter stated about the building (Submission.declared) as facts.

    They are marked as declared in their text and their source, so a finding
    that rests on one says so. An unanswered question produces no fact.
    """
    if not isinstance(declared, dict):
        return []
    d = declared
    out: List[Dict[str, Any]] = []

    def add(kind: str, text: str, **extra) -> None:
        out.append(_fact(kind, tr("Declared: {text}", text=text), tr(DECLARED_SOURCE), source="declared", **extra))

    if str(d.get("building_use") or "").strip():
        add("building", tr("building use: {use}", use=str(d['building_use']).strip()))
    if isinstance(d.get("building_height_m"), (int, float)):
        add("building", tr("building height {height:g} m", height=float(d['building_height_m'])),
            value=float(d["building_height_m"]), unit="m")
    if isinstance(d.get("sprinklers"), bool):
        add("building", tr("the building has sprinklers") if d["sprinklers"] else tr("the building has no sprinklers"))
    if isinstance(d.get("occupants_floor"), int):
        add("evacuation", tr("{count} people use this floor", count=d['occupants_floor']), value=d["occupants_floor"])
    if isinstance(d.get("occupants_building"), int):
        add("evacuation", tr("{count} people use the building", count=d['occupants_building']), value=d["occupants_building"])
    if isinstance(d.get("exits_floor"), int):
        add("evacuation", tr("{count} exits from this floor", count=d['exits_floor']), value=d["exits_floor"])
    if isinstance(d.get("escape_stairs"), int):
        add("evacuation", tr("{count} stairs serve as escape stairs", count=d['escape_stairs']), value=d["escape_stairs"])
    tags = [t.strip() for t in re.split(r"[,;]", str(d.get("escape_doors") or "")) if t.strip()]
    if tags:
        add("evacuation", tr("doors on the escape route: {tags}", tags=", ".join(tags[:30])))
    return out


def build_evidence(files: List[Dict[str, Any]], declared: Any = None) -> List[Dict[str, Any]]:
    """
    files: [{"file_name": ..., "data": <parsed metadata>}]
    declared: what the submitter stated about the building, if anything

    Returns facts with ids E1..En. A text repeated on one drawing is kept once
    with a count. The same drawing uploaded in two formats is not counted twice,
    and where one parser cut a text short the longer reading wins.
    """
    by_drawing: Dict[tuple, List[Dict[str, Any]]] = {}
    for f in files:
        data = f.get("data") or {}
        if not isinstance(data, dict):
            continue
        name = f.get("file_name") or "unknown"
        seen_in_file: Dict[str, Dict[str, Any]] = {}
        for fact in _facts_for_file(name, data):
            norm = strip_diacritics(fact["text"]).lower()
            group = by_drawing.setdefault((_drawing(name), fact["kind"]), [])

            if (fact["kind"], norm) in seen_in_file:          # repeated within this file
                seen_in_file[(fact["kind"], norm)]["count"] += 1
                continue

            twin = None                                        # same text from the other format
            for other in group:
                if other["file"] == name:
                    continue
                other_norm = other["_norm"]
                shorter, longer = sorted((norm, other_norm), key=len)
                if shorter == longer or (len(shorter) >= 8 and longer.startswith(shorter)):
                    twin = other
                    break
            if twin:
                if len(norm) > len(twin["_norm"]):
                    twin.update({"text": fact["text"], "_norm": norm})
                seen_in_file[(fact["kind"], norm)] = twin
                continue

            entry = {**fact, "count": 1, "_norm": norm}
            group.append(entry)
            seen_in_file[(fact["kind"], norm)] = entry

    ordered = [fact for group in by_drawing.values() for fact in group]
    ordered += [{**fact, "count": 1} for fact in declared_facts(declared)]
    ordered.sort(key=lambda x: KINDS.index(x["kind"]))
    for i, fact in enumerate(ordered, 1):
        fact.pop("_norm", None)
        fact["id"] = f"E{i}"
    return ordered


def select_for_check(facts: List[Dict[str, Any]], check_type: str, limit: int = 60) -> List[Dict[str, Any]]:
    """The facts a given check gets to see, most specific kinds first."""
    kinds = CHECK_KINDS.get(check_type, KINDS)
    chosen = [f for f in facts if f["kind"] in kinds]
    chosen.sort(key=lambda x: kinds.index(x["kind"]))
    return chosen[:limit]


def format_fact(fact: Dict[str, Any], where: bool = False) -> str:
    """One line per fact. The model gets the short form; file and layer are for people."""
    times = f" (x{fact['count']})" if fact.get("count", 1) > 1 else ""
    line = f"[{fact['id']}] {fact['text']}{times}"
    if where:
        line += " — " + fact["file"] + (f", layer {fact['layer']}" if fact.get("layer") else "")
    return line


# What to look up in the regulations for each kind of fact. Romanian first, since
# that is the language of the regulations in use; the English keeps other sources reachable.
KIND_TOPICS: Dict[str, str] = {
    "building": "gradul de rezistență la foc, riscul de incendiu, categoria și clasa de importanță a construcției (fire resistance grade, fire risk, importance class of the building)",
    "evacuation": "lungimea căilor de evacuare, numărul și amplasarea ieșirilor de evacuare (escape route length, exits)",
    "fire_rating": "rezistența la foc a pereților, planșeelor și ușilor, clase EI REI (fire resistance of walls, floors, doors)",
    "stairs": "scări de evacuare: lățimea rampei, trepte, balustradă (escape stairs: width, steps, handrail)",
    "door": "uși de evacuare: lățime liberă, sens de deschidere, uși rezistente la foc (escape doors: clear width, opening direction)",
    "room": "înălțimea liberă și destinația încăperilor, finisaje (clear height and use of rooms, finishes)",
    "dimension": "dimensiuni minime: lățimi, înălțimi, parapet, balustradă (minimum dimensions: widths, heights, guard rails)",
    "structure": "elemente structurale: grinzi, planșee, stâlpi (structural elements: beams, slabs, columns)",
    "annotation": "cerințe generale pentru instalații și echipamente (general requirements for services and equipment)",
}


# Searches for the rules that size an escape route. A plan never quotes them, so
# a search built from the plan's own words ranks them far down (measured on
# P 118: 30th to 60th place, against 1st to 3rd for these). Each is worded like
# the clause or the table caption it is after.
SIZING_QUERIES: Dict[str, str] = {
    "widths": (
        "lățimea liberă normată pentru unitățile de trecere (fluxuri) de evacuare și a ușilor de evacuare, "
        "în funcție de numărul de unități de trecere; determinarea numărului de unități de trecere"
    ),
    "users_civil": (
        "Tabelul: număr normat de utilizatori pe unitatea de trecere (flux) de evacuare (Uf) "
        "din construcțiile civile cu înălțimi obișnuite, după destinația construcției"
    ),
    "users_production": (
        "Tabelul: numărul normat de utilizatori pe unitatea de trecere (flux) de evacuare (Uf) "
        "din construcțiile de producție și/sau depozitare, după riscul de incendiu"
    ),
    "routes": (
        "asigurarea unei singure căi de evacuare este admisă atunci când; "
        "cel puțin două căi de evacuare distincte"
    ),
    "stairs": (
        "lățimea rampelor scărilor de evacuare determinată după numărul de fluxuri și numărul de persoane "
        "de la nivelul cel mai aglomerat"
    ),
}
_SIZING_CHECKS = ("fire_safety", "commercial_code", "accessibility")


def sizing_queries(check_type: str, facts: List[Dict[str, Any]]) -> List[str]:
    """
    Extra searches for the sizing rules, asked only when the facts give
    something to size: a stated number of people or exits, or a measured door
    or stair width.
    """
    if check_type not in _SIZING_CHECKS:
        return []
    declared = any(f.get("source") == "declared" and f["kind"] == "evacuation" for f in facts)
    measures = {f.get("measure") for f in facts}
    stair_width = "stair_flight_width" in measures
    wanted = []
    if declared or stair_width or "door_width" in measures:
        wanted.append("widths")
    if declared:
        wanted += ["users_civil", "users_production", "routes"]
    if stair_width or (declared and any(f["kind"] == "stairs" for f in facts)):
        wanted.append("stairs")
    return [SIZING_QUERIES[name] for name in wanted]


_BUILDING_USE = re.compile(r"^(?:declared: building use|destinatia)\s*:\s*(.+)$", re.I)


def building_use(facts: List[Dict[str, Any]]) -> Optional[str]:
    """What the building is used for, as declared or as written in its data table."""
    for fact in facts:
        if fact["kind"] == "building":
            found = _BUILDING_USE.match(strip_diacritics(fact["text"]))
            if found:
                return fact["text"].split(":", 1 if fact.get("source") != "declared" else 2)[-1].strip()
    return None


def use_queries(check_type: str, facts: List[Dict[str, Any]]) -> List[str]:
    """
    A search for the chapter written for this kind of building. The regulation
    sets its own sizes for schools, hospitals, halls and so on, and a search
    built from door and stair sizes alone never reaches them (measured on the
    evaluation case school-narrow-routes).
    """
    use = building_use(facts) if check_type in _SIZING_CHECKS else None
    if not use:
        return []
    return [
        f"prevederi specifice pentru construcții cu destinația {use[:80]}: căi de evacuare, "
        "lățimea ușilor de evacuare, a rampelor scărilor și a coridoarelor, număr de căi de evacuare"
    ]


def retrieval_queries(check_type: str, facts: List[Dict[str, Any]], max_queries: int = 4) -> List[str]:
    """
    One search per kind of fact the check holds, each naming the topic and
    quoting what the drawing says. Searching for what is on the drawing finds
    the rules that apply to it; a generic "requirements for buildings" query
    mostly finds tables of contents.

    The sizing searches (`sizing_queries`) and the search for the building's
    own chapter (`use_queries`) come on top of `max_queries`.
    """
    queries = []
    for kind in CHECK_KINDS.get(check_type, KINDS):
        samples = [f["text"] for f in facts if f["kind"] == kind][:6]
        if not samples:
            continue
        queries.append(f"{KIND_TOPICS[kind]}: " + "; ".join(samples)[:300])
        if len(queries) == max_queries:
            break
    return queries + sizing_queries(check_type, facts) + use_queries(check_type, facts)


def merge_excerpts(result_sets: List[List[Dict[str, Any]]], limit: int) -> List[Dict[str, Any]]:
    """
    Combine the results of several searches: no excerpt twice, and each search
    gets its best hits in before any search gets its weaker ones.
    """
    seen, merged = set(), []
    for rank in range(max((len(r) for r in result_sets), default=0)):
        for results in result_sets:
            if rank < len(results):
                key = results[rank].get("chunk_id") or results[rank].get("content")
                if key not in seen:
                    seen.add(key)
                    merged.append(results[rank])
    return merged[:limit]
