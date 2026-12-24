import asyncio
import sys
from types import SimpleNamespace

import pytest

from fastapi import HTTPException

from api import routes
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


def test_installed_app_rejects_claude(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert claude_writer.claude_model() == ""
    with pytest.raises(HTTPException) as err:
        routes.select_engine("claude")
    assert err.value.status_code == 400
