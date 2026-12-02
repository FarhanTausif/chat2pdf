#!/usr/bin/env python3
"""
chat2pdf  -  turn any shared AI-chat link into a beautiful PDF.

    python chat2pdf.py                      # launch the TUI
    python chat2pdf.py URL -m pageless      # headless CLI: pageless | paged | both

Works with ChatGPT, Claude, Gemini, Grok, DeepSeek, Qwen (tuned extractors) and
falls back to a smart full-page capture for every other site.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html as htmllib
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse

__version__ = "1.0.0"

# --------------------------------------------------------------------------- #
#  Providers
# --------------------------------------------------------------------------- #
PROVIDERS = {
    #  key         display      brand colour  host suffixes
    "chatgpt":    ("ChatGPT",    "#10a37f", ("chatgpt.com", "chat.openai.com", "openai.com")),
    "claude":     ("Claude",     "#d97757", ("claude.ai",)),
    "gemini":     ("Gemini",     "#4285f4", ("gemini.google.com", "g.co", "bard.google.com")),
    "grok":       ("Grok",       "#8a8a99", ("grok.com", "x.com", "x.ai", "grok.x.ai")),
    "deepseek":   ("DeepSeek",   "#4d6bfe", ("deepseek.com",)),
    "qwen":       ("Qwen",       "#7c5cff", ("qwen.ai", "qwenlm.ai", "qianwen.com", "tongyi.aliyun.com")),
    "mistral":    ("Le Chat",    "#fa5310", ("mistral.ai",)),
    "perplexity": ("Perplexity", "#20b8cd", ("perplexity.ai",)),
    "copilot":    ("Copilot",    "#2f9bff", ("copilot.microsoft.com",)),
    "kimi":       ("Kimi",       "#2d6bff", ("kimi.com", "kimi.moonshot.cn")),
    "poe":        ("Poe",        "#7b5cff", ("poe.com",)),
}
OTHER = ("AI Chat", "#8b5cf6", ())

PAGELESS_WIDTH = 900          # px
MAX_PAGE_PX = 19000           # Chromium's hard PDF page limit is 200in (19200px)


def detect_provider(url: str) -> str:
    host = (urlparse(url if "//" in url else "https://" + url).hostname or "").lower()
    for key, (_, _, hosts) in PROVIDERS.items():
        if any(host == h or host.endswith("." + h) for h in hosts):
            return key
    return "other"


def provider_meta(key: str):
    return PROVIDERS.get(key, OTHER)[:2]


# --------------------------------------------------------------------------- #
#  Browser-side JavaScript
# --------------------------------------------------------------------------- #
JS_EXTRACT = r"""
(provider) => {
  const q = (s, r = document) => { try { return [...r.querySelectorAll(s)]; } catch (e) { return []; } };
  const U = el => ({role: 'user', el}), A = el => ({role: 'assistant', el});
  const spec = {
    chatgpt: () => q('[data-message-author-role]').map(e => ({
      role: e.getAttribute('data-message-author-role') === 'user' ? 'user' : 'assistant',
      el: e.querySelector('.markdown, .prose') || e })),
    claude: () => [
      ...q('[data-testid="user-message"]').map(U),
      ...q('.font-claude-response, .font-claude-message, [class*="font-claude-response"]').map(A)],
    gemini: () => [
      ...q('user-query .query-text, user-query-content .query-text, .query-text').map(U),
      ...q('model-response message-content, model-response .markdown, .model-response-text').map(A)],
    grok: () => [
      ...q('.items-end .message-bubble').map(U),
      ...q('.response-content-markdown, .items-start .message-bubble').map(A)],
    deepseek: () => q('.ds-message').map(e => {
      const md = e.querySelector('.ds-markdown'); return md ? A(md) : U(e); }),
    qwen: () => [
      ...q('[class*="user-message"], [class*="questionItem"], [class*="UserMessage"]').map(U),
      ...q('[class*="response-message-content"], .qwen-markdown, [class*="markdown-body"]').map(A)],
  };
  const generic = () => {
    const tries = [
      () => spec.chatgpt(),
      () => [
        ...q('[data-role="user"], [data-message-role="user"], [data-testid*="user-message"], [class*="user-message" i], [class*="UserMessage"], [class*="human-message" i], [class*="query-text" i]').map(U),
        ...q('[data-role="assistant"], [data-message-role="assistant"], [data-testid*="assistant-message"], [data-testid*="bot-message"], [class*="assistant-message" i], [class*="AssistantMessage"], [class*="bot-message" i], [class*="ai-message" i], [class*="response-message" i], [class*="markdown-body"], .markdown, .prose').map(A)],
    ];
    for (const t of tries) { const r = t(); if (r.length >= 2) return r; }
    return [];
  };
  let items = (spec[provider] || generic)();
  if (!items.length) items = generic();
  items = items.filter(i => i.el);
  items = items.filter((i, k) => items.findIndex(o => o.el === i.el) === k);        // unique
  items = items.filter(i => !items.some(o => o.el !== i.el && i.el.contains(o.el))); // innermost
  items.sort((a, b) => (a.el.compareDocumentPosition(b.el) & Node.DOCUMENT_POSITION_FOLLOWING) ? -1 : 1);

  const tex = (node, t, display) => {
    const s = document.createElement('span'); s.className = 'tex';
    s.textContent = display ? '\\[' + t + '\\]' : '\\(' + t + '\\)'; node.replaceWith(s); };
  const out = [];
  for (const it of items) {
    const c = it.el.cloneNode(true);
    const ann = n => n.querySelector('annotation[encoding="application/x-tex"]');
    c.querySelectorAll('.katex-display').forEach(n => { const a = ann(n); if (a) tex(n, a.textContent, true); });
    c.querySelectorAll('.katex').forEach(n => { const a = ann(n); if (a) tex(n, a.textContent, false); });
    c.querySelectorAll('[data-math]').forEach(n =>
      tex(n, n.getAttribute('data-math'), n.classList.contains('math-block') || n.tagName === 'DIV'));
    c.querySelectorAll('img').forEach(i => { try { i.setAttribute('src', i.src); } catch (e) {} });
    c.querySelectorAll('a').forEach(a => { try { a.setAttribute('href', a.href); } catch (e) {} });
    if (!(c.textContent || '').trim() && !c.querySelector('img')) continue;
    out.push({role: it.role, html: c.innerHTML});
  }
  const og = document.querySelector('meta[property="og:title"]');
  return {title: (og && og.content) || document.title || '', messages: out};
}
"""

JS_COUNT = "(p) => { try { return (%s)(p).messages.length; } catch (e) { return 0; } }" % JS_EXTRACT.strip()

JS_SCROLL = r"""
async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const els = [document.scrollingElement, ...[...document.querySelectorAll('*')].filter(e =>
    e.scrollHeight > e.clientHeight + 50 && /(auto|scroll)/.test(getComputedStyle(e).overflowY))];
  for (const e of els.slice(0, 12)) {
    let last = -1;
    for (let i = 0; i < 80; i++) { e.scrollTop = e.scrollHeight; await sleep(110);
      if (e.scrollHeight === last) break; last = e.scrollHeight; }
    e.scrollTop = 0;
  }
}
"""

JS_RAW_PREP = r"""
() => {
  const vh = window.innerHeight;
  document.querySelectorAll('*').forEach(e => {
    const cs = getComputedStyle(e);
    if (cs.position === 'fixed') { if (e.getBoundingClientRect().height < vh * 0.9) e.style.display = 'none'; else e.style.position = 'static'; }
    else if (cs.position === 'sticky') e.style.position = 'static';
    if (/(auto|scroll)/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 20) {
      e.style.height = 'auto'; e.style.maxHeight = 'none'; e.style.overflow = 'visible'; }
  });
  document.documentElement.style.height = 'auto'; document.body.style.height = 'auto';
  document.documentElement.style.overflow = 'visible'; document.body.style.overflow = 'visible';
  document.querySelectorAll('textarea, [contenteditable="true"], [role="dialog"], [class*="cookie" i]').forEach(e => {
    const f = e.closest('form') || e; f.style.display = 'none'; });
}
"""


# --------------------------------------------------------------------------- #
#  Data types
# --------------------------------------------------------------------------- #
class ChatPDFError(Exception):
    """Friendly, user-facing error."""


@dataclass
class Conversation:
    title: str
    provider: str
    url: str
    messages: list = field(default_factory=list)   # [(role, clean_html)]


@dataclass
class Output:
    mode: str
    path: Path
    pages: int
    size: int


@dataclass
class Result:
    title: str
    provider: str
    messages: int
    method: str                  # "clean" | "raw"
    outputs: list = field(default_factory=list)
    notes: list = field(default_factory=list)


Progress = Callable[[int, str], None]


# --------------------------------------------------------------------------- #
#  HTML sanitising / template
# --------------------------------------------------------------------------- #
DROP_TAGS = ["script", "style", "button", "svg", "form", "input", "textarea", "iframe",
             "noscript", "canvas", "select", "nav", "video", "audio"]
KEEP_ATTRS = {"href", "src", "alt", "colspan", "rowspan", "start"}


def _highlight(code: str, lang: str) -> str:
    try:
        from pygments import highlight
        from pygments.formatters import HtmlFormatter
        from pygments.lexers import TextLexer, get_lexer_by_name
        try:
            lexer = get_lexer_by_name(lang) if lang else TextLexer()
        except Exception:
            lexer = TextLexer()
        return highlight(code, lexer, HtmlFormatter(nowrap=True))
    except Exception:
        return htmllib.escape(code)


def sanitize(fragment: str) -> tuple[str, bool]:
    """Strip an extracted message down to clean semantic HTML. Returns (html, plain_text_only)."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(fragment, "lxml")
    root = soup.body or soup
    for t in root.find_all(DROP_TAGS):
        t.decompose()

    # code blocks -> <pre class="hl"> with plain text, optional syntax colours
    for pre in root.find_all("pre"):
        code = pre.find("code")
        text = (code or pre).get_text()
        lang = ""
        for c in (code.get("class") or []) if code else []:
            if c.startswith("language-"):
                lang = c[9:]
        if not lang:                                  # label rendered as a sibling (Claude style)
            for sib in list(pre.previous_siblings):
                if getattr(sib, "name", None) and not sib.find("pre"):
                    label = sib.get_text(strip=True).lower()
                    if re.fullmatch(r"[a-z0-9+#.\-]{1,20}", label):
                        lang = label
                        sib.decompose()
                    break
        attr = f' data-lang="{htmllib.escape(lang)}"' if lang else ""
        new = BeautifulSoup(f'<pre class="hl"{attr}><code>{_highlight(text.rstrip(chr(10)), lang)}</code></pre>',
                            "html.parser")
        pre.replace_with(new)

    for s in root.find_all("span"):
        if "tex" not in (s.get("class") or []) and not s.find_parent("pre"):
            s.unwrap()

    for tag in root.find_all(True):
        if tag.find_parent("pre"):
            continue
        keep = {k: v for k, v in tag.attrs.items() if k in KEEP_ATTRS}
        if tag.name == "span" and "tex" in (tag.get("class") or []):
            keep["class"] = "tex"
        if tag.name == "pre":
            keep = {k: v for k, v in tag.attrs.items() if k in ("class", "data-lang")}
        if tag.name == "a" and not str(keep.get("href", "")).startswith(("http://", "https://", "mailto:")):
            keep.pop("href", None)
        if tag.name == "img" and not str(keep.get("src", "")).startswith(("http://", "https://", "data:")):
            tag.decompose()
            continue
        tag.attrs = keep

    plain = root.find(["p", "div", "ul", "ol", "pre", "table", "h1", "h2", "h3", "blockquote"]) is None
    return root.decode_contents().strip(), plain


def _pygments_css(theme: str) -> str:
    try:
        from pygments.formatters import HtmlFormatter
        return HtmlFormatter(style="monokai" if theme == "dark" else "default").get_style_defs(".hl")
    except Exception:
        return ""


TEMPLATE = r"""<!doctype html><html><head><meta charset="utf-8"><title>__TITLE__</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
__KATEX_HEAD__
<style>
:root{--bg:__BG__;--fg:__FG__;--muted:__MUTED__;--card:__CARD__;--border:__BORDER__;--accent:__ACCENT__;--code:__CODE__;--codefg:__CODEFG__}
*{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}
@page{background:__BG__}
html{background:var(--bg)}
body{margin:0 auto;background:var(--bg);color:var(--fg);font:15px/1.65 "Inter","Segoe UI",Roboto,"Helvetica Neue",Arial,"Noto Sans","Noto Sans Bengali","Noto Sans CJK SC","PingFang SC","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
body.pageless{width:__W__px;padding:48px 52px 40px}
body.paged{width:100%;padding:0}
.hero{border-radius:16px;padding:26px 28px;margin-bottom:30px;background:linear-gradient(120deg,__ACCENT__22,__ACCENT__05);border:1px solid var(--border);border-left:5px solid var(--accent)}
.hero h1{margin:0 0 12px;font-size:26px;line-height:1.25;letter-spacing:-.01em}
.meta{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;color:var(--muted);font-size:12.5px}
.pill{background:var(--accent);color:#fff;border-radius:99px;padding:2px 12px;font-weight:600;font-size:12px}
.src{font-size:11.5px;color:var(--muted);margin-top:10px;word-break:break-all}
.msg{margin:0 0 22px}
.who{display:flex;align-items:center;gap:8px;font-weight:700;font-size:12px;letter-spacing:.06em;text-transform:uppercase;margin-bottom:8px;color:var(--muted)}
.dot{width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:11px;color:#fff;background:var(--accent)}
.user .dot{background:#6b7280}
.user .body{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:14px 18px}
.assistant .body{padding:2px 4px 2px 30px}
.plain{white-space:pre-wrap}
.body>:first-child{margin-top:0}.body>:last-child{margin-bottom:0}
p{margin:.7em 0}h1,h2,h3,h4{line-height:1.3;margin:1.3em 0 .5em}h1{font-size:1.5em}h2{font-size:1.28em}h3{font-size:1.12em}
a{color:var(--accent)}ul,ol{padding-left:1.6em}li{margin:.25em 0}
blockquote{margin:1em 0;padding:.2em 1em;border-left:3px solid var(--accent);color:var(--muted)}
hr{border:0;border-top:1px solid var(--border);margin:1.6em 0}
img{max-width:100%;border-radius:10px;break-inside:avoid}
table{border-collapse:collapse;margin:1em 0;max-width:100%;font-size:.93em}
th,td{border:1px solid var(--border);padding:6px 12px;text-align:left}th{background:var(--card)}tr{break-inside:avoid}
code{font:12.5px/1.5 "JetBrains Mono","Fira Code",Menlo,Consolas,"DejaVu Sans Mono",monospace}
:not(pre)>code{background:var(--card);border:1px solid var(--border);padding:1px 6px;border-radius:6px}
pre.hl{position:relative;background:var(--code)!important;color:var(--codefg);border-radius:12px;padding:16px 18px;margin:1em 0;white-space:pre-wrap;word-break:break-word;border:1px solid var(--border)}
pre.hl[data-lang]::before{content:attr(data-lang);position:absolute;top:6px;right:12px;font:600 10px sans-serif;text-transform:uppercase;letter-spacing:.08em;color:var(--muted)}
.hl{background:var(--code)}
.foot{margin-top:36px;padding-top:14px;border-top:1px solid var(--border);color:var(--muted);font-size:11px;text-align:center}
.paged .hero{margin-top:0}
.paged h1,.paged h2,.paged h3{break-after:avoid}
__PYG__
</style></head>
<body class="__MODE__">
<header class="hero"><h1>__TITLE__</h1>
<div class="meta"><span class="pill">__PNAME__</span><span>__COUNT__ messages</span><span>__DATE__</span></div>
<div class="src">__URL__</div></header>
__MSGS__
<div class="foot">Exported with chat2pdf &middot; __DATE__</div>
__KATEX_TAIL__
</body></html>"""

KATEX_HEAD = ('<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">'
              '<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>'
              '<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>')
KATEX_TAIL = r"""<script>
window.addEventListener('load',()=>{try{renderMathInElement(document.body,{delimiters:[{left:'\\[',right:'\\]',display:true},{left:'\\(',right:'\\)',display:false}],throwOnError:false})}catch(e){}
 (document.fonts?document.fonts.ready:Promise.resolve()).then(()=>window.__ready=true)});
setTimeout(()=>window.__ready=true,9000);
</script>"""

THEMES = {
    "light": dict(BG="#ffffff", FG="#1b1b24", MUTED="#6b6b7b", CARD="#f5f4fb", BORDER="#e4e2f0",
                  CODE="#f6f7fb", CODEFG="#1b1b24"),
    "dark": dict(BG="#0e0e16", FG="#e8e8f0", MUTED="#9a9ab0", CARD="#1a1a28", BORDER="#2a2a3e",
                 CODE="#12121c", CODEFG="#e8e8f0"),
}


def build_html(conv: Conversation, theme: str, mode: str) -> str:
    pname, color = provider_meta(conv.provider)
    if theme == "dark" and conv.provider == "grok":
        color = "#c9c9d6"
    parts, has_math = [], False
    for role, body_html, plain in conv.messages:
        has_math |= ("\\(" in body_html) or ("\\[" in body_html)
        who = "You" if role == "user" else pname
        dot = "U" if role == "user" else pname[:1]
        cls = "body plain" if (role == "user" and plain) else "body"
        parts.append(f'<section class="msg {role}"><div class="who"><span class="dot">{htmllib.escape(dot)}</span>'
                     f'{htmllib.escape(who)}</div><div class="{cls}" dir="auto">{body_html}</div></section>')
    t = THEMES[theme]
    now = dt.datetime.now().strftime("%b %d, %Y")
    out = TEMPLATE
    repl = {
        "__TITLE__": htmllib.escape(conv.title), "__PNAME__": htmllib.escape(pname),
        "__COUNT__": str(len(conv.messages)), "__DATE__": now, "__URL__": htmllib.escape(conv.url),
        "__MSGS__": "\n".join(parts), "__MODE__": mode, "__W__": str(PAGELESS_WIDTH),
        "__ACCENT__": color, "__PYG__": _pygments_css(theme),
        "__KATEX_HEAD__": KATEX_HEAD if has_math else "",
        "__KATEX_TAIL__": KATEX_TAIL if has_math else "<script>window.__ready=true</script>",
        "__BG__": t["BG"], "__FG__": t["FG"], "__MUTED__": t["MUTED"], "__CARD__": t["CARD"],
        "__BORDER__": t["BORDER"], "__CODE__": t["CODE"], "__CODEFG__": t["CODEFG"],
    }
    for k, v in repl.items():
        out = out.replace(k, v)
    return out


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #
def slugify(text: str, n: int = 60) -> str:
    s = re.sub(r"[^\w\-]+", "-", text.strip(), flags=re.UNICODE).strip("-_")
    return (s[:n].strip("-_") or "chat").lower()


def clean_title(raw: str, provider: str, first_user: str) -> str:
    t = re.sub(r"\s*[-|\u2013\u2014]\s*(ChatGPT|Claude|Gemini|Grok|DeepSeek|Qwen.*|Google Gemini)\s*$", "", raw or "", flags=re.I).strip()
    if not t or t.lower() in {"chatgpt", "claude", "gemini", "grok", "deepseek", "qwen", "shared conversation"}:
        t = re.sub(r"\s+", " ", first_user).strip()[:80] or f"Chat with {provider_meta(provider)[0]}"
    return t


def unique_path(folder: Path, stem: str) -> Path:
    p, i = folder / f"{stem}.pdf", 1
    while p.exists():
        p, i = folder / f"{stem}-{i}.pdf", i + 1
    return p


def count_pages(path: Path) -> int:
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(path)).pages)
    except Exception:
        return 0


def _challenged(title: str) -> bool:
    return bool(re.search(r"just a moment|attention required|verify you are human|security check", title or "", re.I))


# --------------------------------------------------------------------------- #
#  The converter
# --------------------------------------------------------------------------- #
def convert(url: str, modes=("pageless", "paged"), out_dir: str | Path = ".", theme: str = "light",
            provider: Optional[str] = None, headed: bool = False, raw: bool = False,
            progress: Optional[Progress] = None) -> Result:
    """Fetch `url`, render it, and write the requested PDFs. Blocking; run it in a thread from the TUI."""
    say: Progress = progress or (lambda p, m: None)
    if "//" not in url:
        url = "https://" + url
    if not re.match(r"https?://[^\s]+\.[^\s]+|https?://localhost|https?://127\.", url):
        raise ChatPDFError("That doesn't look like a valid link.")
    provider = provider or detect_provider(url)
    pname = provider_meta(provider)[0]
    out_dir = Path(out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        from playwright.sync_api import Error as PWError, TimeoutError as PWTimeout, sync_playwright
    except ImportError:
        raise ChatPDFError("Playwright is missing.  Run: pip install playwright && playwright install chromium")

    say(5, "Launching headless Chromium")
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=not headed,
                                        args=["--disable-blink-features=AutomationControlled"])
        except PWError as e:
            if "Executable doesn't exist" in str(e):
                raise ChatPDFError("Chromium is not installed.  Run: playwright install chromium")
            raise ChatPDFError(f"Could not start the browser: {str(e).splitlines()[0]}")
        ctx = browser.new_context(
            viewport={"width": 1280, "height": 900}, locale="en-US", device_scale_factor=1,
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"))
        page = ctx.new_page()
        try:
            say(15, f"Opening {pname} link")
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
            except PWTimeout:
                raise ChatPDFError("The page took too long to load. Check the link / your connection.")
            except PWError as e:
                raise ChatPDFError(f"Could not open the link: {str(e).splitlines()[0]}")

            if _challenged(page.title()):
                if headed:
                    say(20, "Bot check detected - solve it in the browser window…")
                    try:
                        page.wait_for_function("() => !/just a moment|attention required|verify you are human/i.test(document.title)", timeout=120000)
                    except PWTimeout:
                        raise ChatPDFError("The bot check was not completed in time.")
                else:
                    raise ChatPDFError("The site served a bot check. Retry with --headed (or toggle 'Visible browser') and solve it once.")

            say(30, "Waiting for the conversation to render")
            try:
                page.wait_for_load_state("networkidle", timeout=8000)
            except PWTimeout:
                pass
            if not raw:
                try:
                    page.wait_for_function(f"() => ({JS_COUNT})('{provider}') > 0", timeout=22000 if provider != "other" else 6000)
                except PWTimeout:
                    pass

            say(48, "Scrolling to load everything")
            try:
                page.evaluate(JS_SCROLL)
            except PWError:
                pass

            say(62, "Extracting messages")
            data = {"title": page.title(), "messages": []} if raw else page.evaluate(JS_EXTRACT, provider)
            msgs = []
            for m in data["messages"]:
                cleaned, plain = sanitize(m["html"])
                if cleaned:
                    msgs.append((m["role"], cleaned, plain))

            notes, outputs = [], []
            method = "clean" if msgs else "raw"
            first_user = ""
            if msgs:
                from bs4 import BeautifulSoup
                first_user = next((BeautifulSoup(h, "lxml").get_text(" ", strip=True) for r, h, _ in msgs if r == "user"), "")
            title = clean_title(data["title"] or page.title(), provider, first_user)
            stem = slugify(title)

            if msgs:
                note_roles = {r for r, _, _ in msgs}
                if len(note_roles) == 1:
                    notes.append("Only one speaker detected - the site layout may have changed.")
            else:
                notes.append(f"No chat structure recognised for {pname}; captured the full page instead.")

            for i, mode in enumerate(modes):
                base = 70 + int(25 * i / max(1, len(modes)))
                say(base, f"Rendering {mode} layout")
                if method == "clean":
                    conv = Conversation(title, provider, url, msgs)
                    rp = ctx.new_page()
                    rp.set_viewport_size({"width": PAGELESS_WIDTH if mode == "pageless" else 900, "height": 900})
                    rp.set_content(build_html(conv, theme, mode), wait_until="load")
                    try:
                        rp.wait_for_function("() => window.__ready === true", timeout=12000)
                    except PWTimeout:
                        pass
                    target = rp
                else:
                    page.evaluate(JS_RAW_PREP)
                    target = page
                    if mode == "pageless":
                        page.set_viewport_size({"width": 1100, "height": 900})
                    page.emulate_media(media="screen")

                path = unique_path(out_dir, f"{stem}-{mode}")
                say(base + 8, f"Writing {mode} PDF")
                if mode == "pageless":
                    width = PAGELESS_WIDTH if method == "clean" else 1100
                    height = int(target.evaluate("() => Math.ceil(Math.max(document.documentElement.getBoundingClientRect().height, document.body.getBoundingClientRect().height))")) + 2
                    split = height > MAX_PAGE_PX
                    ph = MAX_PAGE_PX if split else height
                    target.add_style_tag(content=f"@page{{size:{width}px {ph}px;margin:0}}")
                    kw = dict(width=f"{width}px", height=f"{ph}px", print_background=True,
                              margin=dict(top="0", right="0", bottom="0", left="0"))
                    if not split:
                        kw["page_ranges"] = "1"
                    else:
                        notes.append("This chat is taller than Chromium's single-page limit, so the pageless PDF "
                                     "continues on extra tall pages.")
                    target.pdf(path=str(path), **kw)
                else:
                    title_esc = htmllib.escape(title[:70])
                    target.pdf(
                        path=str(path), format="A4", print_background=True,
                        margin=dict(top="16mm", bottom="18mm", left="15mm", right="15mm"),
                        display_header_footer=True, header_template="<span></span>",
                        footer_template=('<div style="font:8px sans-serif;width:100%;color:#888;padding:0 15mm;'
                                         'display:flex;justify-content:space-between">'
                                         f'<span>{title_esc}</span><span><span class="pageNumber"></span> / '
                                         '<span class="totalPages"></span></span></div>'))
                if target is not page:
                    target.close()
                outputs.append(Output(mode, path, count_pages(path), path.stat().st_size))

            say(100, "Done")
            return Result(title, provider, len(msgs), method, outputs, notes)
        finally:
            ctx.close()
            browser.close()


# --------------------------------------------------------------------------- #
#  TUI
# --------------------------------------------------------------------------- #
BANNER = r"""
 ██████╗██╗  ██╗ █████╗ ████████╗██████╗ ██████╗ ██████╗ ███████╗
██╔════╝██║  ██║██╔══██╗╚══██╔══╝╚════██╗██╔══██╗██╔══██╗██╔════╝
██║     ███████║███████║   ██║    █████╔╝██████╔╝██║  ██║█████╗  
██║     ██╔══██║██╔══██║   ██║   ██╔═══╝ ██╔═══╝ ██║  ██║██╔══╝  
╚██████╗██║  ██║██║  ██║   ██║   ███████╗██║     ██████╔╝██║     
 ╚═════╝╚═╝  ╚═╝╚═╝  ╚═╝   ╚═╝   ╚══════╝╚═╝     ╚═════╝ ╚═╝     
""".strip("\n").splitlines()

GRADIENT = [(255, 61, 154), (176, 82, 255), (59, 130, 246), (6, 214, 220), (59, 130, 246), (176, 82, 255), (255, 61, 154)]


def _grad(t: float) -> str:
    t %= 1.0
    seg = t * (len(GRADIENT) - 1)
    i = int(seg)
    f = seg - i
    a, b = GRADIENT[i], GRADIENT[min(i + 1, len(GRADIENT) - 1)]
    return "#%02x%02x%02x" % tuple(int(a[k] + (b[k] - a[k]) * f) for k in range(3))


def run_tui(default_out: str, theme: str, headed: bool) -> None:
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
    from textual import on
    from textual.app import App, ComposeResult
    from textual.binding import Binding
    from textual.containers import Horizontal, Vertical, VerticalScroll
    from textual.widgets import Button, Footer, Input, Label, ProgressBar, RichLog, Static, Switch

    class Chat2PDF(App):
        TITLE = "chat2pdf"
        BINDINGS = [
            Binding("f1", "go('pageless')", "Pageless"),
            Binding("f2", "go('paged')", "Paged A4"),
            Binding("ctrl+t", "toggle_theme", "Dark PDF"),
            Binding("ctrl+r", "reset", "Reset"),
            Binding("ctrl+q", "quit", "Quit"),
        ]
        CSS = """
        Screen { background: #0a0a14; align-horizontal: center; }
        #wrap { width: 92; max-width: 100%; height: auto; padding: 0 1; }
        #banner { height: 6; content-align: center middle; width: 100%; margin-top: 1; }
        #tag { text-align: center; width: 100%; color: #a5a5c0; margin-bottom: 1; }
        #chips { text-align: center; width: 100%; margin-bottom: 1; }
        .card { border: round #3b2a6b; padding: 0 2; margin-bottom: 1; height: auto; background: #10101e; }
        .card:focus-within { border: round #ff3d9a; }
        .h { color: #b052ff; text-style: bold; margin-top: 0; }
        Input { background: #0a0a14; border: tall #2a2a48; }
        Input:focus { border: tall #06d6dc; }
        #formats { height: auto; margin-bottom: 0; }
        .fmt { width: 1fr; height: auto; padding: 0 1; }
        .fmt Button { width: 100%; height: 3; text-style: bold; border: none; }
        .fmt Static { color: #8b8ba8; text-align: center; width: 100%; }
        #b-pageless { background: #d6249f; color: white; }
        #b-pageless:hover { background: #ff3d9a; }
        #b-paged { background: #0891b2; color: white; }
        #b-paged:hover { background: #06d6dc; color: #021; }
        #opts { height: 3; margin-bottom: 1; }
        #opts Label { padding: 1 1 0 1; color: #a5a5c0; }
        #opts Switch { background: #0a0a14; }
        #out { width: 1fr; }
        #run { display: none; }
        ProgressBar { width: 100%; padding: 0; }
        Bar > .bar--bar { color: #b052ff; }
        Bar > .bar--complete { color: #06d6dc; }
        #status { color: #e8e8f5; margin: 1 0 0 0; }
        RichLog { height: 7; background: #0a0a14; border: none; color: #8b8ba8; }
        #result { display: none; margin-top: 0; }
        """

        def __init__(self) -> None:
            super().__init__()
            self.shift = 0.0
            self.busy = False
            self.provider = "other"

        # ---------------- layout ----------------
        def compose(self) -> ComposeResult:
            with VerticalScroll(id="wrap"):
                yield Static(id="banner")
                yield Static("Turn any shared AI chat link into a gorgeous PDF  ✦  no copy-paste, no screenshots", id="tag")
                yield Static(id="chips")
                with Vertical(classes="card"):
                    yield Label("① PASTE THE SHARE LINK", classes="h")
                    yield Input(placeholder="https://chatgpt.com/share/…   claude.ai/share/…   g.co/gemini/share/…", id="url")
                with Vertical(classes="card"):
                    yield Label("② PICK YOUR FORMAT", classes="h")
                    with Horizontal(id="formats"):
                        with Vertical(classes="fmt"):
                            yield Button("▤  PAGELESS  · F1", id="b-pageless")
                            yield Static("one endless page · reads like the chat")
                        with Vertical(classes="fmt"):
                            yield Button("▥  WITH PAGES  · F2", id="b-paged")
                            yield Static("A4 pages · page numbers · print-ready")
                with Horizontal(id="opts"):
                    yield Label("Dark PDF")
                    yield Switch(value=(theme == "dark"), id="dark")
                    yield Label("Save to")
                    yield Input(value=default_out, id="out")
                with Vertical(classes="card", id="run"):
                    yield ProgressBar(total=100, show_eta=False, id="bar")
                    yield Static(id="status")
                    yield RichLog(id="log", markup=True, wrap=True)
                yield Static(id="result")
            yield Footer()

        def on_mount(self) -> None:
            self.query_one("#url", Input).focus()
            self.set_interval(1 / 15, self._tick)
            self._chips("other")

        # ---------------- visuals ----------------
        def _tick(self) -> None:
            self.shift += 0.012
            w = max(len(l) for l in BANNER)
            t = Text(justify="center")
            for y, line in enumerate(BANNER):
                for x, ch in enumerate(line):
                    t.append(ch, style=f"bold {_grad(self.shift + x / (w * 1.4) + y * 0.025)}" if ch != " " else "")
                t.append("\n")
            self.query_one("#banner", Static).update(t)

        def _chips(self, active: str) -> None:
            t = Text(justify="center")
            for key, (name, color, _) in PROVIDERS.items():
                if key in ("mistral", "perplexity", "copilot", "kimi", "poe"):
                    continue
                on = key == active
                t.append(f" {name} ", style=f"bold white on {color}" if on else f"{color}")
                t.append("  ")
            t.append(" + anything else ", style="bold black on #06d6dc" if active == "other" else "#06d6dc")
            self.query_one("#chips", Static).update(t)

        @on(Input.Changed, "#url")
        def _detect(self, e: Input.Changed) -> None:
            self.provider = detect_provider(e.value) if e.value.strip() else "other"
            self._chips(self.provider if e.value.strip() else "")

        # ---------------- actions ----------------
        @on(Button.Pressed)
        def _pressed(self, e: Button.Pressed) -> None:
            self.action_go("pageless" if e.button.id == "b-pageless" else "paged")

        @on(Input.Submitted, "#url")
        def _submit(self) -> None:
            self.query_one("#b-pageless", Button).focus()

        def action_toggle_theme(self) -> None:
            sw = self.query_one("#dark", Switch)
            sw.value = not sw.value

        def action_reset(self) -> None:
            if self.busy:
                return
            self.query_one("#run").display = False
            self.query_one("#result").display = False
            self.query_one("#log", RichLog).clear()
            u = self.query_one("#url", Input)
            u.value = ""
            u.focus()

        def action_go(self, mode: str) -> None:
            if self.busy:
                return
            url = self.query_one("#url", Input).value.strip()
            if not url:
                self.notify("Paste a chat link first ✦", severity="warning")
                self.query_one("#url", Input).focus()
                return
            self.busy = True
            self.query_one("#result").display = False
            self.query_one("#run").display = True
            self.call_after_refresh(self.query_one("#run").scroll_visible)
            self.query_one("#log", RichLog).clear()
            self.query_one("#bar", ProgressBar).update(progress=0)
            dark = "dark" if self.query_one("#dark", Switch).value else "light"
            out = self.query_one("#out", Input).value.strip() or "."
            self.run_worker(lambda: self._job(url, mode, dark, out), thread=True, exclusive=True)

        # ---------------- background job ----------------
        def _job(self, url: str, mode: str, dark: str, out: str) -> None:
            try:
                res = convert(url, (mode,), out, dark, headed=headed,
                              progress=lambda p, m: self.call_from_thread(self._progress, p, m))
                self.call_from_thread(self._done, res)
            except ChatPDFError as e:
                self.call_from_thread(self._fail, str(e))
            except Exception as e:  # noqa
                self.call_from_thread(self._fail, f"Unexpected error: {e}")

        def _progress(self, pct: int, msg: str) -> None:
            self.query_one("#bar", ProgressBar).update(progress=pct)
            self.query_one("#status", Static).update(Text.assemble(("◆ ", "#ff3d9a"), (msg, "bold")))
            self.query_one("#log", RichLog).write(f"[#06d6dc]▸[/] {msg}")

        def _fail(self, msg: str) -> None:
            self.busy = False
            self.query_one("#status", Static).update(Text.assemble(("✗ ", "bold red"), (msg, "red")))
            self.query_one("#log", RichLog).write(f"[red]✗ {msg}[/]")

        def _done(self, res: Result) -> None:
            self.busy = False
            self.query_one("#bar", ProgressBar).update(progress=100)
            self.query_one("#status", Static).update(Text.assemble(("✓ ", "bold #06d6dc"), ("PDF ready", "bold")))
            g = Table.grid(padding=(0, 2))
            g.add_column(style="#8b8ba8")
            g.add_column()
            g.add_row("Title", Text(res.title, style="bold"))
            g.add_row("Source", f"{provider_meta(res.provider)[0]} · {res.messages} messages · {res.method} extract")
            for o in res.outputs:
                g.add_row("Saved", Text(f"{o.path}", style="bold #06d6dc"))
                g.add_row("", f"{o.pages} page(s) · {o.size / 1024:.0f} KB · {o.mode}")
            for n in res.notes:
                g.add_row("Note", Text(n, style="yellow"))
            g.add_row("", Text("Ctrl+R → convert another   ·   Ctrl+Q → quit", style="#8b8ba8"))
            box = self.query_one("#result", Static)
            box.update(Panel(g, title="[bold #06d6dc]✓ DONE[/]", border_style="#06d6dc", padding=(1, 2)))
            box.display = True
            self.call_after_refresh(box.scroll_visible)

    Chat2PDF().run()


# --------------------------------------------------------------------------- #
#  CLI
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="chat2pdf", description="Turn a shared AI chat link into a PDF.")
    ap.add_argument("url", nargs="?", help="share link (omit to open the TUI)")
    ap.add_argument("-m", "--mode", choices=["pageless", "paged", "both"], default=None,
                    help="output layout (giving this runs headless, no TUI)")
    ap.add_argument("-o", "--out", default=str(Path.home() / "Downloads") if (Path.home() / "Downloads").is_dir() else ".",
                    help="output folder")
    ap.add_argument("--theme", choices=["light", "dark"], default="light")
    ap.add_argument("--provider", choices=list(PROVIDERS), help="force a provider's extractor (e.g. for self-hosted UIs)")
    ap.add_argument("--raw", action="store_true", help="skip extraction; print the whole page as rendered")
    ap.add_argument("--headed", action="store_true", help="show the browser (to pass a bot check / login)")
    ap.add_argument("-v", "--version", action="version", version=f"chat2pdf {__version__}")
    a = ap.parse_args(argv)

    if a.url and a.mode:
        from rich.console import Console
        from rich.progress import BarColumn, Progress as RP, SpinnerColumn, TextColumn
        con = Console()
        modes = ("pageless", "paged") if a.mode == "both" else (a.mode,)
        try:
            with RP(SpinnerColumn(style="magenta"), TextColumn("{task.description}"), BarColumn(), console=con) as pr:
                t = pr.add_task("starting", total=100)
                res = convert(a.url, modes, a.out, a.theme, a.provider, a.headed, a.raw,
                              lambda p, m: pr.update(t, completed=p, description=m))
        except ChatPDFError as e:
            con.print(f"[red]✗ {e}[/]")
            return 1
        con.print(f"[bold cyan]✓[/] {res.title}  ({res.messages} messages, {res.method} extract)")
        for o in res.outputs:
            con.print(f"  [bold]{o.path}[/]  · {o.pages} page(s) · {o.size // 1024} KB")
        for n in res.notes:
            con.print(f"  [yellow]note:[/] {n}")
        return 0

    try:
        run_tui(a.out, a.theme, a.headed)
    except ImportError:
        print("The TUI needs Textual:  pip install textual rich", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
