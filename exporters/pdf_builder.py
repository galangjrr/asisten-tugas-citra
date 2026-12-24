import os
from typing import List, Dict, Any, Optional
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_LEFT
from reportlab.lib.colors import black
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, KeepTogether, Paragraph, Spacer, Table
from xml.sax.saxutils import escape
from tools.citation_formatter import build_academic_reference_data
from tools.table_text import is_step_text, split_tables


from tools.paths import STORAGE_DIR

FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def _load_fonts() -> tuple:
    """Times New Roman dari Windows, karena Times bawaan PDF tidak punya ⁵, λ₁, dan ⁻¹ sehingga tercetak kotak hitam.
    Simbol yang tidak ada di Times, seperti ∈ dan ⊕, diambil dari Cambria Math."""
    try:
        for name, filename in (("ATC", "times.ttf"), ("ATC-Bold", "timesbd.ttf"), ("ATC-Italic", "timesi.ttf")):
            pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, filename)))
        pdfmetrics.registerFont(TTFont("ATC-Math", os.path.join(FONT_DIR, "cambria.ttc"), subfontIndex=1))
        pdfmetrics.registerFontFamily("ATC", normal="ATC", bold="ATC-Bold", italic="ATC-Italic", boldItalic="ATC-Bold")
        return "ATC", "ATC-Bold"
    except Exception as e:
        print(f"Peringatan: font Windows tidak bisa dimuat, PDF memakai Times bawaan: {e}")
        return "Times-Roman", "Times-Bold"


FONT, FONT_BOLD = _load_fonts()


def _markup(text: str) -> str:
    """Teks naskah jadi markup ReportLab yang aman, simbol di luar Times dialihkan ke font matematika."""
    safe = escape(text)
    if FONT == "ATC":
        known = pdfmetrics.getFont(FONT).face.charToGlyph
        safe = "".join(c if ord(c) in known or c == "\n" else f'<font name="ATC-Math">{c}</font>' for c in safe)
    return safe.replace("\n", "<br/>")


def _table(rows: List[List[str]], max_width: float) -> Table:
    style = ParagraphStyle(name="Cell", fontName=FONT, fontSize=11, leading=14, alignment=TA_CENTER)
    widths = [max(pdfmetrics.stringWidth(r[c], FONT, 11) for r in rows) + 20 for c in range(len(rows[0]))]
    scale = min(1, max_width / sum(widths))
    return Table(
        [[Paragraph(_markup(c), style) for c in r] for r in rows], colWidths=[w * scale for w in widths],
        hAlign="LEFT", style=[("GRID", (0, 0), (-1, -1), 0.5, black), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")], spaceBefore=2, spaceAfter=8,
    )


def create_assignment_pdf(
    title: str,
    sections: List[Dict[str, Any]],
    references: List[Dict[str, Any]],
    output_filename: str = "Tugas_Kuliah.pdf",
    language: Optional[str] = None,
    identity_lines: Optional[List[str]] = None
) -> str:
    """Merakit naskah tugas lengkap menjadi berkas PDF format A4 rapi."""
    os.makedirs(STORAGE_DIR, exist_ok=True)
    file_path = os.path.join(STORAGE_DIR, output_filename)

    # Batas tepi kertas A4 standar akademis
    doc = SimpleDocTemplate(
        file_path,
        pagesize=A4,
        leftMargin=4.0 * cm,
        rightMargin=3.0 * cm,
        topMargin=4.0 * cm,
        bottomMargin=3.0 * cm,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        name="AcademicTitle",
        fontName=FONT_BOLD,
        fontSize=14,
        leading=18,
        alignment=TA_CENTER,
        spaceAfter=20,
    )

    heading_style = ParagraphStyle(
        name="AcademicHeading",
        fontName=FONT_BOLD,
        fontSize=12,
        leading=16,
        alignment=TA_LEFT,
        spaceBefore=14,
        spaceAfter=6,
        keepWithNext=True,
    )

    body_style = ParagraphStyle(
        name="AcademicBody",
        fontName=FONT,
        fontSize=12,
        leading=18,
        alignment=TA_JUSTIFY,
        firstLineIndent=20,
        spaceAfter=8,
    )

    lines_style = ParagraphStyle(name="AcademicLines", parent=body_style, alignment=TA_LEFT, firstLineIndent=0)
    # Baris terakhir sebelum tabel, misal 'Matriks P:', selalu sehalaman dengan tabelnya
    caption_style = ParagraphStyle(name="AcademicCaption", parent=lines_style, spaceAfter=4, keepWithNext=True)
    before_caption_style = ParagraphStyle(name="AcademicBeforeCaption", parent=lines_style, spaceAfter=0)

    ref_style = ParagraphStyle(
        name="AcademicRef",
        fontName=FONT,
        fontSize=10,
        leading=14,
        alignment=TA_JUSTIFY,
        leftIndent=20,
        firstLineIndent=-20,
        spaceAfter=6,
    )

    story = []

    # Judul
    story.append(Paragraph(_markup(title.upper()), title_style))
    story.append(Spacer(1, 15))

    # Identitas mahasiswa di bawah judul. Di-escape karena ReportLab membaca teks sebagai markup.
    if identity_lines:
        identity_style = ParagraphStyle(name="Identity", fontName=FONT, fontSize=12, leading=16)
        for line in identity_lines:
            story.append(Paragraph(_markup(line), identity_style))
        story.append(Spacer(1, 15))

    # Bab dan Subbab
    for section in sections:
        heading = section.get("heading", "")
        content = section.get("content", "")

        if heading and heading.strip():
            story.append(Paragraph(_markup(heading), heading_style))

        paragraphs = content.split("\n\n")
        for para in paragraphs:
            # Baris tunggal dipertahankan agar dialog terjemahan tetap satu giliran per baris
            blocks = split_tables(para.strip())
            for i, block in enumerate(blocks):
                if isinstance(block, list):
                    # Matriks tidak dipotong pergantian halaman, tabel yang lebih panjang dari halaman tetap boleh.
                    # KeepTogether di dalam rantai keepWithNext diabaikan ReportLab, jadi hanya dipakai kalau tanpa keterangan.
                    table = _table(block, doc.width)
                    story.append(table if i else KeepTogether(table))
                elif i + 1 < len(blocks):
                    before, _, caption = block.rpartition("\n")
                    if before:
                        story.append(Paragraph(_markup(before), before_caption_style))
                    story.append(Paragraph(_markup(caption), caption_style))
                else:
                    story.append(Paragraph(_markup(block), lines_style if is_step_text(para.strip()) else body_style))

    # Daftar Pustaka / References
    if language:
        is_en_doc = language.lower().startswith("en")
    else:
        sample_text = (title + " " + " ".join(s.get("content", "")[:200] for s in sections[:2])).lower()
        is_en_doc = any(w in sample_text.split() for w in ["the", "and", "is", "of", "to", "in", "that", "this", "urban", "living"])
    ref_title_text = "REFERENCES" if is_en_doc else "DAFTAR PUSTAKA"

    if references:
        story.append(Spacer(1, 10))
        story.append(Paragraph(ref_title_text, heading_style))

    for ref in references:
        ref_data = build_academic_reference_data(ref, is_en=is_en_doc)

        author_esc = _markup(ref_data["authors"])
        year_esc = _markup(ref_data["year"])
        title_esc = _markup(ref_data["title"])
        venue_esc = _markup(ref_data["venue"])
        details_esc = _markup(ref_data["pub_details"])
        doi_esc = _markup(ref_data["doi"])

        venue_html = f" <i>{venue_esc}</i>" if venue_esc else ""
        if venue_esc and details_esc:
            details_html = f", {details_esc}."
        elif venue_esc:
            details_html = "."
        elif details_esc:
            details_html = f" {details_esc}."
        else:
            details_html = ""

        doi_html = f" {doi_esc}" if doi_esc else ""

        author_lead = author_esc.rstrip(".") + "."
        cit = f"{author_lead} ({year_esc}). {title_esc}.{venue_html}{details_html}{doi_html}"
        story.append(Paragraph(cit, ref_style))

    doc.build(story)
    return file_path
