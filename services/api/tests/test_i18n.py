"""
Romanian: every sentence the server writes has a translation that says the
same thing, rule wording is complete, and each piece of work is written in the
language it was started in.
"""
import ast
import re
import string
from pathlib import Path

import pytest

from app.core import i18n
from app.core.i18n import RO, tr, use
from tests.test_api_flow import analyse, fact_id, regulation  # noqa: E402,F401

APP = Path(__file__).resolve().parents[1] / "app"


def _fields(template: str):
    return sorted(name for _, name, _, _ in string.Formatter().parse(template) if name)


def _written_in_code():
    """Every literal handed to tr() or tr_in() anywhere in the application."""
    found = {}
    for path in sorted(APP.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", None))
            if name in ("tr", "tr_in"):
                arg = node.args[-1]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.setdefault(arg.value, path.relative_to(APP))
    return found


def test_every_sentence_in_the_code_has_romanian():
    written = _written_in_code()
    assert len(written) > 80                      # the scan found the sentences, not nothing
    missing = {text: str(where) for text, where in written.items() if text not in RO}
    assert missing == {}


def test_sentences_named_by_a_constant_have_romanian_too():
    from app.grounding import run_compare
    from app.grounding.evidence import DECLARED_SOURCE
    for text in (run_compare.UNNUMBERED, run_compare.MODEL_SAW_OTHER, run_compare.MODEL_VARIES, DECLARED_SOURCE,
                 "after this run", "between the two runs", "minimum", "maximum", "beams", "slabs", "columns", "walls"):
        assert text in RO, text


def test_a_translation_names_the_same_values_and_formats_them_the_same_way():
    for english, romanian in RO.items():
        assert _fields(english) == _fields(romanian), english
        specs = lambda t: sorted((n, s) for _, n, s, _ in string.Formatter().parse(t) if n)  # noqa: E731
        assert specs(english) == specs(romanian), english
        assert romanian.strip(), english


def test_romanian_uses_comma_below_letters():
    # ş and ţ (cedilla) are the wrong letters; Romanian uses ș and ț
    for romanian in RO.values():
        assert not re.search("[şţŞŢ]", romanian), romanian


def test_the_language_is_english_unless_set_and_goes_back_afterwards():
    assert i18n.current() == "en" and tr("Floor plans") == "Floor plans"
    with use("ro-RO"):
        assert i18n.current() == "ro" and tr("Floor plans") == "Planuri de nivel"
        with use("de"):                            # a language we do not have
            assert tr("Floor plans") == "Floor plans"
        assert tr("Page {number} of {total}", number=3, total=7) == "Pagina 3 din 7"
    assert i18n.current() == "en"
    assert i18n.normalise(None) == "en" and i18n.normalise("RO") == "ro"
    assert tr("a sentence nobody translated") == "a sentence nobody translated"
    assert i18n.of_run(None) == "en" and i18n.of_run({"inputs": {"language": "ro"}}) == "ro"


# --- rule wording ---------------------------------------------------------------

def test_every_rule_is_worded_in_romanian_with_the_same_values():
    from app.rules.library import read_books, read_wording, validate_wording
    for book in read_books():
        wording = read_wording(book["id"])
        assert "ro" in wording, book["id"]
        assert validate_wording(book, wording["ro"]) == []


def test_a_wording_file_that_drifts_from_its_book_is_refused():
    from app.rules.library import read_books, read_wording, validate_wording
    book = next(b for b in read_books() if b["id"] == "ro-fire-p118")
    wording = read_wording(book["id"])["ro"]
    first = book["rules"][0]["id"]

    missing = {**wording, "rules": {k: v for k, v in wording["rules"].items() if k != first}}
    assert any("not worded" in e for e in validate_wording(book, missing))

    extra = {**wording, "rules": {**wording["rules"], "RO-FIRE-999": wording["rules"][first]}}
    assert any("no such rule" in e for e in validate_wording(book, extra))

    target = next(r for r in book["rules"] if "{" in r["description"])
    changed = {**wording, "rules": {**wording["rules"], target["id"]: {
        **wording["rules"][target["id"]], "description": "Fără nicio valoare."}}}
    assert any("same values" in e for e in validate_wording(book, changed))


def test_a_rule_words_its_finding_in_the_current_language_and_nothing_else_changes():
    from app.rules.library import rule_index
    rule = rule_index()["RO-FIRE-110"]
    english = rule.finding(tag="Ui2", width=0.8, minimum=0.9)
    with use("ro"):
        romanian = rule.finding(tag="Ui2", width=0.8, minimum=0.9)
    assert english["title"] == "Escape door Ui2 is narrower than one flow unit"
    assert romanian["title"] == "Ușa de evacuare Ui2 este mai îngustă decât o unitate de trecere"
    assert "0.8 m" in romanian["description"] and "0.9 m" in romanian["recommendation"]
    same = ("severity", "confidence", "references")
    assert {k: english[k] for k in same} == {k: romanian[k] for k in same}
    assert english["rule"]["id"] == romanian["rule"]["id"] and english["rule"]["version"] == romanian["rule"]["version"]
    assert english["rule"]["citation"] == romanian["rule"]["citation"]   # the quote stays as the regulation has it


# --- facts and the model ---------------------------------------------------------

def test_facts_are_worded_in_romanian_and_their_numbers_still_compare():
    from app.grounding.evidence import build_evidence
    from app.grounding.findings import numeric_check
    measures = {"doors": [{"tag": "Ui2", "width_m": 0.8, "height_m": 2.1}]}
    declared = {"occupants_floor": 60, "sprinklers": False}
    files = [{"file_name": "plan.dxf", "data": {"measures": measures}}]

    english = build_evidence(files, declared=declared)
    with use("ro"):
        romanian = build_evidence(files, declared=declared)

    assert [f["text"] for f in romanian] != [f["text"] for f in english]
    door = next(f for f in romanian if f["kind"] == "door")
    assert door["text"] == "Ușa Ui2: lățime 0.80 m, conform etichetei de pe plan, înălțime 2.10"
    assert any(f["text"] == "Declarat: 60 persoane folosesc acest nivel" for f in romanian)
    # ids, kinds, values and what marks them on the plan do not depend on the language
    strip = lambda facts: [{k: v for k, v in f.items() if k not in ("text", "file", "layer")} for f in facts]  # noqa: E731
    assert strip(english) == strip(romanian)
    # the door's width is still read out of the sentence and held against the quoted minimum
    quote = "usile de evacuare au latimea libera de minimum 0,90 m"
    assert numeric_check([door["text"]], quote)["result"] == "violates"


def test_the_model_is_told_which_language_to_write_and_the_prompt_version_does_not_move():
    from app.grounding.findings import SYSTEM_PROMPT, system_prompt
    from app.grounding.run_record import prompt_version
    assert system_prompt() == SYSTEM_PROMPT and "in English" in SYSTEM_PROMPT
    romanian = system_prompt("ro")
    assert "in Romanian, with diacritics" in romanian and "in English" not in romanian
    assert "'Declarat:'" in romanian                    # how a declared fact starts in that language
    assert "copied word for word" in romanian           # the rules themselves are untouched
    with use("ro"):
        assert system_prompt() == romanian
    # English runs made before languages existed are not out of date because of this
    assert prompt_version(SYSTEM_PROMPT) == prompt_version(system_prompt("en"))


def test_a_run_records_its_language_and_a_change_of_language_makes_it_out_of_date():
    from app.grounding.run_record import inputs, outdated
    base = dict(files=[], declared=None, rulebooks=[], regulations=[], prompt="p")
    english, romanian = inputs(**base), inputs(**base, language="ro")
    assert english["language"] == "en" and romanian["language"] == "ro"
    assert outdated(english, english) == []
    before_languages = {k: v for k, v in english.items() if k != "language"}
    assert outdated(before_languages, english) == []            # an old run counts as English
    assert outdated(english, romanian) == ["The language of the findings changed after this run"]
    with use("ro"):
        assert outdated(english, romanian) == ["Limba constatărilor s-a schimbat după această rulare"]


# --- through the API ------------------------------------------------------------

def test_an_organization_starts_in_the_language_of_sign_up_and_an_admin_can_change_it(client, signup, member, db):
    from app.models import AuditLog
    owner = signup("Birou RO", language="ro")
    listed = owner.get("/api/v1/organizations").json()
    assert [o["language"] for o in listed if o["is_current"]] == ["ro"]
    assert owner.get("/api/v1/auth/me").json()["organization_language"] == "ro"

    viewer = member(owner, "viewer")
    assert viewer.patch("/api/v1/organizations/current", json={"language": "en"}).status_code == 403
    assert owner.patch("/api/v1/organizations/current", json={"language": "de"}).status_code == 422
    changed = owner.patch("/api/v1/organizations/current", json={"language": "en"})
    assert changed.status_code == 200 and changed.json()["language"] == "en"
    record = db.query(AuditLog).filter(AuditLog.action == "org.language_changed").one()
    assert record.details["changes"] == {"language": {"from": "ro", "to": "en"}}


def test_a_person_keeps_their_own_interface_language(signup):
    owner = signup("Office")
    assert owner.get("/api/v1/auth/me").json()["language"] is None
    assert owner.put("/api/v1/auth/me/language", json={"language": "ro"}).json() == {"language": "ro"}
    assert owner.get("/api/v1/auth/me").json()["language"] == "ro"
    assert owner.put("/api/v1/auth/me/language", json={"language": "xx"}).status_code == 422


def test_emails_are_written_in_the_recipients_language(signup, outside, member):
    signup("Birou RO", language="ro")
    assert "Confirmă adresa de e-mail" in outside.emails[-1]["subject"]
    assert 'lang="ro"' in outside.emails[-1]["html"] and "Bine ai venit" in outside.emails[-1]["html"]
    signup("Office")
    assert outside.emails[-1]["subject"].startswith("Verify your email")


def test_the_rule_library_is_served_in_the_readers_language(world):
    english = next(b for b in world.owner.get("/api/v1/rules").json() if b["id"] == "ro-fire-p118")
    romanian = world.owner.client.get(
        "/api/v1/rules", headers={**world.owner.headers, "Accept-Language": "ro"}).json()
    romanian = next(b for b in romanian if b["id"] == "ro-fire-p118")
    assert english["title"] == "Fire safety, Romania" and romanian["title"] == "Securitate la incendiu, România"
    assert [r["id"] for r in english["rules"]] == [r["id"] for r in romanian["rules"]]
    assert romanian["rules"][0]["title"] == "Lipsește legenda rezistenței la foc"
    # and the next request, without the header, is English again
    assert {b["title"] for b in world.owner.get("/api/v1/rules").json()} == {"Fire safety, Romania", "Accessibility, Romania"}


def test_a_whole_analysis_and_its_report_are_in_the_organizations_language(world, outside, regulation, db):
    """Rules, the model's instructions, the facts it is shown, the run's record and the PDF."""
    fitz = pytest.importorskip("fitz")
    pytest.importorskip("reportlab")
    from app.models import AnalysisRun

    def narrow_door(prompt, schema):
        """What a careful model would answer in Romanian about the narrow door."""
        return {"findings": [{
            "severity": "critical", "title": "Ușă de evacuare mai îngustă decât minimul",
            "description": "Ușa U2 are 0,70 m lățime; o ușă de evacuare are nevoie de cel puțin 0,80 m.",
            "evidence_ids": [fact_id(prompt, "Ușa U2")], "regulation_id": "R1",
            "regulation_quote": "Latimea libera a usilor de evacuare este de cel putin 0,80 m",
            "recommendation": "Lărgește ușa U2 la cel puțin 0,80 m lățime liberă.",
        }], "not_assessed": []}

    assert world.owner.patch("/api/v1/organizations/current", json={"language": "ro"}).status_code == 200
    run, findings = analyse(world, outside, narrow_door)

    asked = outside.prompts[-1]
    assert "in Romanian, with diacritics" in asked["system"]
    assert "Ușa" in asked["prompt"]                                  # the facts it was shown

    stored = db.query(AnalysisRun).filter(AnalysisRun.id == run["id"]).one()
    assert stored.config["inputs"]["language"] == "ro"

    rule_titles = [f["title"] for f in findings if (f["metadata"].get("rule") or {}).get("id")]
    assert rule_titles and all(re.search("[ăâîșț]", title) for title in rule_titles), rule_titles
    kept = next(f for f in findings if f["title"].startswith("Ușă de evacuare"))     # the model's finding
    assert any("Ușa U2" in fact["text"] for fact in kept["metadata"]["facts"])

    report = world.owner.post("/api/v1/reports/generate", json={"analysis_run_id": run["id"], "async_generation": False})
    assert report.status_code == 200, report.text[:300]
    text = " ".join("".join(page.get_text() for page in fitz.open(stream=report.content, filetype="pdf")).split())
    for expected in ("Raport de conformitate a clădirii", "Documentație:", "Constatări în detaliu", "Pagina 1"):
        assert expected in text, expected
    assert "Executive Summary" not in text and "Page 1" not in text

    # Back to English: the finished run is now out of date, and says so in the reader's language
    world.owner.patch("/api/v1/organizations/current", json={"language": "en"})
    again = world.owner.get(f"/api/v1/analysis/submissions/{world.submission_id}/runs").json()
    assert next(r for r in again if r["id"] == run["id"])["outdated"] == [
        "The language of the findings changed after this run"]


# --- a rule's finding in the reader's language ------------------------------------

def test_a_rule_finding_is_worded_again_in_the_readers_language():
    from app.rules.library import reword, rule_index
    rule = rule_index()["RO-FIRE-110"]
    english = rule.finding(tag="Ui2", width=0.8, minimum=0.9)
    with use("ro"):
        romanian = rule.finding(tag="Ui2", width=0.8, minimum=0.9)
    parts = ("title", "description", "recommendation")

    assert english["rule"]["values"] == {"tag": "Ui2", "width": 0.8, "minimum": 0.9}
    with use("ro"):
        shown = reword(english)
    assert {p: shown[p] for p in parts} == {p: romanian[p] for p in parts}
    assert shown["rule"]["title"] == romanian["rule"]["title"]
    assert reword(romanian) == {**english, "rule": {**english["rule"]}}       # and back again
    assert english["title"].startswith("Escape door")                          # the stored finding is untouched


def test_findings_written_before_values_were_kept_are_read_back_from_their_text():
    from app.rules.library import reword, rule_index
    for rule_id, values in (("RO-FIRE-110", dict(tag="Ui2", width=0.8, minimum=0.9)),
                            ("RO-FIRE-003", dict(value=21.0, unit="m")),
                            ("RO-FIRE-001", {})):
        rule = rule_index()[rule_id]
        old = rule.finding(**values)
        old["rule"] = {k: v for k, v in old["rule"].items() if k != "values"}   # as stored by an earlier release
        with use("ro"):
            expected = rule.finding(**values)
            shown = reword(old)
        assert shown["title"] == expected["title"], rule_id
        assert shown["description"] == expected["description"], rule_id
        assert shown["recommendation"] == expected["recommendation"], rule_id


def test_a_finding_that_no_longer_matches_its_rule_is_left_as_it_is():
    from app.rules.library import reword, rule_index
    rule = rule_index()["RO-FIRE-110"]
    finding = rule.finding(tag="Ui2", width=0.8, minimum=0.9)
    with use("ro"):
        edited = {**finding, "description": "A reviewer rewrote this."}
        assert reword(edited) == edited
        older = {**finding, "rule": {**finding["rule"], "version": finding["rule"]["version"] + 1}}
        assert reword(older) == older
        model = {"title": "Stair too steep", "description": "…", "method": "model"}
        assert reword(model) == model
        assert reword(None) == {}


def test_findings_and_the_comparison_reach_the_reader_in_their_language(world, outside, regulation):
    run, findings = analyse(world, outside)
    english = [f for f in findings if (f["metadata"].get("rule") or {}).get("id")]
    assert english and not any(re.search("[ăâîșț]", f["title"]) for f in english)

    romanian = world.owner.client.get(
        f"/api/v1/analysis/submissions/{world.submission_id}/findings", params={"analysis_run_id": run["id"]},
        headers={**world.owner.headers, "Accept-Language": "ro"}).json()
    by_id = {f["id"]: f for f in romanian}
    for finding in english:
        shown = by_id[finding["id"]]
        assert shown["title"] != finding["title"] and shown["metadata"]["title"] == shown["title"]
        assert shown["metadata"]["rule"]["id"] == finding["metadata"]["rule"]["id"]
    # reading in Romanian changed nothing that is stored
    again = world.owner.get(f"/api/v1/analysis/submissions/{world.submission_id}/findings",
                            params={"analysis_run_id": run["id"]}).json()
    assert [f["title"] for f in again] == [f["title"] for f in findings]


# --- sentences the server wrote earlier, in the reader's language -----------------

def test_a_stored_reason_is_written_again_in_the_readers_language():
    with use("en"):
        english = tr("The knowledge base has no regulations for this topic{category}. "
                     "Add the relevant regulation to the knowledge base and run the analysis again.",
                     category=tr(" (category: {category})", category="accessibility"))
        bare = tr("The knowledge base has no regulations for this topic{category}. "
                  "Add the relevant regulation to the knowledge base and run the analysis again.", category="")
        quoted = tr("The quoted words are not in the regulation it cites ({title})", title="P 118-1/2025")
        limit = tr("The drawing value ({measured:g} m) meets the quoted {kind} ({limit:g} m), so there is nothing to report",
                   measured=0.9, kind=tr("minimum"), limit=0.8)
    romanian = i18n.said_in("ro", english)
    assert romanian == ("Baza de normative nu conține niciun normativ pentru acest subiect (categoria: accesibilitate). "
                        "Adaugă normativul potrivit în baza de normative și rulează din nou analiza.")
    assert i18n.said_in("en", romanian) == english and i18n.said_in("en", english) == english
    assert "(categoria" not in i18n.said_in("ro", bare) and i18n.said_in("ro", bare).startswith("Baza de normative")
    assert i18n.said_in("ro", quoted) == "Cuvintele citate nu se regăsesc în normativul indicat (P 118-1/2025)"
    assert i18n.said_in("ro", limit) == ("Valoarea din planșă (0.9 m) respectă minimul citat (0.8 m), "
                                         "deci nu este nimic de semnalat")


def test_what_a_person_or_the_model_wrote_is_not_touched():
    for text in ("The facts do not give door and window swing envelopes.", "Service stair is not an evacuation route",
                 "A reviewer's note about page 3", "", None):
        assert i18n.said_in("ro", text) == text


def test_a_runs_reasons_reach_the_reader_in_their_language(world, db):
    from sqlalchemy.orm.attributes import flag_modified
    from app.models import AnalysisRun
    reason = ("The knowledge base has no regulations for this topic (category: accessibility). "
              "Add the relevant regulation to the knowledge base and run the analysis again.")
    model_wrote = [{"topic": "Door swing", "reason": "The drawing does not say which way doors open."}]
    run = db.query(AnalysisRun).filter(AnalysisRun.id == world.run_id).one()
    run.config = {**(run.config or {}), "coverage": {
        "accessibility": {"status": "not_assessed", "reason": reason, "findings": 0},
        "fire_safety": {"status": "assessed", "not_assessed": model_wrote,
                        "discarded": [{"title": "Stair too steep", "reason": "Duplicate of another finding"}]}}}
    flag_modified(run, "config")
    db.commit()

    url = f"/api/v1/analysis/submissions/{world.submission_id}/runs"
    pick = lambda runs: next(r for r in runs if r["id"] == str(world.run_id))["coverage"]   # noqa: E731
    stored = pick(world.owner.get(url).json())
    assert stored["accessibility"]["reason"] == reason                 # no language asked for: as stored

    romanian = {**world.owner.headers, "Accept-Language": "ro"}
    shown = pick(world.owner.client.get(url, headers=romanian).json())
    assert shown["accessibility"]["reason"].startswith("Baza de normative nu conține niciun normativ")
    assert shown["fire_safety"]["discarded"] == [{"title": "Stair too steep", "reason": "Dublură a altei constatări"}]
    assert shown["fire_safety"]["not_assessed"] == model_wrote          # the model's words are not ours to reword
    one = world.owner.client.get(f"/api/v1/analysis/runs/{world.run_id}", headers=romanian)
    if one.status_code == 200:
        assert one.json()["coverage"]["accessibility"]["reason"].startswith("Baza de normative")


def test_a_rulebooks_change_history_is_read_in_the_readers_language():
    from app.rules.library import load_rulebooks, read_books, read_wording, validate_wording
    book = load_rulebooks()["ro-fire-p118"]
    english, romanian = book.history("en"), book.history("ro")
    assert [e["version"] for e in romanian] == [e["version"] for e in english]
    assert romanian[-1]["changes"][0].startswith("Prima carte de reguli")
    assert english[-1]["changes"][0].startswith("First rulebook")
    assert romanian[0]["version"] == book.version and len(romanian[0]["changes"]) == len(english[0]["changes"])
    # a translation that leaves a change out is refused
    raw = next(b for b in read_books() if b["id"] == book.id)
    wording = dict(read_wording(book.id)["ro"])
    wording["changelog"] = {book.version: wording["changelog"][book.version][:-1]}
    assert any("not all worded" in e for e in validate_wording(raw, wording))
