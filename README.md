# chat2pdf ✦ shared AI chat link → PDF

A colourful terminal app that turns any shared chat link (ChatGPT, Claude, Gemini,
Grok, DeepSeek, Qwen, …) into a clean PDF in one of two layouts:

| Option | What you get |
|---|---|
| **Pageless** (F1) | One continuous page, as tall as the chat. Reads like the original. |
| **With Pages** (F2) | A4 pages, page numbers + title in the footer, print-ready. |

## Install

Modern Debian/Ubuntu block `pip install` system-wide (PEP 668), so use a virtual environment:

```bash
cd ~/Downloads/Chat2pdf

sudo apt install python3-venv        # only if the next command errors
python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
playwright install chromium
```

If Chromium later fails to launch with missing-library errors, install its system
dependencies once:

```bash
sudo .venv/bin/playwright install-deps chromium
```

## Run

Activate the environment first (once per terminal session):

```bash
cd ~/Downloads/Chat2pdf
source .venv/bin/activate
```

Then:

```bash
python chat2pdf.py                                   # launch the TUI
python chat2pdf.py <share-link> -m pageless          # headless; pageless | paged | both
python chat2pdf.py <share-link> -m both --theme dark -o ~/Desktop
```

Leave the environment with `deactivate`.

### Run it from anywhere with an alias

Add this line to `~/.bashrc` (or `~/.zshrc` if you use zsh):

```bash
alias chat2pdf='~/Downloads/Chat2pdf/.venv/bin/python ~/Downloads/Chat2pdf/chat2pdf.py'
```

Reload your shell config:

```bash
source ~/.bashrc
```

Now, from any folder and without activating the venv:

```bash
chat2pdf                                  # TUI
chat2pdf <share-link> -m both             # headless
```

(If you move the project folder, update the two paths in the alias.)

## TUI keys

`F1` pageless · `F2` paged · `Ctrl+T` dark PDF · `Ctrl+R` reset · `Ctrl+Q` quit

## Flags

`--theme light|dark` · `--provider NAME` (force an extractor) · `--raw` (print the whole
page as-is) · `--headed` (show the browser, useful for bot checks) · `-o FOLDER`

## How it works
1. Opens the link in headless Chromium (share pages are JavaScript apps, so plain HTTP can't read them).
2. Scrolls to load everything, then extracts messages with a per-provider extractor
   (generic heuristics for unknown sites).
3. Cleans the HTML, syntax-highlights code, rebuilds it in a uniform template.
4. Prints it with Chromium: a single tall page (pageless) or A4 (paged).
5. If no chat structure is recognised, it falls back to printing the full rendered page.

## Good to know
- **Provider selectors will drift.** These sites change their markup often. If a site comes
  out wrong, use `--raw`, or edit its entry in `JS_EXTRACT` (a few lines each).
- **Bot checks / logins.** Some sites challenge headless browsers. Use `--headed` and solve it
  once. Only public share links work; private chats need login.
- **Math** is typeset with KaTeX from a CDN, so it needs internet; offline you get the TeX source.
- **Very long chats**: Chromium caps one PDF page at 200 in, so a pageless PDF taller than that
  continues onto extra tall pages (you'll see a note).
- Only convert chats you have the right to export.
