import os

import pytest
from fastapi.testclient import TestClient

from api import routes
from api.main import app
from tools import task_store
from tools.reading_doc_reader import MAX_READING_DOC_BYTES

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(task_store, "TASKS_DIR", str(tmp_path))
    monkeypatch.setattr(routes, "TASKS_DB", {})
    monkeypatch.setattr(routes, "CACHED_PAPERS", {})

    async def fake_generator(**kwargs):
        return {"title": "Naskah Uji", "language": "id", "sections": [{"heading": "1", "content": "Isi jawaban uji."}]}

    async def no_pdf(urls, paper_id):
        return None

    monkeypatch.setattr(routes, "generate_academic_draft", fake_generator)
    monkeypatch.setattr(routes, "download_paper_pdf", no_pdf)


def paper(pid, abstract):
    return {"id": pid, "title": f"Jurnal {pid}", "authors": ["Budi Santoso"], "year": 2022, "venue": "Jurnal", "abstract": abstract, "all_pdf_urls": []}


def generate(ids):
    return client.post("/api/generate", json={"topic": "Jelaskan rantai pasok.", "paper_ids": ids, "format_type": "esai", "course_name": "Operasi"})


def test_unreadable_source_is_reported_and_never_cited():
    routes.CACHED_PAPERS.update(a=paper("a", "Abstrak asli dari penerbit."), b=paper("b", ""))
    data = generate(["a", "b"]).json()
    assert [r["id"] for r in data["references"]] == ["a"]
    assert data["skipped_sources"] == ["Jurnal b"]
    assert generate(["b"]).status_code == 422


def test_missing_source_stops_generation():
    routes.CACHED_PAPERS["a"] = paper("a", "Abstrak asli dari penerbit.")
    res = generate(["a", "hilang"])
    assert res.status_code == 409 and "1 rujukan" in res.json()["detail"]


def test_history_reopens_task_after_restart():
    routes.CACHED_PAPERS["a"] = paper("a", "Abstrak asli dari penerbit.")
    task_id = generate(["a"]).json()["task_id"]
    with open(os.path.join(task_store.TASKS_DIR, "rusak.json"), "w") as f:
        f.write("{")
    # Aplikasi dibuka ulang: memori kosong
    routes.TASKS_DB.clear()
    routes.CACHED_PAPERS.clear()

    tasks = client.get("/api/tasks").json()["tasks"]
    assert [(t["task_id"], t["word_count"], t["course_name"]) for t in tasks] == [(task_id, 3, "Operasi")]
    data = client.get(f"/api/tasks/{task_id}").json()
    assert data["topic"] == "Jelaskan rantai pasok." and data["format_type"] == "esai"
    assert data["evidence"][0]["title"] == "Jurnal a"
    # Rujukan terdaftar lagi, jadi tulis ulang seluruh naskah jalan
    assert generate(["a"]).status_code == 200
    assert client.get("/api/tasks/tidakada").status_code == 404


def test_history_opens_old_task_without_new_fields_or_fake_abstract():
    ref = paper("lama", "Naskah terverifikasi dari publikasi Jurnal.")
    task_store.save_task_to_disk("lama1", {
        "title": "Lama", "sections": [{"heading": "", "content": "Isi."}], "references": [ref], "language": "id",
        "identity_lines": [], "course_name": "", "student_name": "", "student_id": "",
    })
    assert client.get("/api/tasks/lama1").status_code == 200
    assert generate(["lama"]).status_code == 422


def test_history_order_and_limit():
    for i in range(3):
        path = task_store.save_task_to_disk(f"t{i}", {"title": str(i), "sections": [{"content": "x"}]})
        os.utime(path, (1000 + i, 1000 + i))
    assert [t["task_id"] for t in task_store.list_saved_tasks(limit=2)] == ["t2", "t1"]


def test_foreign_origin_is_rejected():
    assert client.get("/api/tasks", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/tasks", headers={"Origin": "null"}).status_code == 403
    res = client.get("/api/tasks", headers={"Origin": "http://testserver"})
    assert res.status_code == 200 and "access-control-allow-origin" not in res.headers


def test_question_upload_size_limit():
    files = {"file": ("soal.txt", b"a" * (MAX_READING_DOC_BYTES + 1), "text/plain")}
    assert client.post("/api/upload-question-file", files=files).status_code == 413


def test_delete_task_removes_file_and_memory():
    routes.CACHED_PAPERS["a"] = paper("a", "Abstrak asli dari penerbit.")
    keep, gone = (generate(["a"]).json()["task_id"] for _ in range(2))
    assert client.delete(f"/api/tasks/{gone}").status_code == 204
    assert client.get(f"/api/tasks/{gone}").status_code == 404
    assert client.delete(f"/api/tasks/{gone}").status_code == 404
    assert client.delete(f"/api/tasks/{keep}", headers={"Origin": "https://evil.example"}).status_code == 403
    assert [t["task_id"] for t in client.get("/api/tasks").json()["tasks"]] == [keep]


def test_old_export_files_are_rebuilt_after_restart():
    routes.CACHED_PAPERS["a"] = paper("a", "Abstrak asli dari penerbit.")
    task_id = generate(["a"]).json()["task_id"]
    path = routes.TASKS_DB[task_id]["pdf_path"]
    with open(path, "wb") as f:
        f.write(b"berkas versi lama")
    routes.TASKS_DB.clear()
    assert client.get(f"/api/download/pdf/{task_id}").content.startswith(b"%PDF")
