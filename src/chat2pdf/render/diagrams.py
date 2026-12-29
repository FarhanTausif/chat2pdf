from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from ..models import Conversation


def mermaid_path() -> Path | None:
    try:
        path = Path(str(files("chat2pdf").joinpath("assets", "mermaid", "mermaid.min.js")))
    except Exception:
        return None
    return path if path.is_file() else None


def has_mermaid_sources(conv: Conversation) -> bool:
    return any("data-c2p-mermaid-source" in m.html for m in conv.messages)


RENDER_JS = r"""
async (theme) => {
  if (typeof mermaid === 'undefined') return {rendered: 0, failed: 0, missing: true};
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: 'strict',
    theme: theme === 'dark' ? 'dark' : 'default',
    fontFamily: 'Inter, Segoe UI, Arial, sans-serif',
  });
  let rendered = 0, failed = 0;
  const nodes = [...document.querySelectorAll('[data-c2p-mermaid-source]')];
  for (let i = 0; i < nodes.length; i++) {
    const el = nodes[i];
    const src = el.getAttribute('data-c2p-mermaid') || el.textContent || '';
    try {
      const {svg} = await mermaid.render('c2p-mermaid-' + i + '-' + Date.now(), src);
      el.outerHTML = svg;
      rendered++;
    } catch (e) {
      failed++;
    }
  }
  return {rendered, failed, missing: false};
}
"""


def render_mermaid(page, theme: str) -> dict:
    path = mermaid_path()
    if path is None:
        return {"rendered": 0, "failed": 0, "missing": True}
    page.add_script_tag(path=str(path))
    return page.evaluate(RENDER_JS, theme)
