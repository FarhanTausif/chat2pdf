from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .errors import ChatPDFError
from .models import RenderOptions
from .providers import PROVIDERS


def _default_out() -> str:
    downloads = Path.home() / "Downloads"
    return str(downloads) if downloads.is_dir() else "."


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="chat2pdf", description="Turn a shared AI chat link into a PDF."
    )
    ap.add_argument("url", nargs="?", help="share link (omit to open the TUI)")
    ap.add_argument(
        "-m",
        "--mode",
        choices=["pageless", "paged", "both"],
        default=None,
        help="output layout (giving this runs headless, no TUI)",
    )
    ap.add_argument("-o", "--out", default=_default_out(), help="output folder")
    ap.add_argument("--theme", choices=["light", "dark"], default="light")
    ap.add_argument("--provider", choices=list(PROVIDERS), help="force a provider's extractor")
    ap.add_argument("--raw", action="store_true", help="skip extraction; print the whole page")
    ap.add_argument("--headed", action="store_true", help="show the browser (bot checks/login)")
    ap.add_argument("--style", choices=["compact", "report"], default="compact")
    ap.add_argument("--cover", action="store_true", help="add a cover page to the paged PDF")
    ap.add_argument("--toc", action="store_true", help="add a contents page to the paged PDF")
    ap.add_argument(
        "--diagrams",
        choices=["auto", "capture", "off"],
        default="auto",
        help="diagram handling: auto (capture/re-render), capture (never re-render Mermaid), off",
    )
    ap.add_argument(
        "--wide-blocks",
        choices=["scale", "landscape"],
        default="scale",
        help="fit wide ASCII/code blocks by scaling (default) or landscape pages",
    )
    ap.add_argument("--debug-html", action="store_true", help="save the intermediate HTML")
    ap.add_argument("-v", "--version", action="version", version=f"chat2pdf {__version__}")
    return ap


def _options(a: argparse.Namespace) -> RenderOptions:
    modes = ("pageless", "paged") if a.mode == "both" else (a.mode,)
    return RenderOptions(
        modes=modes,
        out_dir=Path(a.out).expanduser(),
        theme=a.theme,
        style=a.style,
        cover=a.cover or a.style == "report",
        toc=a.toc,
        diagrams=a.diagrams,
        wide_blocks=a.wide_blocks,
        headed=a.headed,
        raw=a.raw,
        provider=a.provider,
        debug_html=a.debug_html,
    )


def main(argv=None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)

    if a.url and not a.mode:
        print(
            "A URL needs -m pageless|paged|both.  Omit the URL to open the TUI.",
            file=sys.stderr,
        )
        return 2

    if a.url and a.mode:
        from rich.console import Console
        from rich.progress import BarColumn, SpinnerColumn, TextColumn
        from rich.progress import Progress as RichProgress

        from .converter import convert

        console = Console()
        try:
            with RichProgress(
                SpinnerColumn(style="magenta"),
                TextColumn("{task.description}"),
                BarColumn(),
                console=console,
            ) as progress:
                task = progress.add_task("starting", total=100)
                result = convert(
                    a.url,
                    _options(a),
                    lambda p, m: progress.update(task, completed=p, description=m),
                )
        except ChatPDFError as exc:
            console.print(f"[red]✗ {exc}[/]")
            return 1
        console.print(
            f"[bold cyan]✓[/] {result.title}  ({result.messages} messages, {result.method} extract)"
        )
        for out in result.outputs:
            console.print(f"  [bold]{out.path}[/]  · {out.pages} page(s) · {out.size // 1024} KB")
        for note in result.notes:
            console.print(f"  [yellow]note:[/] {note}")
        return 0

    try:
        from .tui import run_tui

        run_tui(a.out, a.theme, a.headed)
    except ImportError:
        print("The TUI needs Textual:  pip install textual rich", file=sys.stderr)
        return 1
    return 0
