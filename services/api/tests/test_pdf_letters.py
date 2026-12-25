"""Letters a PDF's fonts do not name are worked out from the words they appear in."""
from app.grounding import pdf_letters
from app.grounding.pdf_letters import UNKNOWN


class Page:
    """A stand-in for a PDF page: lines of text, where a pair (glyph, shown) is an unnamed glyph."""

    def __init__(self, *lines, font="Times"):
        self.font, self.lines = font, lines

    def _chars(self, line, y):
        out = []
        for x, c in enumerate(line):
            code, glyph = (ord(UNKNOWN), c) if isinstance(c, int) else (ord(c), 1000 + ord(c))
            out.append((code, glyph, (float(x), float(y)), (x, y, x + 1, y + 1)))
        return out

    def get_texttrace(self):
        return [{"font": self.font, "chars": self._chars(line, y)} for y, line in enumerate(self.lines)]

    def get_text(self, kind="text"):
        if kind == "text":
            return "\n".join("".join(UNKNOWN if isinstance(c, int) else c for c in line) for line in self.lines)
        spans = [{"font": self.font, "chars": [{"c": chr(code), "origin": origin} for code, _, origin, _ in self._chars(line, y)]}
                 for y, line in enumerate(self.lines)]
        return {"blocks": [{"type": 0, "lines": [{"spans": [span]} for span in spans]}]}


def line(text, **glyphs):
    """'cl1diri 2i spa3iu' with 1, 2, 3 standing for unnamed glyphs 1, 2, 3."""
    return [int(c) if c.isdigit() else c for c in text]


def text_of(page, letters):
    return "\n".join(s["text"] for b in pdf_letters.blocks(page, letters) for ln in b["lines"] for s in ln["spans"])


def test_each_glyph_is_settled_by_the_words_it_completes():
    page = Page(line("cl1diri 2i spa3iu pentru persoane"), line("l13imea u2ii trebuie s1 fie de"), line("situa3ie 2i condi3ii"))
    letters = pdf_letters.learn([page])
    assert letters == {("Times", 1): "ă", ("Times", 2): "ș", ("Times", 3): "ț"}
    assert text_of(page, letters) == "clădiri și spațiu pentru persoane\nlățimea ușii trebuie să fie de\nsituație și condiții"
    assert pdf_letters.has_unknown([page]) and not pdf_letters.has_unknown([Page(line("nimic de reparat"))])


def test_a_capital_is_told_from_a_small_letter():
    page = Page(line("SPA4IUL URBAN 5I CL6DIRI"), line("spa3iu 2i cl1diri, u2a 2i situa3ie"), line("5coli 2i cl1diri pentru persoane"))
    letters = pdf_letters.learn([page])
    assert letters[("Times", 4)] == "Ț" and letters[("Times", 6)] == "Ă" and letters[("Times", 5)] == "Ș"
    assert text_of(page, letters).splitlines()[0] == "SPAȚIUL URBAN ȘI CLĂDIRI"


def test_the_same_glyph_number_in_another_font_is_another_letter():
    pages = [Page(line("cl1diri 2i u2i"), font="Times"), Page(line("cl2diri 1i u1i s2 fie"), font="Arial")]
    letters = pdf_letters.learn(pages)
    assert letters[("Times", 1)] == "ă" and letters[("Arial", 1)] == "ș" and letters[("Arial", 2)] == "ă"


def test_a_mark_that_is_no_letter_is_dropped_and_a_doubtful_glyph_is_left_out():
    page = Page(line("9 cl1diri 2i u2i"), line("9"))
    letters = pdf_letters.learn([page])
    assert ("Times", 9) not in letters
    assert text_of(page, letters) == " clădiri și uși\n"
    # words that pull a glyph two ways settle nothing
    torn = pdf_letters.learn([Page(line("cl7diri u7i spa7iu cl7dire u7a"))])
    assert ("Times", 7) not in torn
    assert pdf_letters.blocks(Page(line("fara semne")), {}) == Page(line("fara semne")).get_text("dict")["blocks"]


def test_words_of_your_own_help_settle_a_glyph():
    page = Page(line("fotoliu rulant cu ro3i mari"))
    assert pdf_letters.learn([page]) == {}
    assert pdf_letters.learn([page], extra=["Roți de fotoliu rulant"]) == {("Times", 3): "ț"}


def test_only_the_words_of_a_figure_are_kept():
    figure = "\n".join([
        "| AES | 3 “| |",
        "Fig. V.7. — Conformarea rampelor de scari",
        "| ae |) = let) || 58",
        "mână curentă pe ambele părți",
        "90 -1.00",
        "suprafață de avertizare tactilo-vizuală",
        "Ik ° hel PR EET uz Als |",
    ])
    assert pdf_letters.figure_words(figure).splitlines() == [
        "Fig. V.7. — Conformarea rampelor de scari",
        "mână curentă pe ambele părți",
        "suprafață de avertizare tactilo-vizuală",
    ]
    assert pdf_letters.figure_words("") == "" and pdf_letters.figure_words("| | |\n= 5 /") == ""
