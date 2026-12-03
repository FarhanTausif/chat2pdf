from __future__ import annotations

from pathlib import Path

from ..config import PAGELESS_WIDTH, RAW_PAGELESS_WIDTH
from ..models import Conversation, Output, RenderOptions
from ..naming import unique_path
from .diagrams import has_mermaid_sources, render_mermaid
from .document import build_html
from .paged import write_paged
from .pageless import write_pageless
from .postprocess import count_pages, finalize_pdf


def _finish(path: Path, mode: str, title: str, provider: str, url: str) -> Output:
    finalize_pdf(path, title, provider, url)
    return Output(mode, path, count_pages(path), path.stat().st_size)


def render_conversation(
    conv: Conversation,
    options: RenderOptions,
    browser,
    stem: str,
    notes: list[str],
) -> list[Output]:
    outputs: list[Output] = []
    out_dir = Path(options.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    for mode in options.modes:
        width = PAGELESS_WIDTH if mode == "pageless" else 900
        page = browser.new_render_page(width, mode)
        try:
            html = build_html(conv, options.theme, mode, options)
            if options.debug_html:
                (out_dir / f"{stem}-{mode}.html").write_text(html, encoding="utf-8")

            page.set_content(html, wait_until="load")
            if has_mermaid_sources(conv):
                if options.diagrams != "auto":
                    notes.append(
                        "Mermaid source is shown because diagram re-rendering is disabled."
                    )
                else:
                    result = render_mermaid(page, options.theme)
                    if result.get("missing"):
                        notes.append(
                            "Mermaid source is shown because the Mermaid asset is not installed."
                        )
                    elif result.get("failed"):
                        notes.append(
                            f"{result['failed']} Mermaid diagram(s) could not be rendered; source shown."
                        )
            try:
                page.wait_for_function("() => window.__ready === true", timeout=12000)
            except Exception:
                pass
            try:
                page.evaluate("() => { try { window.__c2pFit(); } catch (e) {} }")
            except Exception:
                pass

            path = unique_path(out_dir, f"{stem}-{mode}")
            if mode == "pageless":
                notes.extend(write_pageless(page, path, width))
            else:
                write_paged(page, path, conv.title, cover=options.cover)
            outputs.append(_finish(path, mode, conv.title, conv.provider, conv.url))
        finally:
            page.close()
    return outputs


def render_raw(
    options: RenderOptions,
    browser,
    stem: str,
    title: str,
    provider: str,
    url: str,
    notes: list[str],
) -> list[Output]:
    outputs: list[Output] = []
    out_dir = Path(options.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    browser.prepare_raw()

    for mode in options.modes:
        if mode == "pageless":
            browser.set_raw_pageless()
        browser.page.emulate_media(media="screen")
        path = unique_path(out_dir, f"{stem}-{mode}")
        if mode == "pageless":
            notes.extend(write_pageless(browser.page, path, RAW_PAGELESS_WIDTH))
        else:
            write_paged(browser.page, path, title)
        outputs.append(_finish(path, mode, title, provider, url))
    return outputs
