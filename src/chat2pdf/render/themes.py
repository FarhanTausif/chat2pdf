from __future__ import annotations

THEMES = {
    "light": {
        "BG": "#ffffff",
        "FG": "#1b1b24",
        "MUTED": "#6b6b7b",
        "CARD": "#f5f4fb",
        "BORDER": "#e4e2f0",
        "CODE": "#f6f7fb",
        "CODEFG": "#1b1b24",
    },
    "dark": {
        "BG": "#0e0e16",
        "FG": "#e8e8f0",
        "MUTED": "#9a9ab0",
        "CARD": "#1a1a28",
        "BORDER": "#2a2a3e",
        "CODE": "#12121c",
        "CODEFG": "#e8e8f0",
    },
}


def pygments_css(theme: str) -> str:
    try:
        from pygments.formatters import HtmlFormatter

        return HtmlFormatter(style="monokai" if theme == "dark" else "default").get_style_defs(
            ".hl"
        )
    except Exception:
        return ""
