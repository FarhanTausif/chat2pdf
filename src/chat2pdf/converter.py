from __future__ import annotations

import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .browser import BrowserSession
from .errors import ChatPDFError
from .extract import extract
from .models import Conversation, Progress, RenderOptions, Result
from .naming import clean_title, slugify
from .providers import detect_provider
from .render import render_conversation, render_raw


def _validate(url: str) -> str:
    if "//" not in url:
        url = "https://" + url
    if not re.match(r"https?://[^\s]+\.[^\s]+|https?://localhost|https?://127\.", url):
        raise ChatPDFError("That doesn't look like a valid link.")
    return url


def _first_user_text(messages) -> str:
    for message in messages:
        if message.role == "user":
            return BeautifulSoup(message.html, "lxml").get_text(" ", strip=True)
    return ""


def convert(
    url: str,
    options: RenderOptions | None = None,
    progress: Progress | None = None,
) -> Result:
    """Fetch `url`, extract the conversation, and write the requested PDFs."""
    options = options or RenderOptions()
    say: Progress = progress or (lambda p, m: None)
    url = _validate(url)
    provider = options.provider or detect_provider(url)
    host = (urlparse(url).hostname or "").lower()
    if provider not in {"other"} and not host:
        raise ChatPDFError("That link has no host name.")

    say(5, "Launching headless Chromium" if not options.headed else "Launching Chromium")
    with BrowserSession(headed=options.headed) as browser:
        browser.open(url, provider, raw=options.raw)
        if not options.raw:
            say(48, "Scrolling to load everything")
            browser.scroll()

        say(62, "Extracting messages")
        data = extract(browser.page, provider, raw=options.raw)
        notes = list(data.notes)
        method = data.method

        first_user = _first_user_text(data.messages)
        title = clean_title(data.title or browser.page.title(), provider, first_user)
        stem = slugify(title)

        say(70, "Rendering PDF")
        if method == "clean":
            conv = Conversation(title, provider, url, data.messages)
            outputs = render_conversation(conv, options, browser, stem, notes)
        else:
            if not options.raw:
                notes.append("No chat structure recognised; captured the full page instead.")
            outputs = render_raw(options, browser, stem, title, provider, url, notes)

        say(100, "Done")
        return Result(title, provider, len(data.messages), method, outputs, notes)
