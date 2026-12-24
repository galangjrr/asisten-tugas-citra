import asyncio

import pytest
from fastapi.testclient import TestClient

import api.routes as routes
import tools.gemini_client as gc
from api.main import app
from tools.errors import AiFailure, SECRET, claude_reason, gemini_reason, reason_text

client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


class ApiFail(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


@pytest.mark.parametrize("error, reason", [
    (ValueError("GEMINI_API_KEY belum disetel di berkas .env"), "no_key"),
    (ApiFail(400, "INVALID_ARGUMENT API key not valid. API_KEY_INVALID"), "bad_key"),
    (ApiFail(400, "FAILED_PRECONDITION User location is not supported"), "region"),
    (ApiFail(429, "RESOURCE_EXHAUSTED GenerateRequestsPerDayPerProjectPerModel"), "quota"),
    (ApiFail(429, "RESOURCE_EXHAUSTED Please retry in 38.2s"), "limit"),
    (OSError("[Errno 11001] getaddrinfo failed"), "offline"),
    (asyncio.TimeoutError(), "timeout"),
    (ApiFail(503, "UNAVAILABLE high demand"), "busy"),
    (RuntimeError("Gemini dua kali mengirim naskah dengan format rusak."), "broken"),
    (RuntimeError("entah apa"), "other"),
])
def test_gemini_failures_name_their_cause(error, reason):
    assert gemini_reason(error) == reason
    assert "{" not in reason_text(reason)


@pytest.mark.parametrize("text, reason", [
    ("Please run /login", "login"), ("You've hit your limit, resets 3pm", "limit"), ("API Error 529 overloaded", "busy"), ("aneh", "other"),
])
def test_claude_failures_name_their_cause(text, reason):
    assert claude_reason(RuntimeError(text)) == reason


def fake_models(monkeypatch, error):
    calls = []

    class Models:
        async def generate_content(self, model, contents, config=None):
            calls.append(model)
            raise error

    async def active(category):
        return ["a", "b", "c"]

    monkeypatch.setattr(gc, "get_gemini_client", lambda: type("C", (), {"aio": type("A", (), {"models": Models()})()})())
    monkeypatch.setattr(gc, "get_active_models", active)
    for name, value in {"TRANSIENT_RETRY_DELAY": 0, "_dead_models": set(), "_cooldown_until": {}, "_busy_until": 0.0, "_account_problem": None}.items():
        monkeypatch.setattr(gc, name, value)
    return calls


@pytest.mark.anyio
async def test_bad_key_stops_at_once_and_shows_in_status(monkeypatch):
    calls = fake_models(monkeypatch, ApiFail(400, "API_KEY_INVALID"))
    with pytest.raises(AiFailure) as err:
        await gc.generate_with_fallback("fast", "halo")
    assert err.value.reason == "bad_key" and calls == ["a"]
    assert (await gc.get_ai_status())["state"] == "bad_key"


@pytest.mark.anyio
async def test_offline_is_retried_once(monkeypatch):
    calls = fake_models(monkeypatch, OSError("getaddrinfo failed"))
    with pytest.raises(AiFailure) as err:
        await gc.generate_with_fallback("fast", "halo")
    assert err.value.reason == "offline" and calls == ["a", "a"]


@pytest.mark.anyio
async def test_all_models_cooling_down_is_reported_as_limit(monkeypatch):
    fake_models(monkeypatch, ApiFail(429, "RESOURCE_EXHAUSTED Please retry in 38s"))
    for _ in range(2):
        with pytest.raises(AiFailure) as err:
            await gc.generate_with_fallback("fast", "halo")
        assert err.value.reason == "limit"


def test_unreadable_image_blames_service_when_ai_is_down(monkeypatch):
    import base64
    fake_models(monkeypatch, OSError("getaddrinfo failed"))
    res = client.post("/api/extract-screenshot", json={"image_data": base64.b64encode(b"x" * 200).decode()})
    assert res.status_code == 503 and "internet" in res.json()["detail"]


def test_question_read_without_ai_carries_notice(monkeypatch):
    fake_models(monkeypatch, ApiFail(429, "RESOURCE_EXHAUSTED PerDay"))
    res = client.post("/api/upload-question-file", files={"file": ("soal.txt", b"1. Jelaskan inflasi.\n2. Jelaskan deflasi.")})
    assert res.json()["success"] is True and "Kuota harian" in res.json()["notice"]


def test_broken_file_and_field_errors_are_readable():
    res = client.post("/api/upload-question-file", files={"file": ("soal.pdf", b"%PDF-1.4 rusak sekali")})
    assert res.status_code == 400 and "kata sandi" in res.json()["detail"]
    res = client.post("/api/generate", json={"topic": "x", "target_words": 9000})
    assert res.json()["detail"] == "Soal terlalu pendek, minimal 3 huruf. Jumlah kata maksimal 5000."


def test_journal_outage_is_not_reported_as_no_results(monkeypatch):
    import httpx

    class Down:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): raise httpx.ConnectError("getaddrinfo failed")
        async def __aexit__(self, *args): return False

    monkeypatch.setattr(httpx, "AsyncClient", Down)
    res = client.post("/api/search", json={"query": "inflasi"})
    assert res.status_code == 502 and "OpenAlex" in res.json()["detail"]


def test_unexpected_crash_returns_readable_message(monkeypatch):
    def boom(*args):
        raise KeyError("aneh")
    monkeypatch.setattr(routes, "list_saved_tasks", boom)
    res = client.get("/api/tasks")
    assert res.status_code == 500 and "galat.log" in res.json()["detail"]


def test_failed_save_and_export_become_warnings(monkeypatch):
    task = dict(title="T", sections=[dict(heading="", content="isi")], references=[], language="id", identity_lines=[], course_name="", student_name="", student_id="")
    monkeypatch.setitem(routes.TASKS_DB, "gagal1", task)

    def locked(**kwargs):
        raise PermissionError("terkunci")
    monkeypatch.setattr(routes, "create_assignment_docx", locked)
    monkeypatch.setattr(routes, "save_task_to_disk", lambda *a: "")
    res = client.put("/api/tasks/gagal1", json={"title": "Baru", "sections": [{"heading": "", "content": "isi baru"}]})
    assert res.status_code == 200 and len(res.json()["warnings"]) == 2
    assert client.get("/api/download/pdf/gagal1").status_code == 500


def test_log_hides_keys():
    assert "AIza" not in SECRET.sub("<kunci>", "url?key=AIzaSyABCDEFGHIJKLMNOP gagal")
