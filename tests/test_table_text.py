import pypdfium2 as pdfium
from docx import Document

from exporters.docx_builder import create_assignment_docx
from exporters.pdf_builder import create_assignment_pdf
from tools.table_text import split_tables

CONTENT = "Nilai eigen λ₁ = 6, λ₂ = 1, K⁻¹, A⁵, x ∈ R, a < b\nMatriks A:\n5 | 4\n1 | 2\nJadi A⁵ = P D⁵ P⁻¹"


def test_matrices_are_split_from_text():
    assert split_tables(CONTENT)[1] == [["5", "4"], ["1", "2"]]
    assert split_tables("| 2 0 0 |\n| 0 2 -1 |") == [[["2", "0", "0"], ["0", "2", "-1"]]]
    assert split_tables("| a | b |\n|---|---|\n| 1 | 2 |") == [[["a", "b"], ["1", "2"]]]


def test_formulas_with_bars_stay_text():
    for text in ("P(A | B) = 1\nP(B | A) = 2", "|x| + |y|\n|a| + |b|", "| 3 3 | × | 3 | = | 9 |\n| 2 5 | | 0 | | 6 |", "satu | baris", "B1 = [1 | 0 | 5] = [1 | 0 | 2]\nB2 = [0 | 1 | 7] = [0 | 1 | 3]",
                 "| 0 2 0 |   | 1 0 0 |   | 2 0 0 |\n| 0 0 1 |   | 0 0 1 |   | 0 0 1 |", "K, baris 1 = 3 | 3\nK, baris 2 = 2 | 5"):
        assert split_tables(text) == [text]


def test_exports_print_symbols_and_tables():
    args = ("Uji", [{"heading": "1. λ₁ & A⁵", "content": CONTENT}], [])
    pdf = pdfium.PdfDocument(create_assignment_pdf(*args, output_filename="uji_simbol.pdf"))
    text = pdf[0].get_textpage().get_text_range()
    assert "■" not in text and all(s in text for s in ("λ₁", "K⁻¹", "A⁵", "∈", "a < b"))
    assert " | " not in text
    table = Document(create_assignment_docx(*args, output_filename="uji_simbol.docx")).tables[0]
    assert [[c.text for c in r.cells] for r in table.rows] == [["5", "4"], ["1", "2"]]


def test_caption_and_matrix_stay_on_one_page():
    for lines in range(20, 34):
        content = "\n".join(["baris"] * lines) + "\nMatriks P:\n71 | 72\n81 | 82\n91 | 92"
        pdf = pdfium.PdfDocument(create_assignment_pdf("Uji", [{"heading": "", "content": content}], [], output_filename="uji_halaman.pdf"))
        pages = [p.get_textpage().get_text_range() for p in pdf]
        assert any("Matriks P:" in p and "71" in p and "92" in p for p in pages), lines
