from __future__ import annotations

from pathlib import Path

from chat2pdf.naming import clean_title, slugify, unique_path
from chat2pdf.providers import detect_provider, provider_meta


def test_detect_provider_by_host_and_subdomain():
    assert detect_provider("https://chatgpt.com/share/abc") == "chatgpt"
    assert detect_provider("chat.openai.com/share/x") == "chatgpt"
    assert detect_provider("https://www.claude.ai/share/x") == "claude"
    assert detect_provider("https://example.com/chat") == "other"


def test_provider_meta_falls_back():
    assert provider_meta("chatgpt")[0] == "ChatGPT"
    assert provider_meta("nope")[0] == "AI Chat"


def test_clean_title_strips_site_suffix_and_uses_first_prompt():
    assert clean_title("A chat - ChatGPT", "chatgpt", "Hello") == "A chat"
    assert clean_title("ChatGPT", "chatgpt", "How do I test this?") == "How do I test this?"
    assert clean_title("", "claude", "") == "Chat with Claude"


def test_slugify_and_unique_path(tmp_path: Path):
    assert slugify("Hello, World!") == "hello-world"
    assert slugify("   ") == "chat"
    first = tmp_path / "x.pdf"
    first.write_bytes(b"x")
    assert unique_path(tmp_path, "x") == tmp_path / "x-1.pdf"
