# chat2pdf — modular rewrite + PDF rendering upgrade plan

Date: 2026-12-02
Status: proposal (no code changed)

## 1. Current state (verified)

- One executable module: `chat2pdf.py` (~836 lines). CLI, Textual TUI, provider
  registry, embedded JavaScript, HTML sanitizer, HTML/CSS template, PDF rendering and
  PDF page counting are all in it.
- No `pyproject.toml`, no package, no tests, no lint/format config, no CI.
- Runtime deps: `playwright>=1.40`, `textual`, `rich`, `beautifulsoup4`, `lxml`,
  `pygments`, `pypdf`. Installed environment: Python 3.14.4, Playwright 1.65.2,
  pypdf 7.2.0.
- Pipeline: `convert()` → Playwright Chromium → `JS_SCROLL` → `JS_EXTRACT` (one
  selector block per provider) → `sanitize()` → `build_html()` + `TEMPLATE` →
  `page.pdf()` → optional raw fallback.
- Paged mode already uses Chromium header/footer templates. Pageless mode is capped
  at `MAX_PAGE_PX = 19000` and splits taller chats into extra pages.
- Gotcha worth fixing in the rewrite: `python chat2pdf.py <url>` without `-m`
  silently ignores the URL and opens an empty TUI.
- The current sanitizer is intentionally lossy, which breaks rich answers. Verified
  with the existing `sanitize()`: a message containing `<svg>` becomes `<div></div>`;
  canvas, rendered Mermaid SVG, and blob/lazy images are dropped; table alignment,
  internal anchors/ids, `details open`, and CSS grid layout are lost. ASCII text
  survives, but the `pre-wrap` CSS can wrap wide art and destroy alignment.

## 2. Goals / non-goals

Goals:
- Split the monolith into small modules with one-way dependencies and clear interfaces.
- Make "add a provider" and "add a render layout/feature" localized changes.
- Add an offline test suite plus CI so rendering/sanitizer/provider refactors are safe.
- Improve paged PDF quality using features already available in Chromium, without
  adding a second rendering engine.
- Preserve the whole answer in its original form: markdown structure, exact code/ASCII
  whitespace, tables, math, images, internal links, and rich blocks (SVG, canvas,
  Mermaid, other diagrams).
- Never silently drop a visual. If a block cannot be preserved structurally, capture it
  as a high-resolution image or show its source, and record a note in `Result.notes`.

Non-goals for this pass:
- Rewriting around a new PDF engine (ReportLab/LaTeX/Typst/Prince).
- Changing the core UX/flags or output file naming.
- Changing how links are captured (still one shared, public link at a time).
- Guaranteeing full PDF/UA-1 compliance.
- Server-side rendering of PlantUML/Graphviz/D2/Vega source by default (no network
  rendering service, no extra toolchain); preserve the source or capture an already
  rendered image instead.
- Pixel-perfect reconstruction of arbitrary site-specific CSS. Detected visual blocks
  get a screenshot fallback; unknown CSS-only layouts may still differ. `--raw` remains
  the full-page visual escape hatch.

## 3. Target architecture

Use a `src/` package so the old entrypoint can coexist during migration.

```text
pyproject.toml
chat2pdf.py                     # thin back-compat launcher (temporary)
src/chat2pdf/
  __init__.py                   # __version__, public exports
  __main__.py                   # python -m chat2pdf
  cli.py                        # argparse, headless run, Rich progress, exit codes
  config.py                     # constants + RenderOptions/BrowserOptions defaults
  errors.py                     # ChatPDFError
  models.py                     # Provider, Message, Conversation, Output, Result
  naming.py                     # slugify, clean_title, unique_path
  providers.py                  # PROVIDERS registry, detect_provider, per-provider JS
  browser.py                    # BrowserSession context manager, navigate/scroll/raw prep
  sanitize.py                   # HTML/SVG/CSS allowlists, id/anchor rewriting, highlighting
  converter.py                  # convert(): orchestration only
  extract/
    __init__.py                 # extract(page, provider, raw) -> Extraction
    js/                         # real .js assets, read via importlib.resources
      extract.js                # extraction runtime + generic fallback (specs from registry)
      prepare.js                # canvas→PNG, lazy/blob images, shadow DOM, diagram tagging
      raw.js                    # raw-page prep, scroll, count
    prepare.py                  # Python wrapper around prepare.js
    assets.py                   # captured SVG/PNG data URLs, dedupe, size limits
    extractor.py                # Extraction dataclass + Python-side messages
  render/
    __init__.py                 # render(conv, options, browser) -> list[Output]
    document.py                 # build HTML document from messages + assets
    diagrams.py                 # Mermaid re-render, fit-to-width, screenshot fallback
    assets.py                   # embed captured SVG/PNG, alt text, figure wrappers
    themes.py                   # palettes, Pygments CSS, font CSS
    pageless.py                 # tall-page PDF
    paged.py                    # A4 PDF, cover, print rules, margin boxes
    postprocess.py              # pypdf metadata/outline/page labels, atomic write
  tui/
    __init__.py                 # lazy run_tui()
    app.py                      # Textual App + worker/progress bridge
    banner.py                   # banner + gradient animation
    styles.tcss                 # Textual CSS
  templates/
    document.html
    print.css
    screen.css
  assets/
    fonts/                      # optional vendored UI/mono fonts
    katex/                      # optional offline KaTeX CSS/fonts
    mermaid/                    # vendored mermaid.min.js, loaded only when needed
tests/
  unit/                         # naming, providers, sanitize, HTML build
  browser/                      # DOM fixtures, diagram corpus, PDF smoke (Chromium)
  tui/                          # Textual pilot tests
  integration/                  # opt-in live-link tests
  fixtures/                     # provider DOMs + fidelity corpus (see §6)
```

Dependency direction (no cycles):

```text
cli / tui  ->  converter  ->  browser, extract, sanitize, render  ->  models/config/errors
```

Key interfaces:

```python
@dataclass(frozen=True)
class Provider:
    key: str
    name: str
    color: str
    hosts: tuple[str, ...]
    extractor_js: str | None = None   # returns [{role, el}] items
    tui_chip: bool = True

def detect_provider(url: str) -> str: ...

@dataclass(frozen=True)
class Asset:
    mime: str                  # image/svg+xml, image/png, ...
    data: bytes
    alt: str = ""

@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    html: str                  # sanitized, with asset ids / data URLs
    plain: bool = False
    assets: tuple[Asset, ...] = ()
    notes: tuple[str, ...] = ()  # e.g. "Mermaid source shown; render failed"

@dataclass
class RenderOptions:
    modes: tuple[str, ...] = ("pageless", "paged")
    out_dir: Path = Path(".")
    theme: Literal["light", "dark"] = "light"
    style: Literal["compact", "report"] = "compact"
    cover: bool = False
    toc: bool = False
    diagrams: Literal["auto", "capture", "off"] = "auto"   # capture = never re-render Mermaid
    wide_blocks: Literal["scale", "landscape"] = "scale"

def convert(url: str, options: RenderOptions, progress: Progress | None = None) -> Result: ...
```

Rules that make future features cheap:
- `providers.py` is the single source of truth: name, color, hosts, extractor JS snippet,
  TUI visibility. The JS `spec` object is assembled from the registry, so adding a
  provider is one Python entry; TUI chips derive from the same registry instead of a
  hardcoded exclusion list.
- `extract/` knows nothing about HTML templates; `render/` knows nothing about
  Playwright pages. `converter.py` is the only orchestrator.
- `render/` receives a `Conversation` + options; both render modes share the same
  document builder, so a new layout is a new `render/<mode>.py` only.
- `extract/` is capture-first: the original DOM is prepared (canvas/lazy images,
  diagrams) before cloning, and `sanitize()` may not drop content nodes. UI chrome
  (copy buttons, toolbars, nav) is removed by explicit selectors, not broad tag bans.
- `render/diagrams.py` owns every visual transformation (Mermaid, fit-to-width,
  screenshots); `document.py` only assembles sections.
- CLI and TUI never import each other; CLI imports TUI lazily, so headless runs do not
  load Textual.
- Templates/CSS become package assets loaded via `importlib.resources`, replacing
  ad-hoc `__TOKEN__` replacement. Use `string.Template` if templating is still needed;
  no Jinja dependency.

## 4. Migration phases

Each phase leaves the app runnable and tested; no big-bang rewrite.

Phase 0 — Baseline safety net (S)
- Add `pyproject.toml`: project metadata, `requires-python = ">=3.10"`, runtime deps,
  `[project.optional-dependencies] dev = pytest, ruff`, console script
  `chat2pdf = "chat2pdf.cli:main"`, pytest config (`pythonpath = ["src"]`, markers).
- Add characterization tests against current behavior: `detect_provider`, `slugify`,
  `clean_title`, `unique_path`, `sanitize`, `build_html`, URL validation.
- Capture 1–2 sanitized conversation fixtures and baseline PDFs in `/tmp` (not repo)
  for visual comparison.
- Verify: `pytest -q`, `ruff check src tests`.

Phase 1 — Package skeleton (S)
- Create `src/chat2pdf/`, move `models`, `errors`, `config`, `naming`; extract
  `__version__`.
- Add `__main__.py`; keep root `chat2pdf.py` as a 5-line shim that prepends `src/` to
  `sys.path` and calls `chat2pdf.cli:main` (preserves `python chat2pdf.py` and the
  README alias during migration).
- Verify old and new invocations behave identically.

Phase 2 — Providers + extraction (M)
- Move `PROVIDERS`, `detect_provider`, `provider_meta`, and the JS snippet per provider
  into `providers.py` / `extract/js/extract.js`.
- Add `prepare.js`: before cloning each message, convert canvas→PNG data URL, normalize
  lazy/blob/srcset images, serialize open shadow roots, tag Mermaid source/rendered SVG,
  and remove known UI chrome. Return those assets with the extraction payload.
- Keep generic fallback and innermost/unique/sort logic; cover it with a local DOM
  fixture per provider (handwritten minimal HTML that matches the selectors).
- Test role order, dedupe, asset capture, and "extractor returns 0 → raw fallback"
  without network.

Phase 3 — Sanitizer + HTML rendering (M)
- Move `sanitize`, Pygments highlighting, `THEMES`, `TEMPLATE`, KaTeX snippets into
  `sanitize.py`, `render/document.py`, `render/themes.py`, `templates/`.
- Replace broad tag-dropping with an allowlist that preserves content nodes: SVG,
  captured canvas images, tables (alignment), details (forced open), task-list
  checkboxes as glyphs, ids + internal `#` links (prefixed per message), figure/
  figcaption, mark/kbd/sup/sub, image dimensions/alt, and `lang`/`dir`.
- Keep the security guarantees: strip scripts, event handlers, iframes, forms, unsafe
  URLs, and external SVG references; sanitize SVG/CSS before embedding.
- Assert sanitizer snapshots (scripts/iframe removal, href/src allowlists, code
  whitespace, SVG/canvas preservation) and HTML build output.
- Render a fixture HTML to PDF locally; assert page count and no exceptions.

Phase 4 — Browser + converter (M)
- Introduce `BrowserSession` (launch/close, context, page, challenge handling, scroll,
  raw prep) and split `convert()` into `load → extract → render → postprocess`.
- Progress becomes a protocol/callback; TUI bridge stays `run_worker(thread=True)` +
  `call_from_thread`.
- Fix URL-without-`-m` (error with hint instead of silent TUI), use atomic PDF writes,
  and log previously swallowed exceptions at debug level.

Phase 5 — TUI split (M)
- Move the nested `Chat2PDF` class into `tui/app.py`, banner into `banner.py`, CSS into
  `styles.tcss`; pass options explicitly instead of closures.
- Add a Textual `run_test()` pilot test: mount, URL detection updates chips, F1/F2
  actions call a mocked converter, Ctrl+T toggles theme.

Phase 6 — Content fidelity + diagrams (M/L; see §6)
- Implement the capture → sanitize → render pipeline for SVG, canvas, Mermaid, ASCII,
  images, tables, and CSS-only visual blocks.
- Add the fidelity corpus to tests first (ASCII, Mermaid source/SVG, canvas, CSS grid,
  wide code, tables, details/task lists, math, anchors) so each change is measurable.
- Add notes for every fallback (screenshot/source-only/scale) so nothing is silent.

Phase 7 — PDF rendering upgrade (M/L; see §5)
- Separate changes: print CSS → margin boxes/cover → metadata/outline → TOC →
  fonts/offline. Keep each behind a flag until output is visually reviewed.

Phase 8 — Docs, CI, cleanup (S)
- Update README (new invocation, install extra, new flags), AGENTS.md, `.gitignore`.
- Add GitHub Actions: ruff + pytest; install Chromium with
  `python -m playwright install --with-deps chromium`; cache pip and the browser.
- Decide whether to keep the root shim for one release or remove it in a major version.

Definition of done:
- `python -m chat2pdf`, `chat2pdf` console script, and (transitionally)
  `python chat2pdf.py` all work.
- `pytest` passes offline; browser tests use local fixtures; live-link tests are opt-in.
- Default PDFs are visually equal or better; new rendering features are opt-in or
  low-risk defaults.
- No answer content is silently lost: diagrams are vector-captured, re-rendered, or
  screenshotted; unsupported sources are shown as code with a note; ASCII/code keeps
  its exact line breaks and alignment.

## 5. Better PDF rendering — feasibility

### Verdict

**Feasible and recommended without changing the PDF engine.** Most quality gains come
from a proper print stylesheet, Chromium's newer CSS paged-media support, and pypdf
post-processing. A second engine (WeasyPrint/Paged.js) is technically possible but not
worth it for the default path.

### Evidence from this environment

Probes run with installed Playwright 1.65.2 (Chromium m159) + pypdf 7.2.0:

| Probe | Result |
|---|---|
| `page.pdf(tagged=True, outline=True)` | Produces `/StructTreeRoot`, `/MarkInfo`, `/Lang`, and clickable outline from `h1`/`h2` |
| `outline=True` without `tagged=True` | Outline is empty — **both flags are required** |
| `@page` margin boxes with static text | Rendered in PDF |
| `counter(page)` / `counter(pages)` in margin boxes | Rendered correctly (`p.1 / 2`) |
| `string-set` + `content: string(title)` running headers | **Not rendered** |
| `target-counter(attr(href), page)` for TOC page numbers | **Not rendered** |
| Named pages (`@page cover`) and `@page :first` | Work; footer can be suppressed on cover/first page |
| Internal `#anchor` and external links | Both become PDF link annotations |
| pypdf `PdfWriter(clone_from=...)` + `add_metadata` | Preserves tags, outline, `/Lang`; updates metadata |

Not rendered by Chromium: running section titles and TOC page numbers. Workarounds:
fixed document title in the margin box, PDF outline bookmarks (free), or a two-pass
TOC page-number pass if page numbers are required.

### Changes, prioritized

P0 — high value, low risk:
1. **Print stylesheet**: `@page` size/margins via CSS + `prefer_css_page_size=True`;
   `break-before/after/avoid` for headings and blocks; `thead {display: table-header-group}`;
   avoid splitting short user messages, tables, figures, blockquotes; allow long
   assistant messages and long code blocks to break; image `max-height` so tall images
   fit a page.
2. **Margin boxes**: fixed title/provider left, `page X / Y` right; suppress on cover
   and first page. Replaces the current Playwright footer-template string and keeps
   styling in CSS. Pin a Playwright version that bundles a Chromium with margin-box
   support (verified on 1.65; likely floor 1.49, confirm with a smoke test).
3. **Tagged PDF + outline**: always pass `tagged=True, outline=True`; add
   `<html lang="en">` and a real `<title>`; use headings from chat content for
   bookmarks. (Current template has no `lang`.)
4. **Metadata + safe writes**: pypdf post-process adds `/Title`, `/Author`,
   `/Subject` (provider + source URL), `/Keywords`, `/Creator`; preserve
   tags/outline; write to a temp file then `Path.replace()`.
5. **Cover page** (opt-in first, `--cover` or `--style report`): title, provider, date,
   message count, source URL, first-prompt excerpt; `page: cover` + suppressed footer.

P1 — medium value/effort:
6. **TOC**: collect `h1`–`h3` (and optionally per-message entries) into a contents
   page with internal links. Start without page numbers (links + outline work today).
   If page numbers are required, do a two-pass render: render once, read heading pages
   from the pypdf outline, rebuild the TOC, cap at 2–3 iterations and reserve TOC pages
   to keep pagination stable. Alternative: Paged.js (see below).
7. **Font strategy**: bundle Inter + JetBrains Mono (OFL) via `@font-face` for consistent
   output; keep Noto fallbacks for Bengali/CJK (already installed here). Vendor KaTeX
   CSS/fonts for offline math instead of the current CDN; otherwise offline math still
   degrades to TeX source.
8. **Typography/polish**: `hyphens: auto` with `lang`, heading scale, table wrapping,
   `tab-size`, code contrast per theme, dark-theme print palette checks, `alt` text
   preserved for images (accessibility).

P2 — optional:
9. **`--style report`**: cover + TOC + more generous spacing and per-message/heading
   page breaks; `compact` remains the current look.
10. **Page labels / attachments**: pypdf page labels, embedded source URL note; only if
    requested.

Known limits to accept:
- No running section headers without JS/Paged.js.
- No CSS-generated TOC page numbers without a two-pass or polyfill.
- Margin boxes depend on a modern Chromium; add a smoke test and pin the Playwright
  floor.
- Tagged PDF is not the same as certified PDF/UA-1 (alt text, metadata checks still
  needed).
- Pageless mode remains a single tall page, capped at 19,000 px.

### Alternative engines — evaluation

| Option | Fit | Verdict |
|---|---|---|
| Chromium (current) | Best HTML fidelity, already required for scraping, KaTeX works, modern paged media | **Keep as default** |
| WeasyPrint | Real paged media: margin boxes, counters, `target-counter` TOC, bookmarks, PDF/UA-1; no JS. CSS subset and KaTeX HTML/math fidelity are risks; adds system deps (pango/cairo present here) and ~5 Python deps | Feasible optional backend, **defer**; only if deterministic TOC page numbers/PDF-UA become requirements |
| Paged.js | Polyfills running headers, footnotes, `target-counter` inside Chromium; vendored JS + layout timing complexity | Optional only if TOC page numbers/footnotes are required; otherwise redundant |
| ReportLab | Absolute layout control, but requires reimplementing HTML rendering (tables/code/math/images) | **No** — high effort, low fidelity |
| Pandoc + LaTeX | Excellent typography, poor fidelity for arbitrary chat HTML, heavy toolchain | **No** |
| Typst | Modern typesetting, but needs an HTML→Typst conversion layer | **No** |
| Prince | Best-in-class paged media, commercial license | **No** |

Dependency impact if the recommended path is taken: no new runtime PDF engine.
Playwright floor may rise; pypdf is already present. Font/KaTeX asset bundle adds
~1–2 MB (optional, but recommended for offline consistency); a lazy-loaded Mermaid
bundle adds ~2–3 MB only when a source-only diagram is present (see §6).

## 6. Content fidelity and diagrams — feasibility

### Verdict

**High-fidelity is feasible; literal "perfect for every site" is not.** The right
strategy is capture-first, not sanitize-first:

1. Preserve semantic content (markdown, code, ASCII, tables, math, links).
2. Capture already-rendered visuals (SVG, canvas, images) before cloning.
3. Re-render Mermaid from source only when the site did not render it.
4. Screenshot CSS-only visual blocks when structure cannot be reconstructed.
5. Never silently drop anything: fall back to source/screenshot and record a note.

### What the current code loses (verified with `sanitize()`)

| Input block | Current output |
|---|---|
| `<svg><rect/><text/></svg>` | Dropped → `<div></div>` |
| Rendered Mermaid (`div.mermaid > svg`) | Dropped → `<div></div>` |
| `<canvas>` chart | Dropped → empty message |
| Blob/lazy-loaded image | Dropped |
| Table with `style="text-align:right"` | Alignment/style lost |
| Internal footnote link + `id` | `href` removed, `id` removed |
| `<details open>` | `open` lost (content hidden in print) |
| CSS grid diagram | Flattened to plain `<div>`s |
| ASCII art | Text kept, but `pre-wrap`/`word-break` can wrap and break alignment |
| Mermaid source block | Kept as escaped code (usable fallback) |

Verified for the embed path: an SVG sanitized and embedded as a **base64**
`<img src="data:image/svg+xml;base64,...">` still prints as vector, keeps
`foreignObject` HTML labels, and its text is extractable from the PDF. A URL-escaped
`data:image/svg+xml,...` URI rendered blank, so base64 is required.

### Diagram support matrix

| Type | Capture / render strategy | Fallback |
|---|---|---|
| Mermaid already rendered as SVG | Clone SVG, sanitize, embed as base64 SVG image | Source block |
| Mermaid source only (`.mermaid`, `language-mermaid`) | Re-render with bundled Mermaid (strict) | Source block + note |
| PlantUML/Graphviz/D2/Vega source | Preserve source; no client renderer by default | Styled code block + note |
| Already rendered SVG (any tool) | Sanitize + embed as base64 `<img>` (vector, text extractable) | Inline SVG or raw |
| Canvas (Chart.js, Excalidraw, plots) | `canvas.toDataURL("image/png")` at native bitmap size (capped) before clone | Element screenshot at 2× |
| CSS/DOM-only diagram | Detect + screenshot smallest containing block at 2× | Raw page |
| ASCII art | Exact `<pre>` text, monospace, no wrapping, fit-to-width | Landscape page / scale + note |
| Wide code/table | Preserve lines; scale to fit or landscape named page | Note |
| Images | `currentSrc`/`srcset`/lazy attrs, blob→data URL, absolute http(s) | `alt` text |
| Math | Existing KaTeX→TeX span conversion; capture rendered SVG/MathML if present | Keep rendered HTML |
| Tables | Preserve structure/alignment; repeat `<thead>` | Note |
| Task lists / details / anchors | Checkbox glyphs, force `open`, prefix ids + rewrite `href="#..."` | — |

### Capture pipeline

`extract/js/prepare.js` runs on the live page before cloning each message:

- Replace each canvas with an `<img>` data URL (`toDataURL` at its native
  `canvas.width/height`, capped dimensions and bytes). If the canvas is tainted or its
  CSS size exceeds the bitmap, capture the element at 2× instead.
- Normalize images to `currentSrc`/`data-src`/`srcset`; convert `blob:` URLs to data
  URLs in-page; leave absolute `http(s)` URLs for Chromium to fetch at print time;
  wait for decode so lazy images are not blank.
- Serialize open shadow roots (they are invisible to `innerHTML`).
- Tag diagram candidates: Mermaid source/rendered nodes, `role="img"`, `aria-label`/
  `data-testid`/class names containing diagram/chart/graph/plot/mermaid/plantuml/flow,
  canvas/SVG containers, and `background-image` visuals.
- Classify SVG: preserve labeled/large content diagrams; drop icon-sized (≤24 px)
  unlabeled SVGs inside links/buttons. Remove known UI chrome (copy buttons, toolbars,
  reaction bars) with targeted selectors; do **not** use a global ban that also removes
  checkboxes or diagrams.

`extract/assets.py` stores assets as data URLs (dedupe by hash, size caps) and returns
them with the message so `render/` never needs the source page.

### Sanitization changes

- Remove `svg` and `canvas` from `DROP_TAGS`; add dedicated sanitizers:
  - `sanitize_svg()`: element/attribute allowlist; strip `<script>`, `on*`, external
    `href`/`xlink:href`, `@import` and `url(...)`; sanitize `foreignObject` contents;
    cap size. Serialize the result to a standalone SVG and embed as a base64
    `<img src="data:image/svg+xml;base64,...">` so scripts cannot execute and site CSS
    cannot leak. Verified: text and `foreignObject` still render and remain extractable
    from the PDF.
- Keep an inline-SVG option for cases where embedded fonts/accessibility matter; it
  must go through the same sanitizer.
- `sanitize_css()` for the few safe properties needed by tables/details (`text-align`,
  `vertical-align`, `white-space`, `font-weight/style`, dimensions bounded).
- Prefix ids per message index and rewrite internal links to keep footnotes working.
- Convert task-list `<input type=checkbox>` to ☑/☐ before dropping form controls.
- Force `open` on `<details>` so collapsed reasoning/extra content is not hidden.
- Preserve `dir`/`lang`, `alt`, `title`, `colspan`/`rowspan`, figure/figcaption,
  `mark`, `kbd`, `samp`, `sup`/`sub`, `del`/`ins`.

### Mermaid re-rendering

- Prefer the site's rendered SVG (matches what the user saw, already themed), sanitized
  as above.
- Only when source is available without a usable SVG: load the bundled
  `mermaid.min.js` (MIT, pinned version), initialize with `startOnLoad:false`,
  `securityLevel:"strict"`, and a theme matching the PDF; render with a timeout.
- On parse/render failure, emit the original source in a labeled code block and add a
  note; never blank the block.
- Support at least flowchart, sequence, class, state, ER, and gantt fixtures. Mermaid
  version differences can change layout; the captured SVG path avoids that for sites
  that render it.
- Load Mermaid lazily only when a source-only Mermaid block exists, so the normal path
  does not pay the ~2–3 MB cost.

### ASCII and wide blocks

- Remove `pre-wrap`/`word-break` for `<pre>`; use `white-space: pre`, fixed `tab-size`,
  and a mono stack with box-drawing coverage (DejaVu Sans Mono is installed; bundle a
  mono font for portability).
- Do not reflow. Measure the block; shrink font size / apply a bounded transform to fit
  the content width, or place it on an A4 landscape page (`wide_blocks="landscape"`).
  Add a note when scaled below a readable threshold.
- Never let Pygments replace whitespace; highlighting only wraps tokens in spans.
  Skip highlighting for unlabeled/`text`/`ascii` blocks.
- Normal code keeps exact indentation and line breaks too; wrapping becomes opt-in.
- Tables with many columns use the same fit/landscape mechanism.

### CSS-only diagrams and "whole response" guarantee

Site CSS is not bundled with the PDF, so arbitrary CSS diagrams cannot be faithfully
reconstructed from stripped HTML. For detected visual blocks, take a 2× PNG screenshot
of the smallest common ancestor, hide chrome first, capture with its background, embed
as `<figure class="diagram"><img ...><figcaption>…</figcaption></figure>`, and add a
note. This preserves appearance but loses selectable text; use it only as a fallback.
`--raw` remains the last-resort full-page visual capture (improve it by hiding chrome
and cropping to the conversation). If a user needs a pixel-guaranteed form for an
exotic site, an optional `--fidelity visual` (P2) can screenshot each assistant message
body at 2× and embed it; that guarantees appearance at the cost of selectable text.
It is not the default.

Known limits:
- Source-only PlantUML/Graphviz/D2/Vega are not generated; source is preserved.
- Screenshots are raster (2×); SVG/canvas/ASCII paths stay vector/text where possible.
- External fonts inside captured SVG may fall back to system fonts.
- Mermaid syntax/layout may differ across versions; captured SVG is preferred.
- Unknown CSS-only visuals that the detector misses may still look different.

## 7. Testing, lint, CI

- `pytest` + `ruff` as dev deps; `pyproject.toml` as source of truth; keep
  `requirements.txt` as a compatibility install file if desired.
- Test pyramid:
  - Unit: naming, provider detection, sanitizer rules, HTML build, id/anchor rewriting,
    SVG/CSS sanitizers.
  - Fidelity corpus: exact fixtures for ASCII art, wide code, Mermaid source, rendered
    Mermaid SVG, canvas chart, CSS-grid diagram, table alignment, task list, details,
    math, images (data URL), internal links, RTL/CJK/Bengali text. Assert content is
    never dropped; assert exact `pre` text after sanitize; assert SVG/canvas assets exist
    and contain no scripts/handlers.
  - Browser-local: provider DOM fixtures → `JS_EXTRACT`; diagram fixtures → HTML/PDF;
    assert page count, outline titles, metadata, link annotations, A4 size.
  - TUI: Textual pilot with mocked converter.
  - Integration (opt-in, `-m integration`): one real public chat link per provider at
    most; skipped by default in CI because selectors/sites drift.
- Visual checks: save the intermediate HTML (`--debug-html` or a hidden dev flag) and a
  sample PDF artifact for diagram fidelity review; manually compare against the source
  page before merging diagram changes.
- CI: Python 3.11 + 3.14 (floor 3.10), ruff, pytest; install Chromium with
  `--with-deps`; cache Playwright browsers. Upload a sample PDF artifact for manual
  review.
- No pixel-diff testing in CI; assert structure/text/page counts and inspect artifacts.

## 8. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Provider selectors drift (already documented) | Per-provider DOM fixtures + opt-in live smoke tests; keep `--raw`/`--headed` |
| Chromium version differences for margin boxes | Pin Playwright floor, add a PDF smoke test for margin-box text, fall back to footer template if unsupported |
| Tagged/outline missing | Always set both flags; regression test reads `/Outlines` and `/StructTreeRoot` |
| pypdf rewrite strips accessibility | Verified clone preserves tags/outline; assert in tests |
| Two-pass TOC changes pagination | Reserve TOC pages, cap iterations, compare page counts; make TOC opt-in |
| Packaging breaks the old command/alias | Keep root shim for one release; update README/alias; test both entrypoints |
| Font/asset bundle size | Make asset vendoring a separate commit; subset fonts; keep CDN fallback |
| Textual API changes | Pin compatible range, pilot test, isolate TUI from converter |
| Hidden bare `except` behavior changes | Log at debug; keep graceful fallbacks; test failure paths |
| Diagrams silently dropped again | Fidelity corpus asserts no loss; extraction returns notes; `--raw` fallback |
| SVG/canvas capture breaks on tainted/origin-blocked data | Per-element screenshot fallback; size caps; note in result |
| Sanitizing SVG opens XSS | Allowlist elements/attrs, strip scripts/events/external refs, embed as `<img>`; security fixtures |
| Mermaid re-render fails or changes layout | Prefer captured SVG; pinned Mermaid; timeout; source-block fallback |
| Screenshot fallback bloats PDF | 2× cap, PNG optimization, dedupe; text/vector paths preferred |
| Wide ASCII scales to unreadable size | Bounded scale; landscape named page option; note |
| Shadow DOM/lazy content missed | `prepare.js` serialization + image decode waits; fixtures |
| Asset bundle grows too large | Load Mermaid/KaTeX lazily; subset fonts; separate asset commit |

## 9. Defaults assumed (confirm if different)

1. Preserve `python chat2pdf.py` via a temporary shim; new canonical commands are
   `python -m chat2pdf` and `chat2pdf` (console script after `pip install -e .`).
2. Cover page is opt-in (`--cover` / `--style report`), not a default, to avoid
   surprising existing output.
3. TOC starts without page numbers; two-pass page numbers are a follow-up.
4. Bundle KaTeX assets for offline math; bundled UI fonts are optional.
5. Add pytest/ruff/CI in the rewrite; no WeasyPrint/Paged.js dependency yet.
6. Target Python >= 3.10, CI on 3.11 and 3.14.
7. Fidelity/diagram handling is on by default (`diagrams="auto"`): capture rendered
   SVG/canvas, re-render source-only Mermaid, screenshot detected CSS visuals, preserve
   ASCII/code without wrapping, and add a note for every fallback.
8. Bundle Mermaid (loaded lazily only when a source-only diagram exists) and use the
   site-rendered SVG when present.
9. Default fit strategy for wide blocks is scaling; landscape pages are opt-in via
   `wide_blocks="landscape"`.
10. `--raw` remains the full-page visual escape hatch (improved to hide chrome); it is
    not the default because it loses clean text/layout.

## 10. Suggested first PR sequence

1. `chore: packaging + test baseline` (Phase 0–1)
2. `refactor: provider registry + extractor` (Phase 2)
3. `refactor: sanitizer + HTML document` (Phase 3; include SVG/canvas/ASCII preservation)
4. `refactor: browser session + converter` (Phase 4)
5. `refactor: TUI split + pilot tests` (Phase 5)
6. `feat: diagram capture + Mermaid fallback + fit-to-width` (Phase 6)
7. `feat: print CSS + margin boxes + tagged PDF + metadata` (Phase 7 P0)
8. `feat: cover page + TOC + vendored assets` (Phase 7 P1)
9. `ci: workflow + docs refresh` (Phase 8)
