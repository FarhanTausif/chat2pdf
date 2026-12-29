from __future__ import annotations

from dataclasses import dataclass, field
from importlib.resources import files

from ..models import Message
from ..providers import build_provider_spec_js
from ..sanitize import sanitize


def _js(name: str) -> str:
    return files("chat2pdf.extract.js").joinpath(name).read_text(encoding="utf-8")


EXTRACT_JS = _js("extract.js").replace("/*__PROVIDER_SPEC__*/", build_provider_spec_js())
COUNT_JS = (
    "(p) => { try { return ("
    + EXTRACT_JS.strip()
    + ")(p).messages.length; } catch (e) { return 0; } }"
)
PREPARE_JS = _js("prepare.js")
RAW_PREP_JS = _js("raw_prep.js")
SCROLL_JS = _js("scroll.js")


@dataclass
class Extraction:
    title: str
    messages: list[Message] = field(default_factory=list)
    method: str = "clean"  # "clean" | "raw"
    notes: list[str] = field(default_factory=list)


def extract(page, provider: str, raw: bool = False) -> Extraction:
    """Prepare the live page, then extract and sanitize each message."""
    if raw:
        return Extraction(title=page.title(), messages=[], method="raw")

    notes: list[str] = []
    try:
        prep_notes = page.evaluate(PREPARE_JS)
        if isinstance(prep_notes, list):
            notes.extend(str(n) for n in prep_notes)
    except Exception:
        notes.append("Some rich content could not be prepared.")

    data = page.evaluate(EXTRACT_JS, provider)
    title = str(data.get("title") or page.title() or "")
    notes.extend(str(n) for n in data.get("notes") or [])

    messages: list[Message] = []
    for i, item in enumerate(data.get("messages") or []):
        result = sanitize(
            str(item.get("html") or ""),
            prefix=f"m{i}-",
            base_url=page.url,
        )
        notes.extend(result.notes)
        if result.html:
            messages.append(
                Message(str(item.get("role") or "assistant"), result.html, result.plain)
            )
        else:
            notes.append("An empty message was skipped after sanitizing.")

    roles = {m.role for m in messages}
    if messages and len(roles) == 1:
        notes.append("Only one speaker detected - the site layout may have changed.")
    if not messages:
        notes.append("No chat structure recognised; captured the full page instead.")

    return Extraction(
        title=title,
        messages=messages,
        method="clean" if messages else "raw",
        notes=notes,
    )
