from __future__ import annotations

import pytest
from playwright.sync_api import sync_playwright

from chat2pdf.extract import extract

pytestmark = pytest.mark.browser

HTML = """
<html><body>
<div data-role="user"><p>Show me a diagram</p></div>
<div data-role="assistant">
  <h2>Answer</h2>
  <p>Here it is:</p>
  <svg viewBox="0 0 100 40"><rect width="100" height="40" fill="#eee"/><text x="5" y="25">SVG</text></svg>
  <canvas width="40" height="20"></canvas>
  <pre><code class="language-mermaid">graph TD
  A[Start] --&gt; B[Done]</code></pre>
  <pre>┌───┐
│ A │
└───┘</pre>
  <table><thead><tr><th>N</th></tr></thead><tbody><tr><td>1</td></tr></tbody></table>
  <details><summary>More</summary><p>hidden</p></details>
  <ul><li><input type="checkbox" checked> done</li></ul>
</div>
</body></html>
"""


def test_extract_preserves_diagrams_and_structure():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(HTML, wait_until="load")
        data = extract(page, "other")
        browser.close()

    assert [m.role for m in data.messages] == ["user", "assistant"]
    assistant = data.messages[1].html
    assert "data:image/svg+xml;base64," in assistant
    assert "data:image/png;base64," in assistant
    assert "data-c2p-mermaid-source" in assistant
    assert "┌───┐" in assistant
    assert "text-align" not in assistant  # no style was set on this table
    assert "<details open" in assistant
    assert "☑" in assistant
    assert "<canvas" not in assistant


def test_extract_returns_raw_fallback_when_nothing_matches():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content("<html><body><p>just a page</p></body></html>")
        data = extract(page, "other")
        browser.close()
    assert data.method == "raw"
    assert not data.messages
