"""
Accessibility checks that need no model: what the drawings say against the
clauses of NP 051-2012 quoted in the rule library (ro-access-np051).

Every rule here reports only what was read from the drawing: a door size from
its tag, a stair width from its geometry, a corridor from its outline, a ramp
slope from a note. Wording, limits and the clause quoted come from the library.
"""

import re
from typing import Any, Dict, List, Optional

from app.core.i18n import tr
from app.grounding.evidence import strip_diacritics
from app.rules.library import rule_index

_HOUSING = re.compile(r"locuint|locuit|apartament|\bbloc\b|\bcasa\b|rezidential|residential|housing|dwelling|duplex|vila")
_TOILET = re.compile(r"\b(grup(?:uri)? sanitar\w*|g\.? ?s\.?|w\.? ?c\.?|toalet\w*|toilet\w*|restroom\w*)(?![a-z])")
_ADAPTED = re.compile(r"dizabil|handicap|\bpmr\b|p\.m\.r|accesibil|fotoliu|rulant|invalid|disab|wheelchair|accessible|nevoi speciale")


def _plain(text: Any) -> str:
    return strip_diacritics(str(text or "")).lower()


def _m(value: float) -> str:
    return f"{value:.2f}"


class AccessibilityAnalyzer:
    def __init__(self, rules: Optional[Dict[str, Any]] = None):
        self.rules = rules if rules is not None else rule_index("accessibility")

    def analyze(self, submission_profile: Dict[str, Any], cad_files_metadata: List[Dict[str, Any]],
                declared: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        findings: List[Dict[str, Any]] = []
        files = [f for f in cad_files_metadata if isinstance(f.get("data"), dict)]
        housing = self._is_housing(files, declared)
        for file_meta in files:
            measures = file_meta["data"].get("measures") or {}
            name = file_meta.get("file_name")
            self._check_doors(findings, name, measures.get("doors") or [])
            self._check_stairs(findings, name, measures.get("stairs") or [], housing)
            self._check_ramps(findings, name, measures.get("ramps") or [])
            if not housing:
                self._check_corridors(findings, name, (measures.get("geometry") or {}).get("rooms") or [])
        if not housing:
            self._check_toilets(findings, files)
        return {
            "findings": findings,
            "checks_performed": ["door_sizes", "stair_width", "ramp_slopes"]
                                + ([] if housing else ["corridor_widths", "adapted_toilet"]),
            "building_kind": "housing" if housing else "public or unknown",
        }

    # --- helpers ---------------------------------------------------------------------------------

    def _emit(self, findings: List[Dict[str, Any]], rule_id: str, location: Optional[str] = None,
              marks: Optional[List[Dict[str, Any]]] = None, **values: Any) -> None:
        rule = self.rules.get(rule_id)
        if rule is not None:
            finding = rule.finding(location=location, **values)
            if marks:
                finding["marks"] = [m for m in marks if any(m.values())]
            findings.append(finding)

    def _params(self, rule_id: str) -> Dict[str, Any]:
        rule = self.rules.get(rule_id)
        return rule.params if rule is not None else {}

    @staticmethod
    def _is_housing(files: List[Dict[str, Any]], declared: Optional[Dict[str, Any]]) -> bool:
        """Is the building a dwelling, by what the submitter declared or the building data table says?"""
        uses = [(declared or {}).get("building_use")]
        for file_meta in files:
            for row in (file_meta["data"].get("measures") or {}).get("building_data") or []:
                if isinstance(row, dict) and _plain(row.get("label")).startswith(("destinat", "functiun", "use")):
                    uses.append(row.get("value"))
        return any(_HOUSING.search(_plain(use)) for use in uses if use)

    # --- rules -----------------------------------------------------------------------------------

    def _check_doors(self, findings: List[Dict[str, Any]], name: Optional[str], doors: List[Dict[str, Any]]) -> None:
        for rule_id, key, limit_key in (("RO-ACC-100", "width_m", "min_width_m"), ("RO-ACC-101", "height_m", "min_height_m")):
            limit = self._params(rule_id).get(limit_key)
            small = [d for d in doors if isinstance(d, dict) and isinstance(d.get(key), (int, float))
                     and limit and 0 < d[key] < limit]
            if small:
                small.sort(key=lambda d: d[key])
                self._emit(findings, rule_id, name,
                           marks=[{"text": d.get("tag")} for d in small if d.get("tag")],
                           doors=", ".join(f"{d.get('tag') or '?'} ({_m(d[key])} m)" for d in small[:8]),
                           count=len(small), limit=_m(limit), file=name)

    def _check_stairs(self, findings: List[Dict[str, Any]], name: Optional[str], stairs: List[Dict[str, Any]],
                      housing: bool) -> None:
        params = self._params("RO-ACC-120")
        limit = params.get("min_width_housing_m" if housing else "min_width_m")
        widths = [s["flight_width_m"] for s in stairs if isinstance(s, dict) and isinstance(s.get("flight_width_m"), (int, float))]
        if widths and limit and max(widths) < limit:
            self._emit(findings, "RO-ACC-120", name, found=_m(max(widths)), limit=_m(limit), count=len(widths), file=name,
                       kind=tr("the building is a dwelling") if housing else tr("the building is not a dwelling"))
        deepest = max((s["tread_depth_m"] for s in stairs if isinstance(s, dict)
                       and isinstance(s.get("tread_depth_m"), (int, float))), default=None)
        most = self._params("RO-ACC-121").get("max_tread_m")
        if deepest and most and deepest > most + 0.005:
            self._emit(findings, "RO-ACC-121", name, found=round(deepest * 100), limit=round(most * 100), file=name)

    def _check_ramps(self, findings: List[Dict[str, Any]], name: Optional[str], ramps: List[Dict[str, Any]]) -> None:
        gentle = self._params("RO-ACC-140").get("max_slope_pct")
        steep = self._params("RO-ACC-141").get("max_slope_pct")
        for ramp in ramps:
            slope = ramp.get("slope_pct") if isinstance(ramp, dict) else None
            if not isinstance(slope, (int, float)) or not gentle or not steep:
                continue
            shown = f"{slope:g}"
            if slope > steep:
                self._emit(findings, "RO-ACC-141", name, marks=[{"text": ramp.get("text")}],
                           found=shown, limit=steep, note=ramp.get("text"), file=name)
            elif slope > gentle:
                self._emit(findings, "RO-ACC-140", name, marks=[{"text": ramp.get("text")}],
                           found=shown, limit=gentle, steep=steep, note=ramp.get("text"), file=name)

    def _check_corridors(self, findings: List[Dict[str, Any]], name: Optional[str], rooms: List[Dict[str, Any]]) -> None:
        params = self._params("RO-ACC-130")
        limit, words = params.get("min_width_m"), params.get("names") or []
        narrow = [r for r in rooms if isinstance(r, dict) and r.get("size_m") and limit
                  and any(w in _plain(r.get("name")) for w in words) and r["size_m"][1] < limit - 0.005]
        if narrow:
            narrow.sort(key=lambda r: r["size_m"][1])
            self._emit(findings, "RO-ACC-130", name, marks=[{"at": r.get("at")} for r in narrow if r.get("at")],
                       rooms=", ".join(f"{r['name']} ({_m(r['size_m'][1])} m)" for r in narrow[:8]),
                       count=len(narrow), limit=_m(limit), file=name)

    def _check_toilets(self, findings: List[Dict[str, Any]], files: List[Dict[str, Any]]) -> None:
        toilets: List[str] = []
        where = None
        for file_meta in files:
            data = file_meta["data"]
            notes = data.get("text_annotations") or {}
            labels = [t.get("text") for t in (notes.get("items") or []) if isinstance(t, dict)] if isinstance(notes, dict) else []
            labels += [r.get("name") for r in ((data.get("measures") or {}).get("geometry") or {}).get("rooms") or []
                       if isinstance(r, dict)]
            for label in labels:
                plain = _plain(label)
                if not plain or len(plain) > 80:
                    continue
                if _ADAPTED.search(plain) and (_TOILET.search(plain) or "sanitar" in plain or "baie" in plain):
                    return      # an adapted toilet is shown
                if _TOILET.search(plain):
                    where = where or file_meta.get("file_name")
                    if str(label).strip() not in toilets:
                        toilets.append(str(label).strip())
        if toilets:
            self._emit(findings, "RO-ACC-150", where, marks=[{"text": t} for t in toilets[:6]],
                       count=len(toilets), examples=", ".join(toilets[:4]))
