from app.grounding.docx_text import document_segments, table_blocks, table_lines


def test_a_table_stays_under_its_caption():
    items = [
        ("p", "Art. 3.1.5.6. Numărul normat este precizat în Tabelul 51."),
        ("p", "Tabelul 51: Număr normat de utilizatori pe unitatea de trecere (Uf)"),
        ("p", ""),
        ("t", [["Nr. crt.", "Destinaţia", "Uf"], ["1.", "Pentru învăţământ", "70"], ["2.", "Pentru locuit", "80"]]),
        ("p", "Notă Tabelul 51: clădirile înalte au prevederi proprii."),
    ]
    segments = document_segments(items)
    assert segments[1] == (
        "Tabelul 51: Număr normat de utilizatori pe unitatea de trecere (Uf)\n"
        "Nr. crt. | Destinaţia | Uf\n1. | Pentru învăţământ | 70\n2. | Pentru locuit | 80"
    )
    assert "\n\n" not in segments[1]  # one paragraph for the chunker
    assert len(segments) == 3 and segments[2].startswith("Notă Tabelul 51")


def test_contents_lines_are_left_out_and_a_lone_caption_is_kept():
    items = [
        ("p", "Tabelul 51: Număr normat de utilizatori\t205"),
        ("p", "Tabelul 52: Clase de performanţă\t207"),
        ("p", "Tabelul 7: O figură fără tabel"),
        ("p", "Text obişnuit."),
        ("t", [["a", "b"], ["1", "2"]]),
    ]
    assert document_segments(items) == ["Tabelul 7: O figură fără tabel", "Text obişnuit.", "a | b\n1 | 2"]


def test_a_long_table_is_cut_between_rows_with_caption_and_header_repeated():
    rows = [["Destinaţie", "Uf"]] + [[f"Rândul {i} " + "x" * 80, str(i)] for i in range(30)]
    blocks = table_blocks("Tabelul 9: Exemplu", rows, max_chars=600)
    assert len(blocks) > 3
    assert blocks[0].startswith("Tabelul 9: Exemplu\nDestinaţie | Uf\n")
    assert all(b.startswith("Tabelul 9: Exemplu (continued)\nDestinaţie | Uf\n") for b in blocks[1:])
    assert all(len(b) <= 600 for b in blocks)
    body = [line for b in blocks for line in b.split("\n")[2:]]
    assert body == [f"Rândul {i} " + "x" * 80 + f" | {i}" for i in range(30)]


def test_merged_cells_and_stray_whitespace():
    assert table_lines([["Titlu", "Titlu", "Titlu"], ["a\n\n b", "", "c"], ["", ""]]) == ["Titlu", "a b | c"]
    assert table_blocks(None, [["only", "header"]]) == ["only | header"]
    assert table_blocks("Tabelul 1: gol", []) == ["Tabelul 1: gol"]
