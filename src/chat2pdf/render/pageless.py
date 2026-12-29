from __future__ import annotations

from pathlib import Path

from ..config import MAX_PAGE_PX


def write_pageless(page, path: Path, width: int) -> list[str]:
    notes: list[str] = []
    height = (
        int(
            page.evaluate(
                "() => Math.ceil(Math.max(document.documentElement.getBoundingClientRect().height,"
                " document.body.getBoundingClientRect().height))"
            )
        )
        + 2
    )
    split = height > MAX_PAGE_PX
    page_height = MAX_PAGE_PX if split else height
    page.add_style_tag(content=f"@page{{size:{width}px {page_height}px;margin:0}}")
    kwargs = dict(
        width=f"{width}px",
        height=f"{page_height}px",
        print_background=True,
        margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
    )
    if not split:
        kwargs["page_ranges"] = "1"
    else:
        notes.append(
            "This chat is taller than Chromium's single-page limit, so the pageless PDF "
            "continues on extra tall pages."
        )
    tmp = path.with_name(path.name + ".tmp")
    page.pdf(path=str(tmp), **kwargs)
    tmp.replace(path)
    return notes
