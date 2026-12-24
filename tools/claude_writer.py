"""
Penulis naskah lewat langganan Claude pribadi, memakai login Claude Code di laptop ini.
Hanya untuk pemilik langganan di mode dev. Anthropic melarang aplikasi memakai kredensial langganan
untuk melayani orang lain, jadi versi terpasang tidak pernah memakainya dan SDK-nya tidak ikut dibundel.
"""
import asyncio
import importlib.util
import os
import sys
import tempfile
from contextvars import ContextVar
from types import SimpleNamespace
from typing import Any

# Menulis naskah panjang butuh lebih lama daripada batas per model Gemini
CLAUDE_TIMEOUT_SECONDS = 240.0

# Mesin tulis pilihan pengguna untuk permintaan yang sedang berjalan, disetel di api/routes.py
writing_engine: ContextVar[str] = ContextVar("writing_engine", default="gemini")


def claude_model() -> str:
    """Model Claude yang dipakai. Kosong berarti Claude tidak tersedia: versi terpasang atau SDK belum dipasang."""
    if getattr(sys, "frozen", False) or not importlib.util.find_spec("claude_agent_sdk"):
        return ""
    return os.getenv("ATC_CLAUDE_MODEL", "").strip() or "sonnet"


async def _ask(prompt: str, config: Any) -> str:
    from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

    options = ClaudeAgentOptions(
        model=claude_model(),
        system_prompt=config.system_instruction,
        effort="high" if config.thinking_config else "medium",
        # Murni menulis teks: tanpa alat, tanpa MCP, tanpa CLAUDE.md, hook, atau setelan pribadi
        tools=[],
        strict_mcp_config=True,
        setting_sources=[],
        cwd=tempfile.gettempdir(),
        max_turns=1,
        extra_args={"no-session-persistence": None},
        # API key di environment membuat Claude Code menagih per token, bukan memakai langganan
        env={"ANTHROPIC_API_KEY": ""},
    )
    result = None
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, ResultMessage):
            result = message
    if result is None or result.is_error or not (result.result or "").strip():
        raise RuntimeError(f"Claude gagal menulis: {result.result or result.errors if result else 'tanpa hasil'}")
    return result.result


async def write_with_claude(prompt: str, config: Any) -> SimpleNamespace:
    """Bentuk balasannya mengikuti respons Gemini, pemanggil cukup membaca .text."""
    return SimpleNamespace(text=await asyncio.wait_for(_ask(prompt, config), CLAUDE_TIMEOUT_SECONDS))
