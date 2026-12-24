import asyncio
import sys
from types import SimpleNamespace

import pytest

from fastapi import HTTPException

from api import routes
from api.schemas import WriterChoice
from tools import claude_writer, gemini_client as gc


@pytest.fixture
def writer(monkeypatch):
    calls = []

    async def fake_write(prompt, config):
        calls.append(prompt)
        return SimpleNamespace(text="dari claude")

    monkeypatch.setattr(gc, "write_with_claude", fake_write)
    return calls


def fake_gemini(monkeypatch):
    async def generate_content(**kwargs):
        return SimpleNamespace(text="dari gemini")

    async def models(category):
        return ["gemini-uji"]

    client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    monkeypatch.setenv("GEMINI_API_KEY", "kunci-uji")
    monkeypatch.setattr(gc, "get_gemini_client", lambda: client)
    monkeypatch.setattr(gc, "get_active_models", models)


def run(category, engine="claude"):
    async def request():
        claude_writer.writing_engine.set(engine)
        return (await gc.generate_with_fallback(category, "halo")).text
    return asyncio.run(request())


def test_engine_choice_only_affects_writing(writer, monkeypatch):
    fake_gemini(monkeypatch)
    assert run("generation") == "dari claude"
    assert run("fast") == "dari gemini"
    assert run("generation", "gemini") == "dari gemini"


def test_claude_failure_is_not_silently_replaced(writer, monkeypatch):
    async def broken(prompt, config):
        raise RuntimeError("limit")

    fake_gemini(monkeypatch)
    monkeypatch.setattr(gc, "write_with_claude", broken)
    with pytest.raises(RuntimeError):
        run("generation")


def test_installed_app_uses_claude_only_when_owner_opts_in(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(claude_writer.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setenv("ATC_CLAUDE_CLI", sys.executable)
    assert claude_writer.claude_available()
    monkeypatch.setenv("ATC_CLAUDE_CLI", "C:/tidak/ada/claude.exe")
    assert not claude_writer.claude_available()
    monkeypatch.delenv("ATC_CLAUDE_CLI")
    assert not claude_writer.claude_available()
    with pytest.raises(HTTPException) as err:
        routes.select_engine(WriterChoice(engine="claude"))
    assert err.value.status_code == 400


def test_usage_is_recorded_from_claude_replies(monkeypatch):
    monkeypatch.setattr(claude_writer, "usage", {"input_tokens": 0, "output_tokens": 0, "windows": {}, "checked_at": None})
    claude_writer.record_limits({"unifiedWindows": {"five_hour": {"utilization": 0.45, "resetsAt": 1798095600}, "seven_day": {"utilization": None}}})
    claude_writer.record_tokens({"input_tokens": 2, "cache_creation_input_tokens": 600, "cache_read_input_tokens": None, "output_tokens": 4})
    assert claude_writer.usage["windows"] == {"five_hour": {"used": 0.45, "resets_at": 1798095600}}
    assert (claude_writer.usage["input_tokens"], claude_writer.usage["output_tokens"]) == (602, 4)
    # Balasan tanpa angka jatah tidak menghapus angka terakhir
    claude_writer.record_limits({"status": "allowed"})
    assert claude_writer.usage["windows"]


def test_chosen_model_and_effort_reach_claude(monkeypatch):
    seen = []

    async def fake_ask(prompt, system, model, effort):
        seen.append((model, effort))
        return "ok"

    monkeypatch.setattr(claude_writer, "_ask", fake_ask)
    monkeypatch.setattr(routes, "claude_available", lambda: True)

    async def request(**choice):
        routes.select_engine(WriterChoice(engine="claude", **choice))
        await gc.generate_with_fallback("generation", "halo", SimpleNamespace(system_instruction="s"))

    asyncio.run(request())
    asyncio.run(request(claude_model="opus", claude_effort="high"))
    assert seen == [("sonnet", "medium"), ("opus", "high")]
