from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader, PdfWriter


def count_pages(path: Path) -> int:
    try:
        return len(PdfReader(str(path)).pages)
    except Exception:
        return 0


def finalize_pdf(path: Path, title: str, provider: str, url: str) -> None:
    """Add document metadata while preserving tagged structure and outlines."""
    try:
        writer = PdfWriter(clone_from=str(path))
        writer.add_metadata(
            {
                "/Title": title,
                "/Author": "chat2pdf",
                "/Subject": f"{provider} · {url}",
                "/Keywords": f"chat,{provider},export",
                "/Creator": "chat2pdf",
            }
        )
        tmp = path.with_name(path.name + ".meta.tmp")
        with tmp.open("wb") as fh:
            writer.write(fh)
        tmp.replace(path)
    except Exception:
        # A PDF without metadata is still useful; never fail the conversion for this.
        return
