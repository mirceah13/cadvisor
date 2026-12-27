"""
The language of what the server writes for people: findings, the reasons a
check was not assessed, the report, emails.

English is written in the code, where it is used:

    from app.core.i18n import tr
    reason = tr("{name} was added {when}", name=file, when=when)

and `RO` below holds the Romanian for each such sentence. A sentence without a
Romanian entry comes out in English; tests/test_i18n.py fails when one is
missing or when its placeholders differ.

The language is set once around a piece of work (`with use("ro"): ...`) and
read wherever text is written, so it does not have to be passed through every
function. Outside any `use`, it is English.
"""
import re
import string
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator, Optional

LANGUAGES = ("en", "ro")
DEFAULT = "en"
NAMES = {"en": "English", "ro": "Romanian"}

_current: ContextVar[str] = ContextVar("language", default=DEFAULT)


def normalise(value: Optional[str]) -> str:
    """'ro-RO', 'RO' → 'ro'; anything we do not have → English."""
    code = str(value or "").strip().lower()[:2]
    return code if code in LANGUAGES else DEFAULT


def current() -> str:
    return _current.get()


@contextmanager
def use(language: Optional[str]) -> Iterator[str]:
    token = _current.set(normalise(language))
    try:
        yield _current.get()
    finally:
        _current.reset(token)


def enter(language: Optional[str]):
    """Set the language without a `with` block; hand the result to `leave`."""
    return _current.set(normalise(language))


def leave(token) -> None:
    _current.reset(token)


def tr(text: str, /, **values: Any) -> str:
    """`text` in the current language, with `{placeholders}` filled in."""
    return tr_in(_current.get(), text, **values)


def tr_in(language: Optional[str], text: str, /, **values: Any) -> str:
    template = RO.get(text, text) if normalise(language) == "ro" else text
    return template.format(**values) if values else template


def read_back(template: str, text: str, empty: bool = False) -> Optional[dict]:
    """The values that turn a template into this text, or None if it is not this template's text."""
    pattern, numeric, seen = "", {}, set()
    for literal, name, spec, _ in string.Formatter().parse(template):
        pattern += re.escape(literal)
        if name is None:
            continue
        if name in seen:
            pattern += f"(?P={name})"
        else:
            seen.add(name)
            pattern += f"(?P<{name}>.{'*' if empty else '+'}?)"
        if spec and spec[-1] in "fFgGeEd%n":
            numeric[name] = int if spec[-1] == "d" else float
    match = re.fullmatch(pattern, text, flags=re.DOTALL)
    if not match:
        return None
    values: dict = dict(match.groupdict())
    for name, kind in numeric.items():
        try:
            values[name] = kind(values[name])
        except ValueError:
            return None
    return values


def _literal(template: str) -> int:
    return sum(len(literal) for literal, _, _, _ in string.Formatter().parse(template))


def said_in(language: Optional[str], text: Optional[str]) -> Optional[str]:
    """
    A sentence this server wrote earlier, in another language.

    Reasons are stored as sentences in the language of their run. One that is a
    sentence of ours is taken apart and written again; anything else (what a
    person or the model wrote) comes back as it is.
    """
    if not text or not isinstance(text, str):
        return text
    language = normalise(language)
    if text in RO:                                   # a word or sentence with nothing filled in
        return RO[text] if language == "ro" else text
    if text in _english():
        return text if language == "ro" else _english()[text]
    for english, romanian in _SENTENCES():
        for source in (english, romanian):
            values = read_back(source, text, empty=True)
            if values is None:
                continue
            values = {k: said_in(language, v) if isinstance(v, str) else v for k, v in values.items()}
            try:
                return (romanian if language == "ro" else english).format(**values)
            except (KeyError, ValueError, IndexError):
                return text
    return text


_sentences: list = []
_back: dict = {}


def _english() -> dict:
    """Romanian → English, for the entries that read differently in the two."""
    if not _back:
        _back.update({r: e for e, r in RO.items() if r != e})
    return _back


def _SENTENCES() -> list:
    """Whole sentences first: the longer its fixed words, the less a template can match by accident."""
    if not _sentences:
        _sentences.extend(sorted(((e, r) for e, r in RO.items() if _literal(e) >= 12),
                                 key=lambda pair: -_literal(pair[0])))
    return _sentences


def of_run(config: Optional[dict]) -> str:
    """The language an analysis run was written in (runs before this was recorded: English)."""
    return normalise(((config or {}).get("inputs") or {}).get("language"))


# English sentence → Romanian. Grouped by where the sentence is written.
RO = {
    "The analysis stopped before it finished. Start it again.": "Analiza s-a oprit înainte de a se încheia. Pornește-o din nou.",
    # --- hardening (app.core.hardening, app.services.upload_safety) ---
    "Too many requests. Wait a minute and try again.": "Prea multe cereri. Așteaptă un minut și încearcă din nou.",
    "The file's content does not match its type ({type}).": "Conținutul fișierului nu corespunde tipului său ({type}).",
    "The file was refused: the antivirus scan found {name}.": "Fișierul a fost refuzat: scanarea antivirus a găsit {name}.",
    "The file could not be checked for viruses right now. Try again in a few minutes.":
        "Fișierul nu a putut fi verificat de viruși acum. Încearcă din nou peste câteva minute.",
    # --- accessibility rules (app.services.accessibility_analyzer) ---
    "the building is a dwelling": "clădirea este de locuit",
    "the building is not a dwelling": "clădirea nu este de locuit",
    # --- the sample project (app.services.sample_project) ---
    "Sample project: small office": "Proiect exemplu: birouri mici",
    "A made-up office floor with a few deliberate problems, to try a review from start to finish. "
    "Delete it whenever you like.":
        "Un etaj de birouri inventat, cu câteva probleme lăsate intenționat, ca să încerci o verificare de la "
        "început până la sfârșit. Îl poți șterge oricând.",
    "Ground floor plan": "Plan parter",
    "Door U2 is on the escape route and is narrower and lower than the regulation asks. "
    "Run the analysis to see how that is reported.":
        "Ușa U2 este pe calea de evacuare și este mai îngustă și mai joasă decât cere normativul. "
        "Rulează analiza ca să vezi cum este semnalat acest lucru.",

    # --- facts read from a drawing (app.grounding.evidence) ---
    # Sizes keep the decimal point and the unit they have on the plan: the
    # numbers are compared in code with the limits quoted from the regulation.
    "Room '{name}'": "Încăperea „{name}”",
    "clear height {height} m": "înălțime liberă {height} m",
    "area {area} m²": "suprafață {area} m²",
    "floor finish: {finish}": "finisaj pardoseală: {finish}",
    "{count} {elements} modelled": "{count} {elements} modelate",
    "beams": "grinzi",
    "slabs": "planșee",
    "columns": "stâlpi",
    "walls": "pereți",
    ", {count} on this drawing": ", {count} pe această planșă",
    "Door{tag}: width {width:.2f} m as tagged on the plan{height}{times}":
        "Ușa{tag}: lățime {width:.2f} m, conform etichetei de pe plan{height}{times}",
    ", height {height:.2f}": ", înălțime {height:.2f}",
    "plan geometry": "geometria planului",
    "{count} room outlines on the plan, {area:.0f} m² of floor area in all":
        "{count} contururi de încăperi pe plan, {area:.0f} m² de suprafață în total",
    "Built area {area:.0f} m², measured from the building outline":
        "Arie construită {area:.0f} m², măsurată pe conturul clădirii",
    "Longest escape length measured on the plan: {length:.1f} m, from room {room} to the nearest of "
    "{ways} way(s) out found; {inside:.1f} m of it is inside the room. Measured straight across empty "
    "rooms, so the real route is not shorter":
        "Cea mai mare lungime de evacuare măsurată pe plan: {length:.1f} m, din încăperea {room} până la cea mai "
        "apropiată dintre cele {ways} ieșiri găsite; {inside:.1f} m sunt în interiorul încăperii. Măsurată în linie "
        "dreaptă prin încăperi goale, deci traseul real nu este mai scurt",
    "The ways out found on the plan are between {low:.1f} and {high:.1f} m apart":
        "Ieșirile găsite pe plan sunt la {low:.1f} până la {high:.1f} m una de alta",
    "Stair flight width {width:.2f} m, measured from the treads drawn on the plan":
        "Lățimea rampei scării {width:.2f} m, măsurată pe treptele desenate pe plan",
    "Stair tread depth {depth:.0f} cm, measured from the treads drawn on the plan":
        "Lățimea treptei {depth:.0f} cm, măsurată pe treptele desenate pe plan",
    "Window{tag}: tagged {a:.2f} x {b:.2f}{sill}{times}": "Fereastra{tag}: etichetată {a:.2f} x {b:.2f}{sill}{times}",
    ", sill height {sill:.2f} m": ", înălțime parapet {sill:.2f} m",
    "door tags": "etichete uși",
    "stair geometry": "geometria scării",
    "window tags": "etichete ferestre",
    "building data table": "tabelul cu datele clădirii",
    "Declared by the submitter": "Declarat de proiectant",
    "Declared: {text}": "Declarat: {text}",
    "building use: {use}": "destinația clădirii: {use}",
    "building height {height:g} m": "înălțimea clădirii {height:g} m",
    "the building has sprinklers": "clădirea are instalație de sprinklere",
    "the building has no sprinklers": "clădirea nu are instalație de sprinklere",
    "{count} people use this floor": "{count} persoane folosesc acest nivel",
    "{count} people use the building": "{count} persoane folosesc clădirea",
    "{count} exits from this floor": "{count} ieșiri de pe acest nivel",
    "{count} stairs serve as escape stairs": "{count} scări de evacuare",
    "doors on the escape route: {tags}": "uși pe calea de evacuare: {tags}",
    " · layer {layer}": " · strat {layer}",

    # --- where a rule finding is (app.services.fire_safety_analyzer) ---
    "Floor plans": "Planuri de nivel",
    "All drawings": "Toate planșele",
    "Drawing annotations": "Adnotările planșei",
    " and fire-rated elements": " și elemente rezistente la foc",

    # --- why a model finding was dropped (app.grounding.findings) ---
    "Untitled": "Fără titlu",
    "Not a finding object": "Nu este o constatare",
    "No title or description": "Fără titlu sau descriere",
    "Unknown severity '{severity}'": "Gravitate necunoscută „{severity}”",
    "Cites no regulation excerpt it was given": "Nu citează niciun fragment de normativ dintre cele primite",
    "Regulation quote missing or too short to verify": "Citatul din normativ lipsește sau este prea scurt pentru a fi verificat",
    "The quoted words are not in the regulation it cites ({title})":
        "Cuvintele citate nu se regăsesc în normativul indicat ({title})",
    "Points at no fact read from the drawings": "Nu indică niciun fapt citit din planșe",
    "The drawing value ({measured:g} m) meets the quoted {kind} ({limit:g} m), so there is nothing to report":
        "Valoarea din planșă ({measured:g} m) respectă {kind} citat ({limit:g} m), deci nu este nimic de semnalat",
    "minimum": "minimul",
    "maximum": "maximul",
    "Duplicate of another finding": "Dublură a altei constatări",

    # --- why a check was not assessed (app.services.analysis) ---
    "No drawing has been uploaded. Add the plans (DWG, DXF, IFC or PDF) and run the analysis again.":
        "Nu a fost încărcată nicio planșă. Adaugă planurile (DWG, DXF, IFC sau PDF) și rulează din nou analiza.",
    "Nothing relevant to this check could be read from the uploaded drawings.":
        "Din planșele încărcate nu a putut fi citit nimic relevant pentru această verificare.",
    "The knowledge base has no regulations for this topic{category}. "
    "Add the relevant regulation to the knowledge base and run the analysis again.":
        "Baza de normative nu conține niciun normativ pentru acest subiect{category}. "
        "Adaugă normativul potrivit în baza de normative și rulează din nou analiza.",
    " (category: {category})": " (categoria: {category})",
    # knowledge base categories, as named in a reason
    "fire_safety": "securitate la incendiu",
    "accessibility": "accesibilitate",
    "building_code": "reglementări de construcții",
    "electrical": "instalații electrice",
    "plumbing": "instalații sanitare",
    "mechanical": "instalații mecanice",
    "The analysis did not complete.": "Analiza nu s-a încheiat.",

    # --- the model service (app.services.llm) ---
    "No credentials for the hosted model. Set OPENAI_API_KEY for the API and worker.":
        "Lipsesc datele de acces pentru modelul găzduit. Setează OPENAI_API_KEY pentru API și worker.",
    "No credentials for the hosted model. Set ANTHROPIC_API_KEY for the API and worker.":
        "Lipsesc datele de acces pentru modelul găzduit. Setează ANTHROPIC_API_KEY pentru API și worker.",
    "The hosted model rejected the credentials. Set OPENAI_API_KEY for the API and worker.":
        "Modelul găzduit a respins datele de acces. Setează OPENAI_API_KEY pentru API și worker.",
    "The hosted model rejected the credentials. Set ANTHROPIC_API_KEY for the API and worker.":
        "Modelul găzduit a respins datele de acces. Setează ANTHROPIC_API_KEY pentru API și worker.",
    "The hosted model is not installed on this server (pip install openai)":
        "Modelul găzduit nu este instalat pe acest server (pip install openai)",
    "The hosted model is not installed on this server (pip install anthropic)":
        "Modelul găzduit nu este instalat pe acest server (pip install anthropic)",
    "This OpenAI account is not allowed to use the configured model":
        "Acest cont OpenAI nu are voie să folosească modelul configurat",
    "This Anthropic account is not allowed to use the configured model":
        "Acest cont Anthropic nu are voie să folosească modelul configurat",
    "The OpenAI account has no credit left. Add credit under Billing on the OpenAI platform.":
        "Contul OpenAI nu mai are credit. Adaugă credit din secțiunea Billing a platformei OpenAI.",
    "The hosted model is rate limited right now. Run the analysis again in a minute.":
        "Modelul găzduit a atins limita de cereri. Rulează din nou analiza peste un minut.",
    "The hosted model did not answer within {seconds} seconds": "Modelul găzduit nu a răspuns în {seconds} secunde",
    "The model did not answer within {seconds} seconds": "Modelul nu a răspuns în {seconds} secunde",
    "The hosted model could not be reached from this server": "Modelul găzduit nu a putut fi contactat de pe acest server",
    "The hosted model returned an error ({code})": "Modelul găzduit a răspuns cu o eroare ({code})",
    "The hosted model call failed": "Apelul către modelul găzduit a eșuat",
    "The hosted model declined to answer this check": "Modelul găzduit a refuzat să răspundă la această verificare",
    "The hosted model returned no answer": "Modelul găzduit nu a dat niciun răspuns",
    "The hosted model's answer did not fit the expected format. Run the analysis again.":
        "Răspunsul modelului găzduit nu a avut formatul așteptat. Rulează din nou analiza.",
    "The model's answer was not in the expected format": "Răspunsul modelului nu a avut formatul așteptat",
    "The model service failed to answer (it may be short of memory)":
        "Serviciul modelului nu a răspuns (este posibil să nu aibă destulă memorie)",
    "The model service returned an unreadable answer": "Serviciul modelului a dat un răspuns care nu poate fi citit",

    # --- why a run is out of date (app.grounding.run_record) ---
    "after this run": "după această rulare",
    "between the two runs": "între cele două rulări",
    "{name} was replaced {when}": "{name} a fost înlocuit {when}",
    "{name} was added {when}": "{name} a fost adăugat {when}",
    "{name} was removed {when}": "{name} a fost eliminat {when}",
    "The building details changed {when}: {fields}": "Datele declarate ale clădirii s-au schimbat {when}: {fields}",
    "Rule book {book} was added {when}": "Setul de reguli {book} a fost adăugat {when}",
    "Rule book {book} changed from version {old} to {new}":
        "Setul de reguli {book} a trecut de la versiunea {old} la {new}",
    'The regulation "{title}" was added {when}': "Normativul „{title}” a fost adăugat {when}",
    'The regulation "{title}" was read again {when}': "Normativul „{title}” a fost citit din nou {when}",
    'The regulation "{title}" was removed {when}': "Normativul „{title}” a fost eliminat {when}",
    "The model's instructions changed {when}": "Instrucțiunile modelului s-au schimbat {when}",
    "The language of the findings changed {when}": "Limba constatărilor s-a schimbat {when}",

    # --- how two runs differ (app.grounding.run_compare) ---
    "One of these runs was made before findings carried a rule number, "
    "so its findings cannot be matched one to one with the other run's.":
        "Una dintre rulări a fost făcută înainte ca fiecare constatare să poarte numărul regulii, "
        "așa că aceste constatări nu pot fi puse în corespondență una câte una cu cele din cealaltă rulare.",
    "The model was shown a different set of drawings in the two runs, and its answers also vary from run to run.":
        "Modelul a primit alte planșe în cele două rulări, iar răspunsurile lui diferă oricum de la o rulare la alta.",
    "The model's answers vary from run to run, even on the same input.":
        "Răspunsurile modelului diferă de la o rulare la alta, chiar și pentru aceleași date.",
    "{name} was analysed in the earlier run but not in this one":
        "{name} a fost analizat în rularea anterioară, dar nu și în aceasta",
    "{name} was analysed in this run but not in the earlier one":
        "{name} a fost analizat în această rulare, dar nu și în cea anterioară",
    "{name} was not part of this run.": "{name} nu a făcut parte din această rulare.",
    "{name} was not part of the earlier run.": "{name} nu a făcut parte din rularea anterioară.",
    "What the run was given changed: {changes}.": "S-a schimbat ce a primit rularea: {changes}.",
    "The run was given the same input, so the way the product reads the drawing or applies this rule changed.":
        "Rularea a primit aceleași date, deci s-a schimbat felul în care produsul citește planșa sau aplică această regulă.",
    "The earlier run did not record what it was given. A rule gives the same result for the same input, "
    "so the input or the product changed in between.":
        "Rularea anterioară nu a reținut ce a primit. O regulă dă același rezultat pentru aceleași date, "
        "deci între timp s-au schimbat datele sau produsul.",
    "The same findings as the earlier run.": "Aceleași constatări ca în rularea anterioară.",
    "{count} new": "{count} noi",
    "{count} no longer reported": "{count} care nu mai apar",
    "{count} with a different severity": "{count} cu altă gravitate",
    "; {count} unchanged.": "; {count} neschimbate.",

    # --- billing (app.api.v1.endpoints.billing) ---
    "Plans are paid for online: start a checkout to change the plan.":
        "Planurile se plătesc online: pornește o plată pentru a schimba planul.",
    "Online payments are not set up for this installation.": "Plățile online nu sunt configurate pentru această instalare.",
    "The payment service did not accept the request: {reason}": "Serviciul de plăți nu a acceptat cererea: {reason}",
    "This plan cannot be bought online.": "Acest plan nu poate fi cumpărat online.",
    "The organization is already on this plan.": "Organizația are deja acest plan.",
    # account lifecycle
    "The password is not correct.": "Parola nu este corectă.",
    "This organization was deleted and is waiting to be removed for good.":
        "Această organizație a fost ștearsă și așteaptă eliminarea definitivă.",
    "You are the only owner of {organizations}. Make someone else an owner, or delete the organization, before "
    "deleting your account.":
        "Ești singurul proprietar al {organizations}. Numește un alt proprietar sau șterge organizația înainte de "
        "a-ți șterge contul.",
    "The name typed does not match the organization's name.": "Numele introdus nu se potrivește cu numele organizației.",
    "The paid plan could not be stopped automatically. Cancel it from the payment provider's page, or contact us.":
        "Planul plătit nu a putut fi oprit automat. Anulează-l din pagina procesatorului de plăți sau contactează-ne.",
    "There is no deleted organization that you can restore.": "Nu există nicio organizație ștearsă pe care o poți restaura.",
    "You already own this organization.": "Ești deja proprietarul acestei organizații.",
    "This organization already has a paid plan: change it from \"Manage subscription\".":
        "Organizația are deja un plan plătit: schimbă-l din „Gestionează abonamentul”.",

    # --- revised submissions (app.services.revision, and the report) ---
    "Carried over from the review completed on {date}: the drawing has not changed.":
        "Preluată din verificarea încheiată la {date}: planșa nu s-a schimbat.",
    "{name} was replaced by its revision, {revision}.": "{name} a fost înlocuită de revizia ei, {revision}.",
    "{revision} is a revision of {name}.": "{revision} este o revizie a planșei {name}.",
    "Since the previous review": "Față de verificarea anterioară",
    "The review completed on {date} by {name} asked for changes. This analysis is of the revised drawings.":
        "Verificarea încheiată la {date} de {name} a cerut modificări. Această analiză este a planșelor revizuite.",
    "The review completed on {date} by {name} approved the submission. This analysis was run afterwards.":
        "Verificarea încheiată la {date} de {name} a aprobat documentația. Această analiză a fost rulată ulterior.",
    "Drawing": "Planșă",
    "Unchanged": "Neschimbată",
    "Revised": "Revizuită",
    "Revised, replaces {name}": "Revizuită, înlocuiește {name}",
    "Added": "Adăugată",
    "Removed": "Eliminată",
    "Resolved: no longer reported ({count})": "Rezolvate: nu mai apar ({count})",
    "Still open: confirmed before and reported again ({count})": "Încă deschise: confirmate anterior și semnalate din nou ({count})",
    "New in this revision ({count})": "Noi în această revizie ({count})",
    "on a drawing that was revised": "pe o planșă care a fost revizuită",
    "on a drawing that has not changed": "pe o planșă care nu s-a schimbat",
    "Earlier review:": "Verificarea anterioară:",
    "reported again after the drawing was revised": "semnalată din nou după revizuirea planșei",

    # --- the PDF report (app.services.report) ---
    "Compliance Report - {name}": "Raport de conformitate - {name}",
    "Building Compliance Report": "Raport de conformitate a clădirii",
    "Organization:": "Organizație:",
    "Project:": "Proiect:",
    "Submission:": "Documentație:",
    "Analysis Date:": "Data analizei:",
    "Report Generated:": "Raport generat:",
    "Page {number} of {total}": "Pagina {number} din {total}",
    "DRAFT: the review is not complete": "CIORNĂ: verificarea nu este încheiată",
    "Review outcome: approved": "Rezultatul verificării: aprobat",
    "Review outcome: changes needed": "Rezultatul verificării: sunt necesare modificări",
    "Reviewed by {name} on {date}": "Verificat de {name} la {date}",
    "Review not complete": "Verificare neîncheiată",
    "This report is a draft: a reviewer has not yet completed the review of this analysis.":
        "Acest raport este o ciornă: un verificator nu a încheiat încă verificarea acestei analize.",
    "{accepted} confirmed · {rejected} dismissed · {needs_info} waiting for information · {pending} not decided":
        "{accepted} confirmate · {rejected} respinse · {needs_info} așteaptă informații · {pending} fără decizie",
    "Confirmed": "Confirmată",
    "Dismissed": "Respinsă",
    "Waiting for information": "Așteaptă informații",
    "Not decided": "Fără decizie",
    "Executive Summary": "Rezumat",
    "The analysis reported no findings.": "Analiza nu a semnalat nicio constatare.",
    "Severity": "Gravitate",
    "Findings": "Constatări",
    "Total": "Total",
    "What was checked": "Ce s-a verificat",
    "Check": "Verificare",
    "Result": "Rezultat",
    "Checked": "Verificat",
    "Not checked": "Neverificat",
    "Fixed rules": "Reguli fixe",
    "Fixed rules, then a language model": "Reguli fixe, apoi un model de limbaj",
    "A language model, on the regulation's text": "Un model de limbaj, pe textul normativului",
    "Could not be judged from the drawings": "Nu s-a putut aprecia din planșe",
    "Findings on the plan": "Constatările pe plan",
    "The numbers are those of the findings below.": "Numerele sunt cele ale constatărilor de mai jos.",
    "Detailed Findings": "Constatări în detaliu",
    "{severity} severity findings ({count})": "Constatări de gravitate: {severity} ({count})",
    "Dismissed by the reviewer ({count})": "Respinse de verificator ({count})",
    "The reviewer judged that these do not apply. They are kept here for the record.":
        "Verificatorul a apreciat că acestea nu se aplică. Sunt păstrate aici pentru evidență.",
    "Rule {id}, version {version}": "Regula {id}, versiunea {version}",
    "On the drawing:": "Pe planșă:",
    "Regulation:": "Normativ:",
    "&ldquo;{quote}&rdquo;": "&bdquo;{quote}&rdquo;",
    "A house rule of the rule library: it does not rest on a clause of the regulation.":
        "O regulă proprie a bibliotecii de reguli: nu se sprijină pe un articol din normativ.",
    "Recommendation:": "Recomandare:",
    "Reviewer decision:": "Decizia verificatorului:",
    "by {name} on {date}": "de {name}, la {date}",
    "Submission Details": "Detaliile documentației",
    "Analyzed Files": "Fișiere analizate",
    "File Name": "Nume fișier",
    "Size": "Mărime",
    "Fingerprint (SHA-256)": "Amprentă (SHA-256)",
    "Rules and regulations used": "Reguli și normative folosite",
    "Version": "Versiune",
    "{count} excerpts": "{count} fragmente",
    "What this report is": "Ce este acest raport",
    "CADVisor reads the drawings and compares what it finds with fixed rules and with the text of the "
    "regulations. It supports the decision of a qualified person; it is not a certified review and "
    "does not replace one. A check marked as not checked, and anything listed as not judged, was "
    "not examined at all: the absence of a finding there says nothing about compliance.":
        "CADVisor citește planșele și compară ce găsește cu reguli fixe și cu textul normativelor. "
        "Sprijină decizia unei persoane calificate; nu este o verificare atestată și nu o înlocuiește. "
        "O verificare marcată ca neverificată și tot ce apare ca neapreciat nu au fost examinate deloc: "
        "lipsa unei constatări acolo nu spune nimic despre conformitate.",
    "Reviewer": "Verificator",
    "Date and signature": "Data și semnătura",

    # --- values from the database shown in the report (app.services.report._label) ---
    "Critical": "Critică",
    "High": "Ridicată",
    "Medium": "Medie",
    "Warning": "Avertisment",
    "Low": "Scăzută",
    "Info": "Informare",
    "Pending": "În așteptare",
    "Accepted": "Acceptată",
    "Rejected": "Respinsă",
    "Modified": "Modificată",
    "Needs info": "Necesită informații",
    "Fire safety": "Securitate la incendiu",
    "Accessibility": "Accesibilitate",
    "General compliance": "Conformitate generală",
    "Building code": "Reglementări de construcții",
    "Residential code": "Clădiri de locuit",
    "Commercial code": "Clădiri comerciale",
    "Electrical code": "Instalații electrice",
    "Plumbing code": "Instalații sanitare",
    "Mechanical code": "Instalații mecanice",
    "Electrical": "Instalații electrice",
    "Plumbing": "Instalații sanitare",
    "Mechanical": "Instalații mecanice",
}
