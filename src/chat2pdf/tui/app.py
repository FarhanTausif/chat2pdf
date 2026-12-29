from __future__ import annotations

from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Footer, Input, Label, ProgressBar, RichLog, Static, Switch

from ..converter import convert
from ..models import RenderOptions, Result
from ..providers import PROVIDERS, detect_provider, provider_meta
from .banner import BANNER, grad


class Chat2PDFApp(App):
    TITLE = "chat2pdf"
    CSS_PATH = "styles.tcss"
    BINDINGS = [
        Binding("f1", "go('pageless')", "Pageless"),
        Binding("f2", "go('paged')", "Paged A4"),
        Binding("ctrl+t", "toggle_theme", "Dark PDF"),
        Binding("ctrl+r", "reset", "Reset"),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    def __init__(self, default_out: str, theme: str, headed: bool) -> None:
        super().__init__()
        self.default_out = default_out
        self.default_theme = theme
        self.headed = headed
        self.shift = 0.0
        self.busy = False
        self.provider = "other"

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="wrap"):
            yield Static(id="banner")
            yield Static(
                "Turn any shared AI chat link into a gorgeous PDF  ✦  no copy-paste, no screenshots",
                id="tag",
            )
            yield Static(id="chips")
            with Vertical(classes="card"):
                yield Label("① PASTE THE SHARE LINK", classes="h")
                yield Input(
                    placeholder="https://chatgpt.com/share/…   claude.ai/share/…   g.co/gemini/share/…",
                    id="url",
                )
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
                yield Switch(value=(self.default_theme == "dark"), id="dark")
                yield Label("Save to")
                yield Input(value=self.default_out, id="out")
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

    def _tick(self) -> None:
        self.shift += 0.012
        w = max(len(line) for line in BANNER)
        text = Text(justify="center")
        for y, line in enumerate(BANNER):
            for x, ch in enumerate(line):
                text.append(
                    ch,
                    style=f"bold {grad(self.shift + x / (w * 1.4) + y * 0.025)}"
                    if ch != " "
                    else "",
                )
            text.append("\n")
        self.query_one("#banner", Static).update(text)

    def _chips(self, active: str) -> None:
        text = Text(justify="center")
        for key, provider in PROVIDERS.items():
            if not provider.tui_chip:
                continue
            on = key == active
            style = f"bold white on {provider.color}" if on else provider.color
            text.append(f" {provider.name} ", style=style)
            text.append("  ")
        text.append(
            " + anything else ",
            style="bold black on #06d6dc" if active == "other" else "#06d6dc",
        )
        self.query_one("#chips", Static).update(text)

    @on(Input.Changed, "#url")
    def _detect(self, event: Input.Changed) -> None:
        self.provider = detect_provider(event.value) if event.value.strip() else "other"
        self._chips(self.provider if event.value.strip() else "")

    @on(Button.Pressed)
    def _pressed(self, event: Button.Pressed) -> None:
        self.action_go("pageless" if event.button.id == "b-pageless" else "paged")

    @on(Input.Submitted, "#url")
    def _submit(self) -> None:
        self.query_one("#b-pageless", Button).focus()

    def action_toggle_theme(self) -> None:
        switch = self.query_one("#dark", Switch)
        switch.value = not switch.value

    def action_reset(self) -> None:
        if self.busy:
            return
        self.query_one("#run").display = False
        self.query_one("#result").display = False
        self.query_one("#log", RichLog).clear()
        url = self.query_one("#url", Input)
        url.value = ""
        url.focus()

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

    def _job(self, url: str, mode: str, dark: str, out: str) -> None:
        try:
            options = RenderOptions(
                modes=(mode,),
                out_dir=out,
                theme=dark,  # type: ignore[arg-type]
                headed=self.headed,
            )
            result = convert(
                url,
                options,
                progress=lambda p, m: self.call_from_thread(self._progress, p, m),
            )
            self.call_from_thread(self._done, result)
        except Exception as exc:  # noqa: BLE001 - surfaced in the TUI
            self.call_from_thread(self._fail, str(exc))

    def _progress(self, pct: int, msg: str) -> None:
        self.query_one("#bar", ProgressBar).update(progress=pct)
        self.query_one("#status", Static).update(Text.assemble(("◆ ", "#ff3d9a"), (msg, "bold")))
        self.query_one("#log", RichLog).write(f"[#06d6dc]▸[/] {msg}")

    def _fail(self, msg: str) -> None:
        self.busy = False
        self.query_one("#status", Static).update(Text.assemble(("✗ ", "bold red"), (msg, "red")))
        self.query_one("#log", RichLog).write(f"[red]✗ {msg}[/]")

    def _done(self, result: Result) -> None:
        self.busy = False
        self.query_one("#bar", ProgressBar).update(progress=100)
        self.query_one("#status", Static).update(
            Text.assemble(("✓ ", "bold #06d6dc"), ("PDF ready", "bold"))
        )
        grid = Table.grid(padding=(0, 2))
        grid.add_column(style="#8b8ba8")
        grid.add_column()
        grid.add_row("Title", Text(result.title, style="bold"))
        grid.add_row(
            "Source",
            f"{provider_meta(result.provider)[0]} · {result.messages} messages · {result.method} extract",
        )
        for out in result.outputs:
            grid.add_row("Saved", Text(f"{out.path}", style="bold #06d6dc"))
            grid.add_row("", f"{out.pages} page(s) · {out.size / 1024:.0f} KB · {out.mode}")
        for note in result.notes:
            grid.add_row("Note", Text(note, style="yellow"))
        grid.add_row("", Text("Ctrl+R → convert another   ·   Ctrl+Q → quit", style="#8b8ba8"))
        box = self.query_one("#result", Static)
        box.update(
            Panel(grid, title="[bold #06d6dc]✓ DONE[/]", border_style="#06d6dc", padding=(1, 2))
        )
        box.display = True
        self.call_after_refresh(box.scroll_visible)


def run_tui(default_out: str, theme: str, headed: bool) -> None:
    Chat2PDFApp(default_out, theme, headed).run()
