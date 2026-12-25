"""Regulation text is cut into excerpts no longer than the size asked for."""
import pytest

chunking = pytest.importorskip("app.services.chunking")


def test_text_without_blank_lines_is_still_cut_to_size():
    strategy = chunking.ChunkingStrategy.code_standards()
    contents = "\n".join(f"V.{n}. Titlul sectiunii numarul {n} ................ {n}" for n in range(400))   # one "paragraph"
    sentence = "O propozitie lunga despre latimea libera a usii. " * 80                                     # one line
    text = "Art. 1 Un articol scurt.\n\n" + contents + "\n\n" + sentence + "\n\nArt. 2 Alt articol scurt, la sfarsit."
    chunks = strategy.chunk_text(text)
    assert len(chunks) > 10 and max(len(c.text) for c in chunks) <= strategy.chunk_size + strategy.chunk_overlap
    whole = " ".join(c.text for c in chunks)
    assert "V.0. Titlul" in whole and "V.399. Titlul" in whole and "Art. 2 Alt articol" in whole
    assert all("V." not in c.text or "\n" in c.text for c in chunks)                # lines are kept whole


def test_ordinary_paragraphs_are_left_as_they_were():
    strategy = chunking.ChunkingStrategy.code_standards()
    text = "\n\n".join(f"({n}) Un alineat obisnuit, de lungime potrivita, care ramane intreg. " * 3 for n in range(30))
    for chunk in strategy.chunk_text(text):
        assert chunk.text.startswith("(") or chunk.text[0].isupper()
        assert chunk.text.rstrip().endswith("intreg.")
