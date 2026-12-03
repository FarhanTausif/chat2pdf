from __future__ import annotations

import html as htmllib
from pathlib import Path

from pypdf import PdfReader, PdfWriter


def _footer(title: str) -> str:
    title_esc = htmllib.escape(title[:70])
    return (
        '<div style="font:8px sans-serif;width:100%;color:#888;padding:0 15mm;'
        'display:flex;justify-content:space-between">'
        f'<span>{title_esc}</span><span><span class="pageNumber"></span> / '
        '<span class="totalPages"></span></span></div>'
    )


def _write_cover_sheet(page, path: Path) -> None:
    """Print just the cover, without the page footer."""
    page.pdf(
        path=str(path),
        format="A4",
        print_background=True,
        prefer_css_page_size=True,
        page_ranges="1",
    )


def _merge_cover(content: Path, cover: Path, path: Path) -> None:
    """Put the footer-free cover in front while keeping tags and the outline."""
    writer = PdfWriter(clone_from=str(content))
    writer.insert_page(PdfReader(str(cover)).pages[0], 0)
    writer.remove_page(1)  # the cover copy that carried the footer
    tmp = path.with_name(path.name + ".merged.tmp")
    with tmp.open("wb") as fh:
        writer.write(fh)
    tmp.replace(path)


def write_paged(page, path: Path, title: str, cover: bool = False) -> None:
    footer = _footer(title)
    tmp = path.with_name(path.name + ".tmp")
    page.pdf(
        path=str(tmp),
        format="A4",
        print_background=True,
        prefer_css_page_size=True,
        tagged=True,
        outline=True,
        margin={"top": "16mm", "bottom": "18mm", "left": "15mm", "right": "15mm"},
        display_header_footer=True,
        header_template="<span></span>",
        footer_template=footer,
    )

    if not cover:
        tmp.replace(path)
        return

    cover_tmp = path.with_name(path.name + ".cover.tmp")
    try:
        _write_cover_sheet(page, cover_tmp)
        _merge_cover(tmp, cover_tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
        cover_tmp.unlink(missing_ok=True)
