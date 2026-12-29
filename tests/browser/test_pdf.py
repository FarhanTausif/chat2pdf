from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright
from pypdf import PdfReader

from chat2pdf.models import Conversation, Message, RenderOptions
from chat2pdf.render.diagrams import RENDER_JS, mermaid_path
from chat2pdf.render.document import build_html
from chat2pdf.render.paged import write_paged
from chat2pdf.render.postprocess import finalize_pdf
from chat2pdf.sanitize import sanitize

pytestmark = pytest.mark.browser


def test_paged_pdf_has_outline_metadata_and_diagram(tmp_path: Path):
    svg = sanitize(
        "<h2>Section One</h2><p>Hello</p>"
        "<svg viewBox='0 0 100 40'><rect width='100' height='40'/>"
        "<text x='5' y='25'>Vector</text></svg>"
        "<pre>┌─┐\n│ │\n└─┘</pre>"
    ).html
    conv = Conversation(
        "PDF test",
        "other",
        "https://example.com/chat",
        [Message("user", "<p>Question</p>"), Message("assistant", svg)],
    )
    html = build_html(conv, "light", "paged", RenderOptions())
    path = tmp_path / "test.pdf"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 900, "height": 900})
        page.set_content(html, wait_until="load")
        write_paged(page, path, conv.title)
        browser.close()

    finalize_pdf(path, conv.title, conv.provider, conv.url)
    reader = PdfReader(path)
    assert len(reader.pages) >= 1
    assert reader.metadata.get("/Title") == "PDF test"
    assert [o.title for o in reader.outline if not isinstance(o, list)]
    text = "\n".join(p.extract_text() or "" for p in reader.pages)
    assert "Section One" in text
    assert "┌─┐" in text


def test_mermaid_source_renders_to_svg():
    if mermaid_path() is None:
        pytest.skip("Mermaid asset not installed")
    conv = Conversation(
        "Mermaid",
        "other",
        "https://example.com",
        [
            Message(
                "assistant",
                '<pre class="hl mermaid-source" data-c2p-mermaid-source="1" '
                'data-lang="mermaid" data-c2p-mermaid="graph TD;A-->B"></pre>',
            )
        ],
    )
    html = build_html(conv, "light", "paged", RenderOptions())
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html, wait_until="load")
        page.add_script_tag(path=str(mermaid_path()))
        result = page.evaluate(RENDER_JS, "light")
        count = page.evaluate("() => document.querySelectorAll('svg').length")
        browser.close()
    assert result["rendered"] == 1
    assert count >= 1
