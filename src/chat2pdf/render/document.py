from __future__ import annotations

import datetime as dt
import html as htmllib
from importlib.resources import files
from string import Template

from bs4 import BeautifulSoup

from ..models import Conversation, RenderOptions
from ..providers import provider_meta
from .themes import THEMES, pygments_css

KATEX_HEAD = (
    '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">'
    '<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>'
    '<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>'
)
KATEX_TAIL = r"""<script>
window.addEventListener('load',()=>{try{renderMathInElement(document.body,{delimiters:[{left:'\\[',right:'\\]',display:true},{left:'\\(',right:'\\)',display:false}],throwOnError:false})}catch(e){}
 (document.fonts?document.fonts.ready:Promise.resolve()).then(()=>window.__ready=true)});
setTimeout(()=>window.__ready=true,9000);
</script>"""

# Fit wide code/ASCII without reflowing it: shrink the font, never wrap the lines.
# In landscape mode, overflowing blocks instead move to their own A4 landscape page.
FIT_SCRIPT = r"""<script>
window.__c2pFit = () => {
  const landscape = document.body.classList.contains('paged') &&
                    document.body.dataset.c2pWide === 'landscape';
  const fit = (el) => {
    el.style.fontSize = '';
    const max = el.clientWidth;
    if (!max || el.scrollWidth <= max + 1) return;
    if (landscape) {
      el.classList.add('wide-block');
      // The block now has a whole A4 landscape page (~1032 CSS px wide).
      const wideMax = 980;
      if (el.scrollWidth > wideMax) {
        const size = parseFloat(getComputedStyle(el).fontSize) || 12.5;
        const next = Math.max(6, size * (wideMax / el.scrollWidth));
        el.style.fontSize = next.toFixed(2) + 'px';
      }
      return;
    }
    const size = parseFloat(getComputedStyle(el).fontSize) || 12.5;
    const next = Math.max(6, size * (max / el.scrollWidth));
    el.style.fontSize = next.toFixed(2) + 'px';
  };
  document.querySelectorAll('pre.hl').forEach(fit);
  document.querySelectorAll('.paged table').forEach(fit);
};
window.addEventListener('load', () => { try { window.__c2pFit(); } catch (e) {} });
</script>"""


def _read(name: str) -> str:
    return files("chat2pdf").joinpath("templates", name).read_text(encoding="utf-8")


def _prepare_bodies(conv: Conversation) -> list[str]:
    """Give every heading an anchor so the contents page can link to it."""
    bodies: list[str] = []
    for index, msg in enumerate(conv.messages):
        soup = BeautifulSoup(msg.html, "html.parser")
        for number, heading in enumerate(soup.find_all(["h1", "h2", "h3"]), start=1):
            if not heading.get("id"):
                heading["id"] = f"sec-{index}-{number}"
        bodies.append(str(soup))
    return bodies


def _message_html(conv: Conversation, index: int, body: str) -> str:
    msg = conv.messages[index]
    pname, _ = provider_meta(conv.provider)
    who = "You" if msg.role == "user" else pname
    dot = "U" if msg.role == "user" else pname[:1]
    cls = "body plain" if (msg.role == "user" and msg.plain) else "body"
    return (
        f'<section class="msg {htmllib.escape(msg.role)}">'
        f'<div class="who"><span class="dot">{htmllib.escape(dot)}</span>'
        f"{htmllib.escape(who)}</div>"
        f'<div class="{cls}" dir="auto">{body}</div></section>'
    )


def _headings(bodies: list[str]) -> list[tuple[str, str | None]]:
    items: list[tuple[str, str | None]] = []
    for body in bodies:
        soup = BeautifulSoup(body, "html.parser")
        for heading in soup.find_all(["h1", "h2", "h3"]):
            text = heading.get_text(" ", strip=True)
            if text:
                items.append((text[:120], heading.get("id")))
    return items


def _cover_html(conv: Conversation, pname: str, url: str, count: int) -> str:
    return (
        '<section class="cover">'
        f'<div class="cover-title">{htmllib.escape(conv.title)}</div>'
        f'<div class="meta"><span class="pill">{htmllib.escape(pname)}</span>'
        f"<span>{count} messages</span><span>{dt.datetime.now():%b %d, %Y}</span></div>"
        f'<div class="src">{htmllib.escape(url)}</div>'
        "</section>"
    )


def _toc_html(bodies: list[str]) -> str:
    headings = _headings(bodies)
    if not headings:
        return ""
    rows = []
    for text, anchor in headings:
        label = htmllib.escape(text)
        rows.append(
            f'<li><a href="#{htmllib.escape(anchor)}">{label}</a></li>'
            if anchor
            else f"<li>{label}</li>"
        )
    return f'<nav class="toc"><div class="toc-title">Contents</div><ol>{"".join(rows)}</ol></nav>'


def build_html(conv: Conversation, theme: str, mode: str, options: RenderOptions) -> str:
    pname, color = provider_meta(conv.provider)
    if theme == "dark" and conv.provider == "grok":
        color = "#c9c9d6"

    bodies = _prepare_bodies(conv)
    body = "\n".join(_message_html(conv, i, bodies[i]) for i in range(len(conv.messages)))
    has_math = any(
        ("\\(" in m.html or "\\[" in m.html or 'class="tex"' in m.html) for m in conv.messages
    )
    colors = THEMES[theme]
    t = Template(_read("document.html"))
    return t.substitute(
        title=htmllib.escape(conv.title),
        pname=htmllib.escape(pname),
        count=str(len(conv.messages)),
        date=dt.datetime.now().strftime("%b %d, %Y"),
        url=htmllib.escape(conv.url),
        messages=body,
        mode=mode,
        wide_blocks=options.wide_blocks,
        accent=color,
        accent_soft=color + "22",
        accent_faint=color + "05",
        bg=colors["BG"],
        fg=colors["FG"],
        muted=colors["MUTED"],
        card=colors["CARD"],
        border=colors["BORDER"],
        code=colors["CODE"],
        codefg=colors["CODEFG"],
        screen_css=_read("screen.css"),
        print_css=_read("print.css"),
        pygments_css=pygments_css(theme),
        katex_head=KATEX_HEAD if has_math else "",
        katex_tail=KATEX_TAIL if has_math else "<script>window.__ready=true</script>",
        fit_script=FIT_SCRIPT,
        cover=(
            _cover_html(conv, pname, conv.url, len(conv.messages))
            if options.cover and mode == "paged"
            else ""
        ),
        toc=_toc_html(bodies) if options.toc and mode == "paged" else "",
    )
