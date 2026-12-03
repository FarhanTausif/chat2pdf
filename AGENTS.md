# AGENTS.md

Modular Python package (`src/chat2pdf/`, ~20 modules): renders shared AI-chat links to
high-fidelity PDF (pageless or A4 paged). TUI via Textual; CLI via argparse.
Test suite: 19 unit + 4 browser tests. Lint: ruff. CI: GitHub Actions.

## Setup & run

```bash
source .venv/bin/activate          # .venv exists and is gitignored
pip install -r requirements.txt
playwright install chromium        # required; PDF generation fails without it
```

```bash
python chat2pdf.py                                  # TUI
python chat2pdf.py <link> -m pageless|paged|both    # headless; -o FOLDER, --theme dark
python chat2pdf.py -v
```

Gotcha: a URL **without** `-m` errors with a clear message. Headless requires both URL and `-m`.
Run from repo root (not `~/Downloads/Chat2pdf`).

## Architecture (`src/chat2pdf/`)

```
converter.py          # Conversion orchestration (pipeline entry)
cli.py                # argparse + TUI launch
models.py             # Data classes: Conversation, Message, RenderOptions, Result
config.py             # PROVIDERS, THEMES, provider_meta()
naming.py             # unique_path(), slugify()
errors.py             # Custom exceptions
browser/
  __init__.py         # BrowserContextManager, launch/close
  context.py          # Page setup, scroll, wait helpers
extract/
  __init__.py         # extract_conversation() entry
  js/
    extract.js        # Provider selectors, deep clone + shadow DOM
    prepare.js        # Canvas/image/lazy/shadow/diagram prep
    scroll.js         # Auto-scroll to bottom
    raw_prep.js       # Raw mode flattening
sanitize.py           # HTML cleaning: SVG base64, IDs, details, task-lists, tables, mermaid
render/
  __init__.py         # render_conversation() entry, Mermaid hook, debug HTML
  document.py         # build_html() template, cover/TOC, KaTeX, fit script
  diagrams.py         # Mermaid asset lookup, render JS (vendored mermaid@11)
  pageless.py         # write_pageless() tall-page PDF
  paged.py            # write_paged() A4 PDF (tagged, outline, footer)
templates/
  document.html       # Main HTML template
  screen.css          # Base/diagram/ASCII styles
  print.css           # Paged/cover/TOC/landscape styles
assets/mermaid/
  mermaid.min.js      # Vendored mermaid@11 (~3.5 MB)
```

Pipeline: `launch` → `goto` → `scroll` → `prepare` → `extract` → `sanitize` → `build_html` →
`render` (pageless/paged) → `postprocess` (pypdf metadata/outline) → `atomic write`.

- `PROVIDERS` in `config.py` drives `detect_provider()` and brand colors.
- No chat structure found → `method="raw"`, `raw_prep.js` flattens whole page.
- `convert()` is blocking; TUI runs it via `run_worker(thread=True)` + `call_from_thread`.
- Pageless capped at `MAX_PAGE_PX = 19000`; taller chats split with note in `Result.notes`.
- Math: KaTeX CDN, waits on `window.__ready` (9s fallback) — needs network.

## When adding/changing a provider

Update all three, or the provider is half-wired:
1. `PROVIDERS` in `config.py` (name, color, host suffixes).
2. `extract/js/extract.js` `spec` object (per-site selectors).
3. `_chips()` in `cli.py` — secondary providers (`mistral`, `perplexity`, `copilot`, `kimi`, `poe`)
   excluded from TUI chip row; adjust if promoting to TUI.

Also check `sanitize.py`'s provider-name stripping regex in `clean_title()`.

## Verification

```bash
python -m ruff check src tests chat2pdf.py          # lint
python -m ruff format --check src tests chat2pdf.py # format check
python -m pytest tests/unit -q                       # unit tests (no browser)
python -m pytest tests/browser -q                    # browser tests (needs Chromium)
python -m pytest -q                                  # all tests
python chat2pdf.py <link> -m both -o /tmp/out       # real E2E check
```

Selectors drift as sites change markup: diagnose with `--raw` (full-page capture) or
`--headed` (visible browser for bot checks/logins), then fix that provider's
`extract/js/extract.js` block. Output filenames: `<slug>-pageless.pdf` / `<slug>-paged.pdf`;
`unique_path()` never overwrites.

## Key fidelity guarantees

- Mermaid: site SVG preferred; source re-rendered with bundled mermaid@11; failure → source + note
- SVG: sanitized, base64-embedded `<img>`; vector/text/foreignObject preserved, text extractable
- Canvas/images: captured via `toDataURL`/`src`, base64-embedded
- ASCII/code: `white-space: pre`, font-scaled to fit (no wrap); `--wide-blocks landscape` for overflow
- Tables/task-lists/details: structure preserved, checkboxes rendered
- Tagged PDF + outline: `page.pdf(tagged=True, outline=True)` on paged mode
- Never silently drops visuals; every fallback adds a note
