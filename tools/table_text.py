"""Mengenali baris matriks dan tabel berpemisah | di naskah, supaya Word dan PDF mencetaknya sebagai tabel."""
import re
from typing import List, Optional, Union


def _row_cells(line: str) -> Optional[List[str]]:
    text = line.strip()
    framed = re.fullmatch(r"\|(.+)\|", text)
    cells = [c.strip() for c in re.split(r"\s\|\s", framed.group(1) if framed else text)]
    # Baris matriks seperti '| 2 0 -1 |' dipisah spasi
    if framed and len(cells) == 1 and "|" not in cells[0]:
        cells = cells[0].split()
    # Rumus seperti P(A | B), |x|, dan '| 1 2 | × | 3 |' bukan baris tabel
    if len(cells) < 2 or any("|" in c or c in ("×", "=", "+", "-") or c.endswith("=") or c.count("(") != c.count(")") for c in cells):
        return None
    return cells


def split_tables(text: str) -> List[Union[str, List[List[str]]]]:
    """Memecah teks jadi potongan teks biasa dan tabel. Tabel butuh minimal dua baris berurutan dengan jumlah kolom sama."""
    blocks: List[Union[str, List[List[str]]]] = []
    plain: List[str] = []
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        rows = []
        end = i
        while end < len(lines):
            # Baris pemisah gaya markdown tidak ikut dicetak
            if rows and re.fullmatch(r"[\s|:-]*-{3}[\s|:-]*", lines[end]):
                end += 1
                continue
            cells = _row_cells(lines[end])
            if not cells or (rows and len(cells) != len(rows[0])):
                break
            rows.append(cells)
            end += 1
        if len(rows) < 2:
            plain.append(lines[i])
            i += 1
            continue
        if any(p.strip() for p in plain):
            blocks.append("\n".join(plain).strip("\n"))
        plain = []
        blocks.append(rows)
        i = end
    if any(p.strip() for p in plain):
        blocks.append("\n".join(plain).strip("\n"))
    return blocks
