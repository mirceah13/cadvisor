"""
Letters a PDF's fonts do not name.

Some PDFs (many Romanian regulations among them) embed fonts that do not say
which character a few of their glyphs stand for, so ă, ș and ț are read as the
"unknown character" mark and "clădirilor" comes out as "cl?dirilor". The glyph
itself is still told apart: within one document, one glyph of one font is
always the same letter. So the letter is worked out once per glyph, from the
words it appears in, and put back everywhere.

No word list of the whole language is needed: a few hundred common words that
have exactly one way to be completed settle a glyph that occurs thousands of
times.
"""

import re
from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

UNKNOWN = "\ufffd"
LETTERS = "ășțâî"

# Common Romanian words with one of the letters, each completed in only one way.
_WORDS = """
și să că în din până după către față fără între această aceste acești această același aceeași
când cât câte atât dacă decât însă încât înainte înapoi împreună întotdeauna următoarele următoare
următorul trebuie să fie următor clădire clădiri clădirii clădirilor construcții construcție construcțiilor
spațiu spații spațiul spațiilor lățime lățimea înălțime înălțimea lungime adâncime suprafață suprafața
suprafețe ușă uși ușa ușilor ușile scară scări scările rampă rampe rampa pantă panta nivel situație
situații situația funcție funcțiune funcțiuni condiții condițiile cerință cerințe cerințele prevăzute
prevăzut prevăzută prevede măsuri măsură siguranță siguranța circulație circulația circulații utilizare
utilizării persoană persoane persoanelor persoanele dizabilități dizabilitate accesibilă accesibile
încăpere încăperi încăperile încăperilor mâna mână mâini curentă curente cămin cămine număr numărul
două trei până față oricare fiecare întreaga întreg stânga dreapta țară țării oraș orașe română
românesc românia legislație legislației aplică aplicare realizează realizarea asigură asigurarea
asigurată asigurate următoarelor exterioară exterioare interioară interioare minimă minimum maximă
liberă libere destinație destinația destinate fără totuși astfel așa așezare așezat poziție poziția
direcție direcția secțiune secțiunea porțiune porțiuni acțiune acționare protecție protecția
informații informare instalații instalațiilor evacuare ieșire ieșiri ieșirile intrări intrare
recomandă recomandat obligatoriu obligatorie necesară necesare
""".split()

_WORD = re.compile(rf"[^\W\d_{UNKNOWN}]*{UNKNOWN}[^\W\d_]*|[^\W\d_]+{UNKNOWN}?[^\W\d_]*", re.UNICODE)


def _vocabulary(extra: Optional[Iterable[str]] = None) -> set:
    words = {w.lower() for w in _WORDS if any(c in w for c in LETTERS)}
    for text in extra or ():
        words.update(w.lower() for w in re.findall(r"[^\W\d_]+", text) if any(c in w.lower() for c in LETTERS))
    return words


def _glyph_words(doc: Any) -> Iterable[Tuple[str, int, List[Tuple[str, int]]]]:
    """Every word with exactly one unknown glyph: its font, the glyph, and the word's characters."""
    for page in doc:
        for span in page.get_texttrace():
            word: List[Tuple[str, int]] = []
            for code, glyph, *_ in list(span["chars"]) + [(32, 0)]:
                char = chr(code)
                if char == UNKNOWN or char.isalpha():
                    word.append((char, glyph))
                    continue
                unknown = [g for c, g in word if c == UNKNOWN]
                if unknown:
                    yield span["font"], unknown[0] if len(unknown) == 1 else -1, word
                word = []


def learn(doc: Any, extra: Optional[Iterable[str]] = None) -> Dict[Tuple[str, int], str]:
    """
    Which letter each unnamed glyph of the document stands for: {(font, glyph): letter}.
    A glyph is settled only by words that can be completed in exactly one way,
    and only when those words agree. Its case comes from the letters around it.
    """
    vocabulary = _vocabulary(extra)
    votes: Dict[Tuple[str, int], Counter] = defaultdict(Counter)
    case: Dict[Tuple[str, int], Counter] = defaultdict(Counter)
    for font, glyph, word in _glyph_words(doc):
        if glyph < 0:
            continue
        at = next(i for i, (c, _) in enumerate(word) if c == UNKNOWN)
        others = [c for c, _ in word if c != UNKNOWN]
        # among capitals the glyph is a capital; after a small letter it is a small one
        if others and all(c.isupper() for c in others):
            case[(font, glyph)]["upper"] += 1
        elif at > 0 and word[at - 1][0].islower():
            case[(font, glyph)]["lower"] += 1
        fits = [letter for letter in LETTERS
                if "".join(letter if c == UNKNOWN else c for c, _ in word).lower() in vocabulary]
        if len(fits) == 1:
            votes[(font, glyph)][fits[0]] += 1

    letters: Dict[Tuple[str, int], str] = {}
    for key, counted in votes.items():
        (letter, most), *rest = counted.most_common(2)
        if rest and rest[0][1] * 10 > most:      # the words disagree: leave the glyph alone
            continue
        capital = case[key]["upper"] > case[key]["lower"]
        letters[key] = letter.upper() if capital else letter
    # A font has one glyph per letter and case. Of two glyphs read as the same small
    # letter, the one never seen after a small letter is the capital (it starts sentences).
    by_letter: Dict[Tuple[str, str], List[Tuple[str, int]]] = defaultdict(list)
    for key, letter in letters.items():
        by_letter[(key[0], letter)].append(key)
    for (font, letter), keys in by_letter.items():
        if letter.islower() and len(keys) == 2:
            never_inside = [k for k in keys if not case[k]["lower"]]
            if len(never_inside) == 1:
                letters[never_inside[0]] = letter.upper()
    return letters


def blocks(page: Any, letters: Dict[Tuple[str, int], str]) -> List[Dict[str, Any]]:
    """
    The page's text blocks as `page.get_text("dict")` gives them, with the learned
    letters put back. A mark that stands for no letter (a bullet, a rule) is dropped.
    """
    if not letters:
        return page.get_text("dict")["blocks"]
    glyph_at: Dict[Tuple[int, int], Tuple[str, int]] = {}
    for span in page.get_texttrace():
        for code, glyph, origin, *_ in span["chars"]:
            if chr(code) == UNKNOWN:
                glyph_at[(round(origin[0] * 10), round(origin[1] * 10))] = (span["font"], glyph)
    out = page.get_text("rawdict")["blocks"]
    for block in out:
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                chars = []
                for char in span.pop("chars", []):
                    c = char["c"]
                    if c == UNKNOWN:
                        key = glyph_at.get((round(char["origin"][0] * 10), round(char["origin"][1] * 10)))
                        c = letters.get(key, "") if key else ""
                    chars.append(c)
                span["text"] = "".join(chars)
    return out


def has_unknown(doc: Any, pages: int = 20) -> bool:
    """Does the document have unnamed glyphs at all? Looks at the first pages only."""
    return any(UNKNOWN in doc[i].get_text() for i in range(min(pages, len(doc))))


_WORD = re.compile(r"^[\(\"„]?(?:[A-ZĂÂÎȘȚ]?[a-zăâîșț]{2,}|[A-ZĂÂÎȘȚ]{3,})(?:-[a-zăâîșț]+)?[\)\".,;:!?”]*$")
_CAPTION = re.compile(r"^\s*(fig|figura|tabel|tabelul|anexa)\b", re.I)


def figure_words(text: str) -> str:
    """
    What can be read in the text a figure gave when it was put through character recognition.
    A drawing gives mostly strokes read as "| ae |) = let) ||"; only the lines that are
    mostly words (a caption, a label such as "mână curentă pe ambele părți") are kept.
    """
    kept = []
    for line in (text or "").splitlines():
        tokens = line.split()
        words = [t for t in tokens if _WORD.match(t)]
        if _CAPTION.match(line) and len(words) >= 1:
            kept.append(" ".join(tokens))
        elif len(words) >= 2 and len(words) >= 0.6 * len(tokens):
            kept.append(" ".join(tokens))
    return "\n".join(kept)
