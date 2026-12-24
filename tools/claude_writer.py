"""
Penulis naskah lewat langganan Claude pribadi, memakai login Claude Code di laptop ini.
Hanya untuk pemilik langganan di laptopnya sendiri. Anthropic melarang aplikasi memakai kredensial langganan
untuk melayani orang lain, jadi di versi terpasang fitur ini mati sampai pemilik laptop mengisi ATC_CLAUDE_CLI
di .env dengan lokasi claude.exe miliknya. Program Claude Code dan login tidak pernah ikut dibundel.
"""
import asyncio
import importlib.util
import os
import sys
import tempfile
import time
from contextvars import ContextVar
from types import SimpleNamespace
from typing import Any, Dict, Tuple

# Menulis naskah panjang butuh lebih lama daripada batas per model Gemini
CLAUDE_TIMEOUT_SECONDS = 240.0

# Mesin tulis pilihan pengguna untuk permintaan yang sedang berjalan, disetel di api/routes.py
writing_engine: ContextVar[str] = ContextVar("writing_engine", default="gemini")
# Model dan effort Claude untuk permintaan yang sama
claude_choice: ContextVar[Tuple[str, str]] = ContextVar("claude_choice", default=("sonnet", "medium"))

# Pemakaian sejak aplikasi dibuka. Jatah langganan ikut di setiap balasan Claude, tidak bisa ditanya tanpa mengirim pesan.
usage: Dict[str, Any] = {"input_tokens": 0, "output_tokens": 0, "windows": {}, "checked_at": None}


def record_limits(raw: Dict[str, Any]) -> None:
    windows = {
        name: {"used": w["utilization"], "resets_at": w["resetsAt"]}
        for name, w in (raw.get("unifiedWindows") or {}).items()
        if w.get("utilization") is not None and w.get("resetsAt")
    }
    if windows:
        usage.update(windows=windows, checked_at=time.time())


def record_tokens(used: Dict[str, Any]) -> None:
    usage["input_tokens"] += sum(used.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    usage["output_tokens"] += used.get("output_tokens") or 0


def claude_available() -> bool:
    """Versi terpasang butuh ATC_CLAUDE_CLI di .env, mode dev cukup SDK-nya terpasang."""
    if getattr(sys, "frozen", False) and not os.path.isfile(os.getenv("ATC_CLAUDE_CLI", "")):
        return False
    return importlib.util.find_spec("claude_agent_sdk") is not None


async def _ask(prompt: str, system: str, model: str, effort: str) -> str:
    from claude_agent_sdk import ClaudeAgentOptions, RateLimitEvent, ResultMessage, query

    options = ClaudeAgentOptions(
        model=model,
        system_prompt=system,
        effort=effort,
        # Murni menulis teks: tanpa alat, tanpa MCP, tanpa CLAUDE.md, hook, atau setelan pribadi
        tools=[],
        strict_mcp_config=True,
        setting_sources=[],
        cwd=tempfile.gettempdir(),
        cli_path=os.getenv("ATC_CLAUDE_CLI") or None,
        max_turns=1,
        extra_args={"no-session-persistence": None},
        # API key di environment membuat Claude Code menagih per token, bukan memakai langganan
        env={"ANTHROPIC_API_KEY": ""},
    )
    result = None
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, RateLimitEvent):
            record_limits(message.rate_limit_info.raw)
        elif isinstance(message, ResultMessage):
            result = message
            record_tokens(message.usage or {})
    if result is None or result.is_error or not (result.result or "").strip():
        raise RuntimeError(f"Claude gagal menulis: {result.result or result.errors if result else 'tanpa hasil'}")
    return result.result


async def write_with_claude(prompt: str, config: Any) -> SimpleNamespace:
    """Bentuk balasannya mengikuti respons Gemini, pemanggil cukup membaca .text."""
    return SimpleNamespace(text=await asyncio.wait_for(_ask(prompt, config.system_instruction, *claude_choice.get()), CLAUDE_TIMEOUT_SECONDS))


async def refresh_usage() -> Dict[str, Any]:
    """Mengirim satu pesan sangat pendek supaya angka jatah langganan terbaru ikut di balasannya."""
    before = usage["checked_at"]
    try:
        await asyncio.wait_for(_ask("Balas: ok", "Jawab satu kata.", "haiku", "low"), 45.0)
    except Exception:
        # Saat jatah habis pesannya ditolak, tapi angka jatahnya tetap terkirim
        if usage["checked_at"] == before:
            raise
    return usage
