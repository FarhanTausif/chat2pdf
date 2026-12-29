# chat2pdf ✦ shared AI chat link → PDF

A modular Python package that turns any shared AI chat link into a high-fidelity PDF.
Supports ChatGPT, Claude, Gemini, Grok, DeepSeek, Qwen, and many others.

## Quick start

1. **Install dependencies** (from the repo root):

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   playwright install chromium
   ```

2. **Convert a shared link** (headless; requires `-m`):

   ```bash
   python chat2pdf.py https://chatgpt.com/share/XXXX -m both
   ```

   Or with the TUI (no `-m` needed):

   ```bash
   python chat2pdf.py
   ```

3. **Find your PDF** in the current directory or `-o` output folder.

## Install

```bash
# From repo root
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

If Chromium fails with missing-library errors:
```bash
sudo .venv/bin/playwright install-deps chromium
```

Or install as a package:
```bash
pip install -e .              # editable
# or: pip install chat2pdf     # from PyPI when published
```

## Run

```bash
# TUI (no `-m` required)
python chat2pdf.py

# Headless CLI
python chat2pdf.py <share-link> -m pageless|paged|both
python chat2pdf.py <share-link> -m both --theme dark -o ~/Desktop
python chat2pdf.py <share-link> -m paged --cover --toc --wide-blocks landscape
```

### Alias for global access

```bash
alias chat2pdf='~/path/to/Chat2pdf/.venv/bin/python ~/path/to/Chat2pdf/chat2pdf.py'
```

## CLI Flags

| Flag | Description |
|------|-------------|
| `-m, --mode` | `pageless`, `paged`, or `both` (required for headless) |
| `--theme` | `light` or `dark` |
| `--cover` | Add cover page (paged mode) |
| `--toc` | Add table of contents (paged mode) |
| `--diagrams` | `auto` (re-render Mermaid), `capture` (site SVG only), `off` (source only) |
| `--wide-blocks` | `scale` (shrink font, default) or `landscape` (own A4 landscape page) |
| `--provider` | Force extractor (e.g., `chatgpt`, `claude`) |
| `--raw` | Full-page visual capture (fallback) |
| `--headed` | Show browser (for bot checks/logins) |
| `--debug-html` | Save intermediate HTML for inspection |
| `-o, --output` | Output directory |

## TUI Keys

`F1` pageless · `F2` paged · `Ctrl+T` dark PDF · `Ctrl+R` reset · `Ctrl+Q` quit

## How It Works

1. **Launch** headless Chromium (Playwright) and navigate to the share link
2. **Scroll** to load all messages, then **extract** with per-provider selectors
3. **Prepare** diagrams: capture site SVG/canvas/images, queue Mermaid for re-render
4. **Sanitize** HTML: keep semantic structure, strip UI chrome/unsafe content
5. **Build** styled HTML with template (KaTeX, Pygments, custom CSS)
6. **Render** PDF: pageless (tall page) or paged (A4, tagged, outlined, footer)
7. **Post-process** with pypdf: metadata, cover/TOC assembly, atomic write

## Diagram Handling

| Source | Strategy |
|--------|----------|
| Site-rendered SVG | Extracted, sanitized, embedded as base64 `<img>` (vector preserved) |
| `<canvas>` / `<img>` | Captured via `toDataURL` / `src`, embedded as base64 |
| Mermaid source (`graph TD…`) | Re-rendered with vendored `mermaid@11` (offline-capable) |
| CSS diagrams / unknown | Screenshot fallback (page-level) + note |

**Never silently drops visuals** — every diagram attempt either succeeds or falls back with a note.

## Providers

Built-in extractors: `chatgpt`, `claude`, `gemini`, `grok`, `deepseek`, `qwen`, `copilot`, `kimi`, `mistral`, `perplexity`, `poe`.

Unknown hosts fall back to generic heuristics. Selectors live in `src/chat2pdf/extract/js/extract.js`.

## Project Structure

```
src/chat2pdf/
├── __main__.py          # Entry point (thin shim)
├── cli.py               # Argument parsing
├── converter.py         # Conversion orchestration
├── models.py            # Data models & options
├── config.py            # Provider & theme config
├── naming.py            # Output filename logic
├── errors.py            # Custom exceptions
├── browser/             # Playwright lifecycle
├── extract/             # DOM extraction (JS + Python)
├── sanitize.py          # HTML cleaning & preservation
├── render/              # PDF rendering pipeline
│   ├── __init__.py      # render_conversation entry
│   ├── document.py      # HTML template build
│   ├── diagrams.py      # Mermaid rendering
│   ├── pageless.py      # Tall-page writer
│   └── paged.py         # A4 writer (tagged/outline)
├── templates/           # HTML/CSS templates
└── assets/mermaid/      # Vendored mermaid@11
```

## Development

```bash
# Install dev deps
pip install -e .[test]

# Lint & format
python -m ruff check src tests chat2pdf.py
python -m ruff format src tests chat2pdf.py

# Tests
python -m pytest tests/unit -q       # fast, no browser
python -m pytest tests/browser -q    # needs Chromium
python -m pytest -q                  # all
```

## Good to Know

- **Provider selectors drift** — sites change markup. Use `--raw` or edit `extract/js/extract.js`.
- **Bot checks / logins** — use `--headed` to solve challenges. Private chats need login.
- **Math** uses KaTeX CDN (needs internet); offline shows TeX source.
- **Long chats** — Chromium caps one PDF page at 200 in; pageless splits with a note.
- **Only convert chats you have the right to export.**

- **Claude fix**: Assistant responses now extracted via `[data-testid="assistant-message"]`
- **ChatGPT fix**: Title uses the real chat name instead of generic "Check out this chat"
- **Deepseek note**: Share pages are virtualized — only ~2 messages exist in the DOM

## License

MIT