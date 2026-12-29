from __future__ import annotations

import re

from .config import (
    CHALLENGE_WAIT_MS,
    CHAT_WAIT_MS,
    FALLBACK_WAIT_MS,
    NAV_TIMEOUT_MS,
    NETWORK_IDLE_TIMEOUT_MS,
    RAW_PAGELESS_WIDTH,
    RENDER_VIEWPORT_HEIGHT,
    USER_AGENT,
    VIEWPORT,
)
from .errors import ChatPDFError
from .extract import COUNT_JS, RAW_PREP_JS, SCROLL_JS


def _challenged(title: str) -> bool:
    return bool(
        re.search(
            r"just a moment|attention required|verify you are human|security check",
            title or "",
            re.I,
        )
    )


class BrowserSession:
    """Owns the Playwright browser and its context for one conversion."""

    def __init__(self, headed: bool = False) -> None:
        self.headed = headed
        self._pw = None
        self.browser = None
        self.context = None
        self.page = None

    def __enter__(self) -> BrowserSession:
        try:
            from playwright.sync_api import Error as PWError
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise ChatPDFError(
                "Playwright is missing.  Run: pip install playwright && playwright install chromium"
            ) from exc

        self._pw = sync_playwright().start()
        try:
            self.browser = self._pw.chromium.launch(
                headless=not self.headed,
                args=["--disable-blink-features=AutomationControlled"],
            )
        except PWError as exc:
            self._pw.stop()
            self._pw = None
            text = str(exc)
            if "Executable doesn't exist" in text:
                raise ChatPDFError(
                    "Chromium is not installed.  Run: playwright install chromium"
                ) from exc
            raise ChatPDFError(f"Could not start the browser: {text.splitlines()[0]}") from exc

        self.context = self.browser.new_context(
            viewport=VIEWPORT,
            locale="en-US",
            device_scale_factor=2,
            user_agent=USER_AGENT,
        )
        self.page = self.context.new_page()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if self.context is not None:
                self.context.close()
        finally:
            try:
                if self.browser is not None:
                    self.browser.close()
            finally:
                if self._pw is not None:
                    self._pw.stop()

    def open(self, url: str, provider: str, raw: bool = False) -> None:
        from playwright.sync_api import Error as PWError
        from playwright.sync_api import TimeoutError as PWTimeout

        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
        except PWTimeout as exc:
            raise ChatPDFError(
                "The page took too long to load. Check the link / your connection."
            ) from exc
        except PWError as exc:
            raise ChatPDFError(f"Could not open the link: {str(exc).splitlines()[0]}") from exc

        if _challenged(self.page.title()):
            if self.headed:
                try:
                    self.page.wait_for_function(
                        "() => !/just a moment|attention required|verify you are human/i.test(document.title)",
                        timeout=CHALLENGE_WAIT_MS,
                    )
                except PWTimeout as exc:
                    raise ChatPDFError("The bot check was not completed in time.") from exc
            else:
                raise ChatPDFError(
                    "The site served a bot check. Retry with --headed (or toggle 'Visible browser') "
                    "and solve it once."
                )

        try:
            self.page.wait_for_load_state("networkidle", timeout=NETWORK_IDLE_TIMEOUT_MS)
        except PWTimeout:
            pass

        if not raw:
            try:
                self.page.wait_for_function(
                    f"() => ({COUNT_JS})('{provider}') > 0",
                    timeout=CHAT_WAIT_MS if provider != "other" else FALLBACK_WAIT_MS,
                )
            except PWTimeout:
                pass

    def scroll(self) -> None:
        from playwright.sync_api import Error as PWError

        try:
            self.page.evaluate(SCROLL_JS)
        except PWError:
            pass

    def prepare_raw(self) -> None:
        from playwright.sync_api import Error as PWError

        try:
            self.page.evaluate(RAW_PREP_JS)
        except PWError:
            pass

    def new_render_page(self, width: int, mode: str):
        page = self.context.new_page()
        page.set_viewport_size(
            {"width": width if mode == "pageless" else 900, "height": RENDER_VIEWPORT_HEIGHT}
        )
        return page

    def set_raw_pageless(self) -> None:
        self.page.set_viewport_size({"width": RAW_PAGELESS_WIDTH, "height": RENDER_VIEWPORT_HEIGHT})
