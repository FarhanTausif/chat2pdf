from __future__ import annotations

import base64
import html as htmllib
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .config import MAX_SVG_BYTES

DROP_TAGS = {
    "script",
    "style",
    "iframe",
    "object",
    "embed",
    "form",
    "input",
    "textarea",
    "select",
    "button",
    "nav",
    "video",
    "audio",
    "noscript",
}

# Attributes that carry meaning in exported chat content.
KEEP_ATTRS = {
    "href",
    "src",
    "alt",
    "title",
    "colspan",
    "rowspan",
    "start",
    "id",
    "dir",
    "lang",
    "width",
    "height",
    "align",
    "open",
    "data-lang",
    "data-c2p-mermaid-source",
    "data-c2p-mermaid",
    "data-c2p-canvas",
    "data-c2p-visual",
}

SAFE_STYLE_PROPS = {
    "text-align",
    "vertical-align",
    "white-space",
    "font-weight",
    "font-style",
    "text-decoration",
    "list-style-type",
    "caption-side",
    "border-collapse",
    "width",
    "height",
    "max-width",
    "max-height",
}

_SVG_RE = re.compile(r"<svg\b.*?</svg>", re.I | re.S)
_SCRIPT_RE = re.compile(r"<\s*script\b.*?<\s*/\s*script\s*>", re.I | re.S)
_EVENT_RE = re.compile(r"\son[a-z]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)
_HREF_RE = re.compile(r"\s(href|xlink:href)\s*=\s*([\"'])(.*?)\2", re.I | re.S)
_STYLE_URL_RE = re.compile(r"url\(\s*(['\"]?)(?!#|data:)[^)]*\)", re.I)
_DANGEROUS_CSS_RE = re.compile(r"@import|expression\s*\(|javascript:", re.I)
_SIZE_VALUE_RE = re.compile(r"^\d+(?:\.\d+)?(?:px|pt|em|rem|%|mm|cm|in)?$", re.I)


@dataclass
class Sanitized:
    html: str
    plain: bool
    notes: list[str] = field(default_factory=list)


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


def _safe_style(css: str) -> str:
    out: list[str] = []
    for decl in css.split(";"):
        if ":" not in decl:
            continue
        prop, value = decl.split(":", 1)
        prop = prop.strip().lower()
        value = value.strip()
        if prop not in SAFE_STYLE_PROPS or not value:
            continue
        if _DANGEROUS_CSS_RE.search(value):
            continue
        if prop in {"width", "height", "max-width", "max-height"} and not _SIZE_VALUE_RE.match(
            value
        ):
            continue
        out.append(f"{prop}:{value}")
    return ";".join(out)


def _sanitize_svg(svg: str, notes: list[str]) -> str:
    if len(svg.encode()) > MAX_SVG_BYTES:
        notes.append("A very large SVG diagram was skipped.")
        return ""
    s = _SCRIPT_RE.sub("", svg)
    s = _EVENT_RE.sub("", s)

    def clean_href(match: re.Match[str]) -> str:
        value = match.group(3).strip()
        if value.startswith("#") or value.startswith("data:image/"):
            return match.group(0)
        return ""

    s = _HREF_RE.sub(clean_href, s)
    s = _DANGEROUS_CSS_RE.sub("", s)
    s = _STYLE_URL_RE.sub("none", s)
    if "xmlns=" not in s[:2000]:
        s = re.sub(r"<svg\b", '<svg xmlns="http://www.w3.org/2000/svg"', s, count=1, flags=re.I)

    alt_match = re.search(r"<title[^>]*>(.*?)</title>", s, re.I | re.S)
    alt = re.sub(r"<[^>]+>", "", alt_match.group(1)).strip() if alt_match else "Diagram"
    b64 = base64.b64encode(s.encode("utf-8")).decode("ascii")
    return (
        f'<img class="diagram" alt="{htmllib.escape(alt)}" src="data:image/svg+xml;base64,{b64}">'
    )


def _extract_svgs(fragment: str, notes: list[str]) -> tuple[str, dict[str, str]]:
    replacements: dict[str, str] = {}

    def repl(match: re.Match[str]) -> str:
        token = f"C2PSVGASSET{len(replacements)}TOKEN"
        img = _sanitize_svg(match.group(0), notes)
        replacements[token] = img
        return token

    return _SVG_RE.sub(repl, fragment), replacements


def _language(pre, code) -> str:
    for el in (code, pre):
        if not el:
            continue
        for cls in el.get("class") or []:
            if cls.startswith("language-"):
                return cls[9:]
            if cls.startswith("lang-"):
                return cls[5:]
        lang = el.get("data-lang")
        if lang:
            return str(lang)
    # Claude renders the language label as a sibling of <pre>.
    if code is not None:
        for sib in list(pre.previous_siblings):
            if getattr(sib, "name", None) and not sib.find("pre"):
                label = sib.get_text(strip=True).lower()
                if re.fullmatch(r"[a-z0-9+#.\-]{1,20}", label):
                    return label
    return ""


def _replace_code_blocks(root, soup: BeautifulSoup, notes: list[str]) -> None:
    for pre in list(root.find_all("pre")):
        for br in pre.find_all("br"):
            br.replace_with("\n")
        code = pre.find("code")
        text = (code or pre).get_text()
        lang = _language(pre, code)
        is_mermaid = pre.get("data-c2p-mermaid-source") is not None or lang.lower() == "mermaid"
        if is_mermaid:
            source = str(pre.get("data-c2p-mermaid") or text)
            new = soup.new_tag("pre")
            new["class"] = "hl mermaid-source"
            new["data-lang"] = "mermaid"
            new["data-c2p-mermaid-source"] = "1"
            new["data-c2p-mermaid"] = source
            c = soup.new_tag("code")
            c.string = source
            new.append(c)
            pre.replace_with(new)
            continue

        highlighted = _highlight(text.rstrip("\n"), lang)
        lang_attr = f' data-lang="{htmllib.escape(lang)}"' if lang else ""
        new_soup = BeautifulSoup(
            f'<pre class="hl"{lang_attr}><code>{highlighted}</code></pre>', "html.parser"
        )
        new = new_soup.find("pre")
        if new is not None:
            pre.replace_with(new)


def _prefix_and_clean_attrs(
    root,
    soup: BeautifulSoup,
    prefix: str,
    base_url: str | None,
    notes: list[str],
) -> None:
    ids = {
        str(tag.get("id"))
        for tag in root.find_all(True)
        if tag.get("id") and str(tag.get("id")).strip()
    }
    id_map = {}
    for raw in ids:
        safe = re.sub(r"[^\w\-:.]", "-", raw)
        id_map[raw] = f"{prefix}{safe}"

    for tag in root.find_all(True):
        if tag.name in {"script", "style"}:
            tag.decompose()
            continue
        if tag.name == "canvas":
            notes.append("A canvas could not be captured and was omitted.")
            tag.decompose()
            continue
        if tag.name == "svg":
            # Should already be replaced, but never let raw SVG through.
            tag.decompose()
            continue

        keep: dict[str, object] = {}
        for key, value in list(tag.attrs.items()):
            lk = key.lower()
            if lk.startswith("on") or lk in {"srcdoc", "formaction"}:
                continue
            if lk == "style":
                safe = _safe_style(str(value))
                if safe:
                    keep["style"] = safe
                continue
            if lk == "class":
                classes = [
                    c
                    for c in (value if isinstance(value, list) else str(value).split())
                    if c in {"hl", "tex", "diagram", "mermaid-source", "c2p-missing"}
                ]
                if classes:
                    keep["class"] = " ".join(classes)
                continue
            if lk == "id":
                safe = re.sub(r"[^\w\-:.]", "-", str(value))
                keep["id"] = f"{prefix}{safe}"
                continue
            if lk == "href":
                href = str(value).strip()
                if href.startswith("#"):
                    target = href[1:]
                    keep["href"] = "#" + id_map.get(target, target)
                elif href.startswith(("http://", "https://", "mailto:")):
                    keep["href"] = href
                elif base_url and not re.match(r"^[a-z][a-z0-9+.-]*:", href, re.I):
                    keep["href"] = urljoin(base_url, href)
                continue
            if lk == "src":
                src = str(value).strip()
                if src.startswith("data:image/"):
                    keep["src"] = src
                elif src.startswith(("http://", "https://")) or (
                    base_url and not src.startswith(("blob:", "javascript:"))
                ):
                    keep["src"] = urljoin(base_url, src) if base_url else src
                continue
            if lk in KEEP_ATTRS:
                keep[key] = value

        tag.attrs = keep
        if tag.name == "img" and "src" not in keep:
            tag.decompose()
            continue
        if tag.name == "details":
            tag["open"] = ""


def sanitize(fragment: str, prefix: str = "", base_url: str | None = None) -> Sanitized:
    """Strip unsafe/UI markup while preserving the answer's content and structure."""
    notes: list[str] = []
    filtered, svg_map = _extract_svgs(fragment, notes)
    soup = BeautifulSoup(filtered, "lxml")
    root = soup.body or soup

    # Keep task-list state before form controls are removed.
    for box in list(root.find_all("input")):
        if str(box.get("type", "")).lower() == "checkbox":
            glyph = "☑" if box.has_attr("checked") else "☐"
            box.replace_with(soup.new_string(glyph))
        else:
            box.decompose()

    for tag in list(root.find_all(DROP_TAGS)):
        tag.decompose()

    _replace_code_blocks(root, soup, notes)
    _prefix_and_clean_attrs(root, soup, prefix, base_url, notes)

    plain = (
        root.find(
            ["p", "div", "ul", "ol", "pre", "table", "h1", "h2", "h3", "blockquote", "figure"]
        )
        is None
    )
    html = root.decode_contents().strip()
    for token, img in svg_map.items():
        html = html.replace(token, img)
    return Sanitized(html, plain, notes)
