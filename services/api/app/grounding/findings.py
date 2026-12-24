"""
The contract between the model and a stored finding.

The model is asked for JSON in a fixed shape. Every finding must point at:
  - at least one fact read from the drawings (evidence_ids), and
  - one regulation excerpt it was given (regulation_id), quoting the words it relies on.

validate_findings() then checks those pointers for real. A finding whose quote
is not in the excerpt, or that cites nothing, is discarded and counted. What the
model could not judge goes to `not_assessed`, never into a finding.
"""
from app.core import i18n
from app.core.i18n import tr
import json
import re
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

from .evidence import format_fact, strip_diacritics

SEVERITIES = ("critical", "warning", "info")

# Shorter quotes match by accident; this is the least we accept as a citation.
MIN_QUOTE_CHARS = 20
# Share of the quote that must appear, in order, in the cited excerpt.
MIN_QUOTE_MATCH = 0.85

FINDINGS_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": list(SEVERITIES)},
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "evidence_ids": {"type": "array", "items": {"type": "string"}},
                    "regulation_id": {"type": "string"},
                    "regulation_quote": {"type": "string"},
                    "recommendation": {"type": "string"},
                },
                "required": [
                    "severity", "title", "description",
                    "evidence_ids", "regulation_id", "regulation_quote", "recommendation",
                ],
            },
        },
        "not_assessed": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"topic": {"type": "string"}, "reason": {"type": "string"}},
                "required": ["topic", "reason"],
            },
        },
    },
    "required": ["findings", "not_assessed"],
}

def schema_for(regulations: List[Dict[str, Any]], facts: List[Dict[str, Any]],
               strict: bool = False) -> Dict[str, Any]:
    """
    The answer shape for one check, with the ids narrowed to the ones on offer:
    the model cannot cite a fact or an excerpt it was not given.

    strict=True is for hosted models, whose structured output takes plain JSON
    Schema only: every object closed, no length or item-count limits. Those
    limits exist to fit a small local model's answer into its context window.
    """
    import copy
    schema = copy.deepcopy(FINDINGS_SCHEMA)
    props = schema["properties"]["findings"]["items"]["properties"]
    if strict:
        props["evidence_ids"] = {"type": "array", "items": {"type": "string", "enum": [f["id"] for f in facts]}}
        props["regulation_id"] = {"type": "string", "enum": [r["id"] for r in regulations]}
        schema["additionalProperties"] = False
        schema["properties"]["findings"]["items"]["additionalProperties"] = False
        schema["properties"]["not_assessed"]["items"]["additionalProperties"] = False
        # Hosted structured output wants every property listed as required
        for obj in (schema, schema["properties"]["findings"]["items"], schema["properties"]["not_assessed"]["items"]):
            obj["required"] = list(obj["properties"])
        return schema

    props["evidence_ids"] = {
        "type": "array",
        "items": {"type": "string", "enum": [f["id"] for f in facts]},
        "minItems": 1,
        "maxItems": 4,
    }
    props["regulation_id"] = {"type": "string", "enum": [r["id"] for r in regulations]}
    # Length caps keep the whole answer inside the room left for it.
    for name, cap in (("title", 120), ("description", 400), ("regulation_quote", 300), ("recommendation", 300)):
        props[name] = {"type": "string", "maxLength": cap}
    schema["properties"]["findings"]["maxItems"] = 4
    open_items = schema["properties"]["not_assessed"]
    open_items["maxItems"] = 4
    open_items["items"]["properties"] = {
        "topic": {"type": "string", "maxLength": 100},
        "reason": {"type": "string", "maxLength": 200},
    }
    return schema


SYSTEM_PROMPT = (
    "You review building drawings against regulations. You are given numbered FACTS read from "
    "the drawings and numbered REGULATION excerpts. Report only what those two lists support.\n\n"
    "Rules:\n"
    "1. A finding compares one or more FACTS with one REGULATION excerpt. Give the fact ids in "
    "evidence_ids and the excerpt id in regulation_id.\n"
    "2. regulation_quote must be copied word for word from that excerpt, in its original language. "
    "Do not translate or paraphrase it.\n"
    "3. If the facts do not let you judge a requirement, do not guess: add it to not_assessed with the reason. "
    "Information that is missing from the drawings is never a finding; it belongs in not_assessed.\n"
    "4. Never use regulations, standards or numbers that are not in the excerpts.\n"
    "5. Report problems only. A requirement that the facts show is met is not a finding: leave it out. "
    "Do not report that something complies, matches, is sufficient or stays under a threshold.\n"
    "6. severity: critical = a stated requirement is clearly not met; warning = probably not met, or "
    "borderline and a person must confirm it; info = not a breach, but something the reviewer has to act on. "
    "When a number in a fact is plainly below a quoted minimum or above a quoted maximum, the requirement is "
    "clearly not met: say so without 'may' or 'possibly'. A size drawn or tagged on the plan is the most the "
    "clear size can be, so a drawn size under a minimum clear size is a breach.\n"
    "Write title, description and recommendation in English, briefly. Returning no findings is a valid answer, "
    "and the right one when nothing is wrong.\n"
    "7. A finding needs a fact and a requirement that are about the same thing. A fire rating on a wall "
    "says nothing about a travel distance.\n"
    "8. A fact that starts with 'Declared:' was stated by the person who submitted the drawings, not read "
    "from them. You may rely on it; when a finding depends on one, say so in the description.\n\n"
    "Example. FACT [E7] 'Usa 0.80 m'. REGULATION [R2] '...usile de evacuare au latimea libera de minimum 0,90 m...'. "
    "Finding: severity critical, title 'Evacuation door narrower than the minimum', evidence_ids [E7], regulation_id R2, "
    "regulation_quote 'usile de evacuare au latimea libera de minimum 0,90 m'.\n"
    "Answer with JSON only."
)

_IN_ENGLISH = "Write title, description and recommendation in English, briefly."
_EXAMPLE_TITLE = "title 'Evacuation door narrower than the minimum'"
assert _IN_ENGLISH in SYSTEM_PROMPT and _EXAMPLE_TITLE in SYSTEM_PROMPT and "'Declared:'" in SYSTEM_PROMPT


def system_prompt(language: Optional[str] = None) -> str:
    """
    The instructions for a run in `language` (default: the current one).

    Only what the model writes for people changes language: the title,
    description and recommendation of a finding, and the topic and reason of
    what it could not assess. The rules stay the same, so SYSTEM_PROMPT is
    still what a run's prompt version is taken from.
    """
    language = i18n.normalise(language) if language else i18n.current()
    if language == "en":
        return SYSTEM_PROMPT
    return (
        SYSTEM_PROMPT
        .replace(_IN_ENGLISH, "Write title, description and recommendation, and the topic and reason of each "
                              "not_assessed item, in Romanian, with diacritics, in the terms a Romanian fire safety "
                              "engineer uses, briefly.")
        .replace(_EXAMPLE_TITLE, "title 'Ușă de evacuare mai îngustă decât minimul'")
        .replace("'Declared:'", "'Declarat:'")
    )


def regulation_ids(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Give each retrieved excerpt an id (R1..Rn) for the prompt and for citations."""
    out = []
    for i, chunk in enumerate(chunks, 1):
        out.append({
            "id": f"R{i}",
            "chunk_id": chunk.get("chunk_id"),
            "title": (chunk.get("source") or {}).get("title") or "Unknown source",
            "text": chunk.get("content") or "",
            "similarity": float(chunk.get("similarity") or 0),
        })
    return out


def build_prompt(check_type: str, profile: Dict[str, Any], regulations: List[Dict[str, Any]],
                 facts: List[Dict[str, Any]], already_reported: Optional[List[str]] = None) -> str:
    building = (profile or {}).get("building") or {}
    known = []
    if building.get("type") and building.get("type") != "unknown":
        known.append(f"building type: {building['type']}")
    if building.get("floors"):
        known.append(f"floors: {building['floors']}")
    if building.get("total_area_sqm"):
        known.append(f"total area: {building['total_area_sqm']} m²")

    regulation_text = "\n\n".join(f"[{r['id']}] {r['title']}\n{r['text']}" for r in regulations)
    fact_text = "\n".join(format_fact(f) for f in facts)

    return (
        f"Check: {check_type.replace('_', ' ')}\n"
        f"Known about the building: {', '.join(known) if known else 'nothing beyond the facts below'}\n\n"
        f"FACTS read from the drawings:\n{fact_text}\n\n"
        f"REGULATION excerpts:\n{regulation_text}\n\n"
        + (
            "ALREADY REPORTED by automatic rule checks (do not report these again; "
            "add only what they do not cover):\n"
            + "\n".join(f"- {t}" for t in already_reported[:30]) + "\n\n"
            if already_reported else ""
        )
        + "Return the findings these facts and excerpts support, and list under not_assessed "
        "the requirements in the excerpts that the facts do not let you judge."
    )


# Romanian regulation text runs at roughly this many characters per model token.
# Measured on the P 118 fire safety normative with a 7B model: about 2.4. Kept lower for margin.
CHARS_PER_TOKEN = 2.2
# Tokens set aside for the instructions and the JSON scaffolding around the lists.
PROMPT_OVERHEAD_TOKENS = 500


def fit_to_budget(regulations: List[Dict[str, Any]], facts: List[Dict[str, Any]],
                  context_window: int, answer_tokens: int,
                  min_facts: int = 20) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Trim the two lists so the prompt fits the model's context window.

    A prompt that is too long is cut silently by the model server, from the top,
    which would drop the facts. So the cut is made here, on purpose: the least
    relevant excerpts and the least specific facts go first. Both lists arrive
    already ordered best first.
    """
    budget = int((context_window - answer_tokens - PROMPT_OVERHEAD_TOKENS) * CHARS_PER_TOKEN)
    regulations, facts = list(regulations), list(facts)

    def size() -> int:
        return (sum(len(r["text"]) + len(r["title"]) + 8 for r in regulations)
                + sum(len(format_fact(f)) + 1 for f in facts))

    while size() > budget:
        if len(facts) > min_facts:
            facts = facts[:-5]
        elif len(regulations) > 1:
            regulations = regulations[:-1]
        elif len(facts) > 5:
            facts = facts[:-5]
        else:
            break
    return regulations, facts


def _complete_objects(text: str, key: str) -> Optional[List[Any]]:
    """The finished objects of the array under `key`, from JSON that may stop mid-way."""
    match = re.search(r'"%s"\s*:\s*\[' % re.escape(key), text)
    if not match:
        return None
    decoder = json.JSONDecoder()
    items, pos = [], match.end()
    while True:
        while pos < len(text) and text[pos] in " \t\r\n,":
            pos += 1
        if pos >= len(text) or text[pos] != "{":
            return items
        try:
            item, pos = decoder.raw_decode(text, pos)
        except ValueError:
            return items            # the unfinished item is dropped, not guessed
        items.append(item)


def parse_response(text: Optional[str]) -> Optional[Dict[str, Any]]:
    """
    Read the model's JSON. Returns None when it is not usable; never invents a finding.

    An answer that was cut off keeps the items that were finished, and is
    marked `truncated` so the run can say so.
    """
    if not text or "{" not in text:
        return None
    text = text[text.index("{"):].strip()
    try:
        data = json.loads(text)
        if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
            return None
        if not isinstance(data.get("not_assessed"), list):
            data["not_assessed"] = []
        data["truncated"] = False
        return data
    except (ValueError, TypeError):
        pass

    findings = _complete_objects(text, "findings")
    if findings is None:
        return None
    return {
        "findings": findings,
        "not_assessed": _complete_objects(text, "not_assessed") or [],
        "truncated": True,
    }


def _normalise(text: str) -> str:
    text = strip_diacritics(str(text or "")).lower()
    text = re.sub(r"[^\w%.,/-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text: str) -> List[str]:
    return [n.replace(",", ".") for n in _NUMBER.findall(text)]


def quote_match(quote: str, excerpt: str) -> float:
    """
    How much of the quote appears, in order, inside the excerpt (0..1).

    Small differences in spacing, diacritics and punctuation are forgiven, and so
    is joining two passages with an ellipsis. A number is never forgiven: a quote
    saying 1,20 m where the regulation says 0,90 m scores zero.
    """
    q, e = _normalise(quote), _normalise(excerpt)
    if not q or not e:
        return 0.0
    if q in e:
        return 1.0

    excerpt_numbers = set(_numbers(e))
    if any(n not in excerpt_numbers for n in _numbers(q)):
        return 0.0

    matcher = SequenceMatcher(None, q, e, autojunk=False)
    blocks = matcher.get_matching_blocks()
    # Stray letters match anywhere; only runs of real text count.
    matched = sum(block.size for block in blocks if block.size >= 5)
    if max((block.size for block in blocks), default=0) < min(len(q), MIN_QUOTE_CHARS):
        return 0.0
    return matched / len(q)


_LENGTH_UNITS = {"mm": 0.001, "cm": 0.01, "m": 1.0}
# a number with a length unit; "m" must not be the start of m2, m², mp (areas) or a word
_LENGTH = re.compile(r"(\d+(?:[.,]\d+)?)\s?(mm|cm|m)(?![a-z0-9²])")
_MIN_WORDS = r"(?:minimum|minim|min\.?|cel putin|nu mai mic[a]? de|at least|not less than)"
_MAX_WORDS = r"(?:maximum|maxim|max\.?|cel mult|nu mai mare de|nu depaseste|nu va depasi|at most|not more than)"
_NUM_UNIT = r"(\d+(?:[.,]\d+)?)\s?(mm|cm|m)(?![a-z0-9²])"


def _lengths(text: str) -> List[float]:
    plain = strip_diacritics(str(text or "")).lower()
    return [float(n.replace(",", ".")) * _LENGTH_UNITS[u] for n, u in _LENGTH.findall(plain)]


def numeric_check(fact_texts: List[str], quote: str) -> Optional[Dict[str, Any]]:
    """
    Compare a measured length on the drawing with a limit in the regulation,
    without the model.

    Only the unambiguous case is judged: the quote states exactly one minimum
    or maximum length, and the cited facts carry exactly one length. Anything
    else returns None and the finding rests on its citation alone.
    """
    plain = strip_diacritics(str(quote or "")).lower()
    minimums = re.findall(_MIN_WORDS + r"\s+(?:de\s+)?" + _NUM_UNIT, plain)
    maximums = re.findall(_MAX_WORDS + r"\s+(?:de\s+)?" + _NUM_UNIT, plain)
    if len(minimums) + len(maximums) != 1:
        return None
    kind = "minimum" if minimums else "maximum"
    number, unit = (minimums or maximums)[0]
    limit = float(number.replace(",", ".")) * _LENGTH_UNITS[unit]

    measured = [v for text in fact_texts for v in _lengths(text)]
    if len(measured) != 1:
        return None
    value = measured[0]

    meets = value >= limit if kind == "minimum" else value <= limit
    return {
        "kind": kind,
        "limit_m": round(limit, 4),
        "measured_m": round(value, 4),
        "result": "meets" if meets else "violates",
    }


def _confidence(match: float, similarity: float, evidence_count: int) -> float:
    """
    Worked out from the checks, not taken from the model: how exactly the quote
    was found, how close the excerpt was to the topic, how much evidence backs it.
    It says how well the finding is anchored, not that its reasoning is right,
    so it stops well short of certainty.
    """
    score = 0.25 + 0.2 * match + 0.2 * max(0.0, min(similarity, 1.0)) + 0.05 * min(evidence_count, 2)
    return round(min(score, 0.75), 2)


def validate_findings(raw: List[Any], regulations: List[Dict[str, Any]],
                      facts: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Returns (kept, discarded). Each kept finding carries the resolved citation
    and facts; each discarded one carries the reason.
    """
    reg_by_id = {r["id"].upper(): r for r in regulations}
    fact_by_id = {f["id"].upper(): f for f in facts}
    kept: List[Dict[str, Any]] = []
    discarded: List[Dict[str, Any]] = []
    seen = set()

    def drop(item: Any, reason: str) -> None:
        title = item.get("title") if isinstance(item, dict) else None
        discarded.append({"title": str(title or tr("Untitled"))[:200], "reason": reason})

    for item in raw:
        if not isinstance(item, dict):
            drop(item, tr("Not a finding object"))
            continue

        title = str(item.get("title") or "").strip()
        description = str(item.get("description") or "").strip()
        if not title or not description:
            drop(item, tr("No title or description"))
            continue

        severity = str(item.get("severity") or "").strip().lower()
        if severity not in SEVERITIES:
            drop(item, tr("Unknown severity '{severity}'", severity=severity))
            continue

        regulation = reg_by_id.get(str(item.get("regulation_id") or "").strip().strip("[]").upper())
        if not regulation:
            drop(item, tr("Cites no regulation excerpt it was given"))
            continue

        quote = str(item.get("regulation_quote") or "").strip().strip('"“”')
        if len(quote) < MIN_QUOTE_CHARS:
            drop(item, tr("Regulation quote missing or too short to verify"))
            continue
        match = quote_match(quote, regulation["text"])
        if match < MIN_QUOTE_MATCH:
            drop(item, tr("The quoted words are not in the regulation it cites ({title})", title=regulation['title'][:80]))
            continue

        ids = item.get("evidence_ids") or []
        if isinstance(ids, str):
            ids = re.findall(r"E\d+", ids, re.I)
        cited_facts = []
        for raw_id in ids:
            fact = fact_by_id.get(str(raw_id).strip().strip("[]").upper())
            if fact and fact not in cited_facts:
                cited_facts.append(fact)
        if not cited_facts:
            drop(item, tr("Points at no fact read from the drawings"))
            continue

        # Where the numbers can be compared in code, do it, and overrule the model if it got them wrong
        numbers = numeric_check([f["text"] for f in cited_facts], quote)
        if numbers and numbers["result"] == "meets":
            # Also when the model called it "info": a requirement that is met is not a finding
            drop(item, tr(
                "The drawing value ({measured:g} m) meets the quoted {kind} ({limit:g} m), so there is nothing to report",
                measured=numbers['measured_m'], kind=tr(numbers['kind']), limit=numbers['limit_m'],
            ))
            continue
        if numbers and numbers["result"] == "violates" and severity == "info":
            severity = "warning"

        key = (_normalise(title), regulation["id"], tuple(sorted(f["id"] for f in cited_facts)))
        if key in seen:
            drop(item, tr("Duplicate of another finding"))
            continue
        seen.add(key)

        kept.append({
            "severity": severity,
            "title": title[:200],
            "description": description,
            "recommendation": str(item.get("recommendation") or "").strip() or None,
            "confidence": (
                0.9 if numbers and numbers["result"] == "violates"
                else _confidence(match, regulation["similarity"], len(cited_facts))
            ),
            # "numbers": the comparison was confirmed in code. "citation": only the
            # fact and the quote were confirmed; the reasoning is the model's.
            "verified": "numbers" if numbers else "citation",
            "numeric_check": numbers,
            "citation": {
                "regulation_id": regulation["id"],
                "chunk_id": regulation["chunk_id"],
                "source": regulation["title"],
                "quote": quote,
                "quote_match": round(match, 2),
                "similarity": round(regulation["similarity"], 3),
            },
            "facts": [
                {"id": f["id"], "text": f["text"], "file": f["file"], "layer": f.get("layer"), "kind": f["kind"],
                 **({"marks": f["marks"]} if f.get("marks") else {})}
                for f in cited_facts
            ],
        })

    return kept, discarded


def clean_not_assessed(raw: List[Any], limit: int = 8) -> List[Dict[str, str]]:
    out = []
    for item in raw or []:
        if isinstance(item, dict) and str(item.get("topic") or "").strip():
            out.append({
                "topic": str(item["topic"]).strip()[:160],
                "reason": str(item.get("reason") or "").strip()[:300],
            })
    return out[:limit]


def location_of(facts: List[Dict[str, Any]]) -> Optional[str]:
    """A human-readable place for a finding, from the facts it rests on."""
    places = []
    for f in facts:
        place = f["file"] + (tr(" · layer {layer}", layer=f['layer']) if f.get("layer") else "")
        if place not in places:
            places.append(place)
    return "; ".join(places[:3]) or None
