from __future__ import annotations

import re
from pathlib import Path

from .providers import PROVIDERS, provider_meta

_TITLE_SUFFIX = re.compile(
    r"\s*[-|\u2013\u2014]\s*(ChatGPT|Claude|Gemini|Grok|DeepSeek|Qwen.*|Google Gemini)\s*$",
    re.I,
)
_GENERIC_TITLES = {
    "chatgpt",
    "claude",
    "gemini",
    "grok",
    "deepseek",
    "qwen",
    "shared conversation",
    "check out this chat",
}


def slugify(text: str, n: int = 60) -> str:
    s = re.sub(r"[^\w\-]+", "-", text.strip(), flags=re.UNICODE).strip("-_")
    return (s[:n].strip("-_") or "chat").lower()


def clean_title(raw: str, provider: str, first_user: str) -> str:
    t = _TITLE_SUFFIX.sub("", raw or "").strip()
    if not t or t.lower() in _GENERIC_TITLES:
        t = re.sub(r"\s+", " ", first_user).strip()[:200]
    return t or f"Chat with {provider_meta(provider)[0]}"


def unique_path(folder: Path, stem: str) -> Path:
    p, i = folder / f"{stem}.pdf", 1
    while p.exists():
        p, i = folder / f"{stem}-{i}.pdf", i + 1
    return p


def provider_names() -> list[str]:
    return [p.name for p in PROVIDERS.values()]
