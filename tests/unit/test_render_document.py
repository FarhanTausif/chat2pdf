from __future__ import annotations

from chat2pdf.models import Conversation, Message, RenderOptions
from chat2pdf.render.document import build_html


def test_build_html_has_lang_title_and_messages():
    conv = Conversation(
        "Test chat",
        "chatgpt",
        "https://chatgpt.com/share/x",
        [Message("user", "<p>Hello</p>"), Message("assistant", "<p>Hi</p>")],
    )
    html = build_html(conv, "light", "paged", RenderOptions())
    assert '<html lang="en">' in html
    assert "<title>Test chat</title>" in html
    assert "Hello" in html and "Hi" in html
    assert 'class="msg user"' in html
    assert "@page" in html or "print" in html


def test_mermaid_source_survives_into_render_html():
    conv = Conversation(
        "Diagram",
        "other",
        "https://example.com",
        [
            Message(
                "assistant",
                '<pre class="hl mermaid-source" data-c2p-mermaid-source="1" '
                'data-lang="mermaid" data-c2p-mermaid="graph TD;A-->B"><code>x</code></pre>',
            )
        ],
    )
    html = build_html(conv, "light", "pageless", RenderOptions())
    assert "data-c2p-mermaid-source" in html
