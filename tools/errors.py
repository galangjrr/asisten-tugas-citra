"""Menerjemahkan kegagalan jadi penyebab dan langkah yang bisa dilakukan pengguna, serta mencatat rinciannya ke berkas log."""
import asyncio
import logging
import os
import re
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler
from typing import Any, Dict, List, Optional, Tuple

from tools import paths

LOG_FILE = os.path.join(paths.STORAGE_DIR, "log", "galat.log")
_logger = logging.getLogger("atc.galat")
_logger.propagate = False

GEMINI_REASONS = {
    "no_key": "Kunci Gemini belum diisi. Isi GEMINI_API_KEY di {env}, lalu buka ulang aplikasi.",
    "bad_key": "Kunci Gemini ditolak Google, bisa karena salah, kedaluwarsa, atau dicabut. Buat kunci baru di Google AI Studio, ganti isinya di {env}, lalu buka ulang aplikasi.",
    "offline": "Gemini tidak bisa dihubungi karena laptop tidak tersambung ke internet. Cek Wi-Fi atau kuota data, lalu coba lagi.",
    "quota": "Kuota harian Gemini sudah habis. Kuota terisi lagi sekitar pukul 14.00 sampai 15.00 WIB.",
    "limit": "Terlalu banyak permintaan berdekatan, jadi kuota per menit Gemini habis. Tunggu hitungan jeda di kanan atas selesai, lalu coba lagi.",
    "region": "Google menolak permintaan dari lokasi internet ini. Kalau VPN sedang aktif, matikan dulu lalu coba lagi.",
    "timeout": "Gemini terlalu lama menjawab, jadi dihentikan. Coba lagi. Kalau berulang, kerjakan soalnya beberapa nomor dulu.",
    "busy": "Server Gemini sedang penuh. Ini dari sisi Google, tunggu sekitar satu menit lalu coba lagi.",
    "broken": "Gemini sudah menjawab, tapi hasilnya rusak dan tidak bisa dibaca. Coba lagi, biasanya percobaan berikutnya berhasil.",
    "empty": "Gemini tidak memberi jawaban. Isi soal mungkin kena penyaring konten Google. Coba lagi, atau ubah kalimat soalnya.",
    "unavailable": "Tidak ada model Gemini yang bisa dipakai akun ini. Cek kuota dan kunci di Google AI Studio.",
    "other": "Gemini gagal menjawab karena sebab yang belum dikenali, bisa kuota atau gangguan server. Coba lagi. Rincian dicatat di {log}.",
}
CLAUDE_REASONS = {
    "login": "Claude Code di laptop ini belum login atau sesinya habis. Login dulu lewat Claude Code, atau ganti mesin tulis ke Gemini di kanan atas.",
    "limit": "Jatah langganan Claude sudah habis. Lihat waktu reset di menu Jatah, atau ganti mesin tulis ke Gemini di kanan atas.",
    "missing": "Claude Code tidak ditemukan di laptop ini. Pasang dulu, atau ganti mesin tulis ke Gemini di kanan atas.",
    "offline": "Claude tidak bisa dihubungi karena laptop tidak tersambung ke internet. Cek Wi-Fi atau kuota data, lalu coba lagi.",
    "timeout": "Claude terlalu lama menulis, jadi dihentikan. Coba lagi, turunkan effort, atau ganti mesin tulis ke Gemini di kanan atas.",
    "busy": "Server Claude sedang penuh. Tunggu sebentar lalu coba lagi, atau ganti mesin tulis ke Gemini di kanan atas.",
    "broken": "Claude sudah menjawab, tapi hasilnya rusak dan tidak bisa dibaca. Coba lagi.",
    "other": "Claude gagal menulis karena sebab yang belum dikenali. Coba lagi, atau ganti mesin tulis ke Gemini di kanan atas. Rincian dicatat di {log}.",
}
JOURNAL_DOWN = "OpenAlex dan Crossref tidak bisa dihubungi, jadi pencarian belum jalan. Cek internet lalu coba lagi. Ini bukan berarti jurnalnya tidak ada."
NOT_SAVED = "Naskah belum tersimpan di laptop, jadi hilang kalau aplikasi ditutup. Unduh atau salin sekarang, lalu cek sisa ruang disk."
NO_EXPORT = "Berkas Word dan PDF belum bisa dibuat. Isi naskah tetap aman, coba unduh lagi nanti atau pakai Salin teks."

OFFLINE = re.compile(r"getaddrinfo|ConnectError|Cannot connect to host|ClientConnector|Name or service not known|ENOTFOUND|network is unreachable|WinError 10051|WinError 11001", re.I)
SECRET = re.compile(r"AIza[\w-]{10,}|sk-[\w-]{10,}|(?<=key=)[\w-]{10,}")

# Kegagalan layanan luar selama satu permintaan. Fungsi pembaca berkas sengaja mengembalikan teks kosong saat gagal,
# jadi catatan ini yang membedakan "berkasnya tidak terbaca" dari "layanannya sedang mati".
_failures: ContextVar[Optional[List[Tuple[str, str]]]] = ContextVar("service_failures", default=None)


class AiFailure(RuntimeError):
    """Semua percobaan ke Gemini gagal. reason adalah kunci di GEMINI_REASONS."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def log_error(context: str, error: BaseException) -> None:
    """Mencatat rincian galat ke berkas. Versi terpasang tidak punya console, jadi print saja tidak pernah terlihat."""
    try:
        if not _logger.handlers:
            os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
            handler = RotatingFileHandler(LOG_FILE, maxBytes=500_000, backupCount=1, encoding="utf-8", delay=True)
            handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
            _logger.addHandler(handler)
        trace = "".join(logging.Formatter().formatException((type(error), error, error.__traceback__)))
        _logger.error(SECRET.sub("<kunci>", f"{context}\n{trace}"))
    except OSError:
        pass
    print(SECRET.sub("<kunci>", f"Galat {context}: {str(error)[:200]}"))


def watch_failures() -> List[Tuple[str, str]]:
    """Mulai mengumpulkan kegagalan layanan luar untuk permintaan ini."""
    collected: List[Tuple[str, str]] = []
    _failures.set(collected)
    return collected


def note_failure(service: str, reason: str) -> None:
    collected = _failures.get()
    if collected is not None:
        collected.append((service, reason))


def gemini_reason(error: Optional[BaseException]) -> str:
    if error is None:
        return "other"
    if isinstance(error, AiFailure):
        return error.reason
    code, text = getattr(error, "code", None), f"{type(error).__name__} {error}"
    if "GEMINI_API_KEY belum disetel" in text:
        return "no_key"
    if "location is not supported" in text:
        return "region"
    if code in (401, 403) or re.search(r"API_KEY_INVALID|API key (?:not valid|expired)|PERMISSION_DENIED|UNAUTHENTICATED", text):
        return "bad_key"
    if code == 429 or "RESOURCE_EXHAUSTED" in text:
        return "quota" if "PerDay" in text else "limit"
    if OFFLINE.search(text):
        return "offline"
    if isinstance(error, (asyncio.TimeoutError, TimeoutError)) or "Timeout" in text:
        return "timeout"
    if code in (500, 502, 503, 504) or "UNAVAILABLE" in text:
        return "busy"
    if "format rusak" in text or "bagian yang bisa dipakai" in text:
        return "broken"
    if "respons kosong" in text:
        return "empty"
    return "other"


def claude_reason(error: BaseException) -> str:
    text = f"{type(error).__name__} {error}"
    if "CLINotFound" in text:
        return "missing"
    if re.search(r"log ?in|OAuth|authenticat|\b401\b", text, re.I):
        return "login"
    if re.search(r"limit|\b429\b", text, re.I):
        return "limit"
    if OFFLINE.search(text):
        return "offline"
    if isinstance(error, (asyncio.TimeoutError, TimeoutError)):
        return "timeout"
    if re.search(r"overloaded|\b5(?:00|03|29)\b", text, re.I):
        return "busy"
    if "format rusak" in text or "bagian yang bisa dipakai" in text:
        return "broken"
    return "other"


def reason_text(reason: str, engine: str = "gemini") -> str:
    table = CLAUDE_REASONS if engine == "claude" else GEMINI_REASONS
    return table.get(reason, table["other"]).format(env=os.path.abspath(".env"), log=LOG_FILE)


def explain(error: BaseException, engine: str = "gemini") -> str:
    # Gemini yang gagal tetap disebut Gemini walau mesin tulisnya Claude
    if engine == "claude" and not isinstance(error, AiFailure):
        return reason_text(claude_reason(error), "claude")
    return reason_text(gemini_reason(error))


FIELD_LABELS = {
    "topic": "Soal", "text": "Teks", "query": "Kata kunci", "title": "Judul", "content_text": "Isi bahan", "content": "Isi bagian",
    "heading": "Judul bagian", "student_name": "Nama", "student_id": "NIM", "course_name": "Mata kuliah", "target_words": "Jumlah kata",
    "word_limit": "Batas kata", "word_min": "Batas minimal kata", "item_word_limits": "Batas kata per soal", "question_count": "Jumlah soal",
    "instruction": "Arahan revisi", "year": "Tahun terbit", "author": "Penulis", "guidelines": "Catatan dosen", "custom_instructions": "Catatan dosen",
}
FIELD_PROBLEMS = {
    "missing": "belum diisi", "string_too_short": "terlalu pendek, minimal {min_length} huruf", "string_too_long": "terlalu panjang, maksimal {max_length} huruf",
    "greater_than_equal": "minimal {ge}", "less_than_equal": "maksimal {le}", "too_long": "terlalu banyak, maksimal {max_length}",
}


def explain_validation(errors: List[Dict[str, Any]]) -> str:
    """Menyebut isian mana yang salah dan batasnya, bukan sekadar 'data tidak valid'."""
    lines = []
    for err in errors:
        name = next((str(p) for p in reversed(err.get("loc") or ()) if str(p) in FIELD_LABELS), None)
        label = FIELD_LABELS.get(name) or f"Isian {(err.get('loc') or ['data'])[-1]}"
        line = f"{label} {FIELD_PROBLEMS.get(err.get('type'), 'belum sesuai').format_map({'min_length': '', 'max_length': '', 'ge': '', 'le': '', **(err.get('ctx') or {})})}."
        if line not in lines:
            lines.append(line)
    return " ".join(lines[:3]) or "Ada isian yang belum sesuai."
