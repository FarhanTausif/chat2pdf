from __future__ import annotations

import re

from bs4 import BeautifulSoup

from chat2pdf.sanitize import sanitize


def text_of(html: str) -> str:
    return BeautifulSoup(html, "html.parser").get_text()


def test_svg_is_preserved_as_embedded_image():
    result = sanitize(
        "<div><svg viewBox='0 0 10 10'><rect width='10' height='10'/><text>Hi</text></svg></div>"
    )
    assert "data:image/svg+xml;base64," in result.html
    assert '<img class="diagram"' in result.html
    assert "<svg" not in result.html


def test_canvas_is_dropped_with_note():
    result = sanitize("<div><canvas width='10' height='10'></canvas></div>")
    assert "<canvas" not in result.html
    assert result.notes


def test_ascii_art_text_is_preserved_exactly():
    art = "┌─────┐\n│  A  │──▶ B\n└─────┘"
    result = sanitize(f"<pre>{art}</pre>")
    assert text_of(result.html).strip() == art
    assert "white-space" not in result.html


def test_mermaid_source_is_marked_and_not_pygmented():
    src = "graph TD\n  A[Start] --> B{Done?}"
    result = sanitize(f'<pre><code class="language-mermaid">{src}</code></pre>')
    assert 'data-c2p-mermaid-source="1"' in result.html
    assert 'data-lang="mermaid"' in result.html
    assert text_of(result.html).strip() == src


def test_table_alignment_and_structure_survive():
    html = (
        '<table><thead><tr><th style="text-align:right">N</th></tr></thead>'
        '<tbody><tr><td style="text-align:right">1</td></tr></tbody></table>'
    )
    result = sanitize(html)
    assert "text-align:right" in result.html
    assert "<thead>" in result.html
    assert "colspan" not in result.html


def test_internal_anchors_are_prefixed_and_kept():
    result = sanitize(
        '<p>See <a href="#fn1">note</a></p><p id="fn1">ok</p>',
        prefix="m0-",
    )
    assert 'id="m0-fn1"' in result.html
    assert 'href="#m0-fn1"' in result.html


def test_details_are_forced_open_and_task_lists_keep_state():
    result = sanitize(
        "<details><summary>More</summary><p>x</p></details>"
        '<ul><li><input type="checkbox" checked> done</li>'
        '<li><input type="checkbox"> todo</li></ul>'
    )
    assert "<details open" in result.html
    assert "☑" in result.html and "☐" in result.html
    assert "<input" not in result.html


def test_scripts_events_and_unsafe_urls_are_removed():
    result = sanitize(
        '<p onclick="evil()">hi</p>'
        "<script>alert(1)</script>"
        '<a href="javascript:evil()">bad</a>'
        '<img src="blob:https://x/y" alt="chart">'
    )
    assert "<script" not in result.html
    assert "onclick" not in result.html
    assert "javascript:" not in result.html
    assert "<img" not in result.html


def test_svg_scripts_and_events_are_removed_before_embedding():
    result = sanitize(
        "<svg xmlns='http://www.w3.org/2000/svg' onload='evil()'>"
        "<script>alert(1)</script><text>Safe</text></svg>"
    )
    assert "onload" not in result.html
    assert "<script" not in result.html
    assert re.search(r"data:image/svg\+xml;base64,", result.html)
