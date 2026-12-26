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
    planner-to-renderer integer word-space/tracking modeling, tuned defaults
    (shrink 34%, stretch 50%, tracking 1%/1%, pretolerance 200, tolerance
    2000, tracking delta max 0), and bounded emergency fallback to greedy.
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

Fixed render profile in the harness: 600x800 px, 167 dpi, Noto Serif 22 px,
line spacing 100%, word spacing 95%/75%, 20 px margins, embedded CSS/fonts
enabled, English (US) hyphenation enabled. The JSON report written to
`<out>/metrics_*.json` contains load/render/draw timings and peak memory.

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
  equalizes actual word-space width, models the renderer's integer
  word-space/tracking remainder exactly, and uses bounded emergency stretch.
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
(`summary.json`, `analysis_*.json`, `renders/side_by_side_p0012.png`,
`p0014.png`, `p0110.png`, timing logs in `repeats/`).

Final tuned numbers (whole book, layout-derived, excluding last/heading
lines): line-ratio mean 1.458 -> 1.320, line-ratio std 0.5031 -> 0.4144, CV
0.3451 -> 0.3139, mean adjacent-line ratio difference 0.506 -> 0.368,
outside 0.80-1.25 band 59.9% -> 48.9%, paragraph line-ratio std 0.428 ->
0.328, loose-run pairs 2628 -> 1984, severe final-line runts (<35%) 30.8%
-> 18.2%, pages 372 -> 369. Normalized pixel gap p95 12.9 -> 11.3 px,
over-stretched >20px lines 0.34% -> 0.14%. The narrower 0.85-1.15 band
regresses (72.8% -> 82.1% outside) because equal integer word spacing
quantizes KP line ratios to 0.8, 1.0, 1.2, ... with a 5px natural space,
whereas greedy averages mixed integer gaps; this is documented in
`koreader-artifacts/final/REPORT.md`. Distributed tracking is nonzero on
79.9% of KP lines (mostly +/-2-4px over a ~480px line, min -9 max +6px) to
absorb integer word-space rounding; greedy tracking is 0.
- Timing medians of 3 cold-cache runs: load 18.9 -> 18.7 ms; full-book
  layout 41.5 ms -> 319.4 ms (0.112 -> 0.865 ms/page); page draw mean
  0.50 -> 1.29 ms; startup 6.0 ms both; peak RSS ~47.3 -> 47.6 MB.
- CJK + float compatibility fixture renders are byte-identical (md5) between
  modes.
- Unacceptable settings observed on current build: hyphenation off
  (std 0.95, max ratio 24.5); very wide limits (stretch 200/shrink 100/
  emergency 25/tracking stretch 4) over-condense (min ratio 0.17) and raise
  CV to 0.392; tight limits (stretch 25/shrink 34/emergency 6/tracking 0)
  mostly give up optimization; tolerance 10000 allows loose outliers (max
  ratio 9.8). Full tables: `/home/sawyer/repos/koreader-artifacts/final/`
  (`REPORT.md`, `summary.json`, `p14_lines.csv`, renders/repeats).
