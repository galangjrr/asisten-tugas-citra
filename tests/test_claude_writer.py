import asyncio
import sys
from types import SimpleNamespace

import pytest

from tools import claude_writer, gemini_client as gc


@pytest.fixture
def writer(monkeypatch):
    calls = []

    async def fake_write(prompt, config):
        calls.append(prompt)
        return SimpleNamespace(text="dari claude")

    monkeypatch.setenv("ATC_CLAUDE_MODEL", "sonnet")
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


def run(category):
    return asyncio.run(gc.generate_with_fallback(category, "halo")).text


def test_only_writing_goes_to_claude(writer, monkeypatch):
    fake_gemini(monkeypatch)
    assert run("generation") == "dari claude"
    assert run("fast") == "dari gemini"


def test_claude_failure_falls_back_to_gemini(writer, monkeypatch):
    async def broken(prompt, config):
        raise RuntimeError("limit")

    fake_gemini(monkeypatch)
    monkeypatch.setattr(gc, "write_with_claude", broken)
    assert run("generation") == "dari gemini"


def test_installed_app_never_uses_subscription(writer, monkeypatch):
    fake_gemini(monkeypatch)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert claude_writer.claude_model() == ""
    assert run("generation") == "dari gemini"
    assert writer == []
