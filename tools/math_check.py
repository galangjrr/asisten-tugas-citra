"""Menghitung ulang baris hitungan di naskah, karena model kadang salah menjumlah lalu salahnya terbawa ke jawaban akhir."""
import re
from typing import List, Optional

SUPERSCRIPT_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
OPERATORS = str.maketrans({"×": "*", "·": "*", "÷": "/", "−": "-", "[": "(", "]": ")"})
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _to_float(number: str, decimal: str) -> str:
    thousands = "." if decimal == "," else ","
    # float membuat pangkat raksasa langsung OverflowError, bukan membekukan aplikasi
    return repr(float(number.replace(thousands, "").replace(decimal, ".")))


def _evaluate(expression: str, decimal: str) -> Optional[float]:
    """Nilai ekspresi angka murni. None kalau ada variabel atau tulisan lain."""
    text = expression.replace("Rp", "").translate(OPERATORS)
    text = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+", lambda m: f"**({m.group(0).translate(SUPERSCRIPT_DIGITS)})", text)
    text = re.sub(r"√\s*(\d[\d.,]*|\([^()]*\))", r"((\1)**(1/2))", text)
    text = text.replace("%", "/100")
    text = re.sub(r"(?<=[\d)])\s*(?=\()|(?<=\))\s*(?=\d)", "*", text)
    try:
        text = NUMBER.sub(lambda m: _to_float(m.group(0), decimal), text)
        # Hanya angka, operator, dan kurung yang boleh sampai ke eval
        if len(text) > 2000 or not re.fullmatch(r"[\d.e+\-*/()\s]+", text):
            return None
        value = eval(text, {"__builtins__": {}})
    except Exception:
        return None
    return float(value) if isinstance(value, (int, float)) else None


def _mismatch(left: str, right: str) -> Optional[float]:
    """Hasil yang benar kalau kedua ruas tidak cocok menurut format angka Indonesia maupun Inggris."""
    correct = None
    for decimal in (",", "."):
        a, b = _evaluate(left, decimal), _evaluate(right, decimal)
        if a is None or b is None:
            return None
        exact = "/" not in left + right and not re.search(r"[÷√%,.⁻]", left + right)
        last = NUMBER.findall(right)[-1]
        digits = len(last.rsplit(decimal, 1)[1]) if decimal in last else 0
        # Angka desimal di naskah biasanya sudah dibulatkan, jadi diberi kelonggaran
        tolerance = 1e-9 * max(abs(a), 1) if exact else 0.005 * max(abs(a), abs(b)) + 10.0 ** -digits
        if abs(a - b) <= tolerance:
            return None
        if correct is None:
            correct = a
    return correct


def find_arithmetic_errors(text: str) -> List[str]:
    """Daftar hitungan yang salah, misal '12 + 15 = 26, seharusnya 27'. Baris bervariabel dan modulo dilewati."""
    errors = []
    for line in text.split("\n"):
        if "≡" in line or re.search(r"\bmod\b", line):
            continue
        parts = re.split(r"[=≈]", re.sub(r"^\s*(?:\d+[.)]|[-•])\s+", "", line))
        # Label seperti 'Langkah 1:' bukan bagian hitungan
        parts[0] = parts[0].rsplit(":", 1)[-1]
        for left, right in zip(parts, parts[1:]):
            right = re.sub(r"\s*[.;]?\s*$|\s+\(?[A-Za-z].*$", "", right)
            if not re.search(r"[\d)²³]\s*[+\-−×·÷*/(]", left) or not NUMBER.search(right):
                continue
            correct = _mismatch(left, right)
            if correct is not None:
                errors.append(f"{left.strip()} = {right.strip()}, seharusnya {correct:.6g}")
    return errors
