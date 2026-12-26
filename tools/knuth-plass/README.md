# Knuth-Plass / optimal justification for KOReader crengine

This branch adds an **opt-in** paragraph-wide optimal line-breaking mode to
crengine, integrated into KOReader's Typography menu. Default remains legacy
greedy layout (`line_breaking_mode=0`).

## Fork, branch, and submodule pinning

- Superproject: `Sawyer-Powell/koreader`, branch `knuth-plass-justification`
  based on official release tag `v2026.07.1`
  (`9192014d8bd82a91dc1012473be0f238dedfdb54`).
- `base/` submodule is based on official `koreader-base`
  `6e4bc81af4e04f78d81677a323a780a71b29702a`, plus commit
  `653edb10e141075bccc0619bb010113773143750` which:
  - pins `thirdparty/kpvcrlib/crengine` to `2201dc760cdb27b5ada02a840eb0b180ba4dfad2`;
  - points `thirdparty/kpvcrlib/crengine`'s `.gitmodules` URL at
    `Sawyer-Powell/crengine` (fork of `koreader/crengine`).
- `base/thirdparty/kpvcrlib/crengine` is based on official
  `b32a88ffbbf505cf2ea5208c1a49002d70d3609f` plus:
  - `eda391af` and `a09a34ac`: port of the two commits from
    `hanspinckaers/crengine:knuth-justification` (`f717023`, `b2fc48e`,
    author retained in commit metadata);
  - follow-up tuning commits: absolute natural-space badness/fitness, exact
    planner-to-renderer word-space modeling, zero tracking by distributing
    the integer remainder over word gaps (at most 1px difference per gap),
    final-line hyphenation/short-tail penalty, tuned defaults (shrink 50%,
    stretch 75%, tracking 0/0, pretolerance 200, tolerance 2000, last-line
    minimum 50%, tracking delta max 0), and bounded emergency fallback.
- Other submodules (`l10n`, `resources/fonts`, `test`,
  `platform/android/luajit-launcher`, and base third-party submodules) stay
  pinned to the release's recorded commits.
- `koreader/.gitmodules` points `base` at `Sawyer-Powell/koreader-base` so
  the full fork branch can be cloned recursively.

Prior art consulted: crengine issues #307 and #753, `koreader/crengine#685`
(fractional glyph positioning / HarfBuzz rendering), and
`hanspinckaers/crengine` branch `knuth-justification`. Code is under
KOReader/crengine's AGPLv3/GPLv3-compatible licensing as in the parent repo.

## How this is built on NixOS couchtop

The emulator build (including all vendored third-party libraries) succeeds
under the repo's Nix shell:

```bash
cd /home/sawyer/repos/koreader
./kodev fetch-thirdparty                 # initial checkout only
nix-shell tools/shell.nix --run './kodev build -n emulator'
```

`tools/shell.nix` provides autoconf/automake/cmake/meson/ninja/gcc/nasm/
SDL3 etc. `-n` builds a non-debug emulator; output is
`koreader-emulator-x86_64-unknown-linux-gnu/koreader`. An incremental
crengine rebuild after editing `base/thirdparty/kpvcrlib/crengine` is the
same command and only recompiles changed crengine/base objects.

## Headless render/compare loop

`tools/knuth-plass/render.sh` runs the **installed emulator's** `luajit`,
`libkoreader-cre`, bundled fonts, `data/epub.css`, hyphenation dictionaries,
and `ffi/blitbuffer` PNG writer from the install directory. It does not open
a window or initialise SDL, so no Xvfb/display is needed. (The full emulator
build itself works; this minimal harness is used for deterministic headless
rendering and timing. It exercises crengine layout/drawing through the same
KOReader FFI path, but not the interactive Reader UI widgets.)

```bash
cd /home/sawyer/repos/koreader
./tools/knuth-plass/render.sh \
  --book /home/sawyer/repos/koreader-fixtures/life-before-life.epub \
  --out /home/sawyer/repos/koreader-artifacts/final/renders \
  --mode 0 --pages 12,14,110
# --mode 0 = greedy (default), 1 = Knuth-Plass optimal, 2 = greedy breaks + optimized spacing
# Add --all-pages to rasterise every page, --time-all for all-page draw timings.
```

Default render profile in the harness: 600x800 px, 167 dpi, Noto Serif 22 px,
line spacing 100%, word spacing 95%/75%, 20 px margins, embedded CSS/fonts
enabled, English (US) hyphenation enabled. For actual Kindle PW6 geometry
use `--width 1272 --height 1696 --dpi 300 --font-size 40 --margin 36`.
The JSON report written to `<out>/metrics_*.json` contains load/render/draw
timings and peak memory.

Exact layout-derived spacing diagnostics (actual/natural word-space advances,
tracking, final-line runts) are emitted by crengine when
`CR3_KP_STATS_PATH=FILE` is set; the harness exposes this as
`--layout-stats FILE`:

```bash
./tools/knuth-plass/render.sh \
  --book /home/sawyer/repos/koreader-fixtures/life-before-life.epub \
  --out /home/sawyer/repos/koreader-artifacts/final/renders \
  --mode 1 --all-pages --layout-stats /home/sawyer/repos/koreader-artifacts/final/layout_kp.jsonl
python3 tools/knuth-plass/analyze_layout_stats.py \
  /home/sawyer/repos/koreader-artifacts/final/layout_kp.jsonl
```

Spacing/runt analysis of the PNGs:

```bash
nix-shell -p python3Packages.numpy python3Packages.pillow --run \
  'python3 tools/knuth-plass/analyze_renders.py "/home/sawyer/repos/koreader-artifacts/final/renders/*.png"'
```

## Implementation and controls

- Engine setting: `crengine.style.line.breaking.mode` (0 greedy, 1 optimal,
  2 greedy breaks with optimized spacing). Default 0.
- Additional per-paragraph workspace/formatter settings exposed through
  `crengine.style.justify.*`: space shrink/stretch percent, tracking
  shrink/stretch percent, pretolerance, tolerance, hyphen/line penalties,
  adjacent/double/final-hyphen demerits, emergency stretch, last-line minimum
  percent, tracking delta max. Engine defaults: space shrink 34%,
  stretch 50%, tracking shrink 1%, stretch 1%, emergency stretch 12%,
  pretolerance 200, tolerance 2000, tracking delta max 0, last-line min 33%.
  (The imported branch's explicit hyphen/double-hyphen/final-hyphen penalty
  fields are still defined and exposed but not consumed by its DP cost; the
  actual hyphenation setting controls break candidates.)
- Mode 1 builds a paragraph-wide break graph with demerits based on absolute
  deviation from natural word-space width (`|diff| / (natural_space_total/2)`)
  plus texture/river/space-rhythm guidance and adjacent-line spacing demerits,
  keeps letter tracking at zero by distributing the integer word-space
  remainder across gaps as at most 1px difference per gap, strongly penalizes
  hyphenating into a short final line, and uses bounded emergency stretch.
  If no bounded path exists, that paragraph falls back to legacy greedy layout
  (no unbounded word-gap expansion). Structurally unsupported content (CJK,
  bidi/RTL, images, floats, initial-letter exclusions, preformatted/nowrap,
  non-constant widths) is left entirely on the legacy greedy path.
- `CR3_KP_STATS_PATH` enables JSONL layout diagnostics (justified non-last
  lines plus final lines, natural/actual per-gap space advances and
  distributed-tracking pixels); it is off by default and does not alter
  formatting.
- KOReader UI: `ReaderTypography` adds **Typography → Line breaking** with
  Greedy (default), Knuth-Plass optimal justification, and Greedy breaks,
  optimized spacing, plus per-book space shrink/stretch, tracking
  shrink/stretch, tolerance/pretolerance, last-line minimum, and reset.
  Document settings are saved in `line_breaking_mode` and `justify_config`.
  `CreDocument:setLineBreakingMode()` and
  `CreDocument:setJustificationConfig()` apply the properties.

## Comparative evidence

Artifacts and renders are in `/home/sawyer/repos/koreader-artifacts/final/`
(`REPORT.md`, `summary.json`, `p14_lines_{g600,pw6}.csv`,
`worst_pages_lines_{g600,pw6}.csv`, `per_page_metrics.csv`,
`renders/{g600,pw6}/` with side-by-sides, timing logs in `repeats/`).

Final tuned numbers at both 600x800@167dpi and 1272x1696@300dpi are in
`REPORT.md`. Headline: zero tracking on 100% of lines at both geometries;
whole-book line-ratio std improves (0.503->0.432 at 600, 0.338->0.281 at
PW6), adjacent-line delta improves (0.506->0.378 / 0.346->0.228), loose-run
pairs fall (2628->1999 / 1458->728), severe last-line runts fall
(30.8%->21.8% / 30.0%->19.7%), and p14 no longer hyphenates `in-deed` into
a short tail. Within-line gap std is ~0.37-0.39px (integer word-box grid
limit, essentially equal to greedy). The river white-space overlap proxy
regresses slightly (+0.4-0.6pp match) and is reported as an open issue;
narrow 0.85-1.15 / 0.90-1.10 bands slightly regress at 600 while 0.80-1.25
and 0.70-1.40 improve. Hyphenation-off and very wide shrink limits remain
unacceptable. Perf: full layout ~0.89ms/page at 600 and ~1.15ms/page at PW6
(opposed to ~0.12/0.16ms greedy); peak RSS ~47MB at both.
