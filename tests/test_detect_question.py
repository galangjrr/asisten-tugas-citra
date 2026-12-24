import pytest
from fastapi.testclient import TestClient

from api.main import app
from tools.question_reader import suggest_setup

client = TestClient(app, base_url="http://127.0.0.1")


def detect(text: str, guidelines: str = "") -> dict:
    res = client.post("/api/detect-question", json={"text": text, "guidelines": guidelines})
    assert res.status_code == 200, res.text
    return res.json()


@pytest.mark.parametrize("text, mode, tone", [
    ("1. Hitunglah determinan matriks A = [2 1; 3 4].\n2. Tentukan invers matriks A.", "forum", "akademis formal"),
    ("Translate the following sentences into Indonesian: The cat sleeps.", "forum", "akademis formal"),
    ("Jelaskan perilaku konsumen. Gunakan minimal 3 artikel jurnal sebagai rujukan.", "jurnal", None),
    ("Jelaskan konsep manajemen berdasarkan Modul 3 KB 1.", "bahan", None),
    ("Jelaskan konsep inflasi dan sertakan referensi.", "rujukan", None),
    ("Analisis tokoh utama cerpen Robohnya Surau Kami.", "bahan", None),
    ("Bagaimana pendapat Anda tentang kerja jarak jauh?", None, "opini reflektif"),
    ("Bandingkan teori motivasi Maslow dan Herzberg.", None, "analisis kritis"),
    ("Tulislah sebuah surat untuk sahabatmu tentang kota ini.", None, "surat personal"),
    ("Ceritakan pengalaman pribadi saat memimpin tim.", None, "eksploratif"),
    # Istilah yang mirip tapi artinya lain
    ("Buatlah jurnal umum dari transaksi berikut.", None, None),
    ("Jelaskan peran surat kabar pada masa kolonial.", None, None),
    ("Jelaskan fungsi algoritma dan kompleksitas dalam organisasi.", None, None),
])
def test_suggestion_follows_question(text, mode, tone):
    suggestion = detect(text)["suggestion"]
    assert (suggestion["mode"], suggestion["tone"]) == (mode, tone)


def test_calculation_question_is_counted_and_labelled():
    data = detect("1. Hitunglah 3 + 4 pada matriks.\n2. Hitunglah determinan matriks B.")
    assert data["answer_spec"]["question_count"] == 2
    assert data["suggestion"]["kind"] == "soal hitungan"


def test_lecturer_note_can_ask_for_journals():
    assert detect("Jelaskan perilaku konsumen.", "Wajib memakai jurnal ilmiah.")["suggestion"]["mode"] == "jurnal"


def test_explicit_citation_request_beats_calculation_default():
    spec = {"answer_type": "jawaban_bernomor", "is_mathematical": True, "needs_citations": True}
    assert suggest_setup("Hitunglah invers matriks menurut modul 2.", "", spec)["mode"] == "bahan"


@pytest.mark.parametrize("limit", ["maksimal 20 kata", "maksimal 20000 kata", "maksimal 5 kata per soal", "minimal 10 kata"])
def test_extreme_word_limits_do_not_break_detection(limit):
    detect(f"1. Jelaskan inflasi.\n2. Jelaskan deflasi. Jawaban {limit}.")
