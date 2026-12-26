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
  - `2201dc76`: tuning of default space shrink/stretch/emergency limits and
    safe fallback to greedy when no bounded optimized path exists.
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
  percent, tracking delta max. Engine defaults: space shrink 50%,
  stretch 50%, tracking shrink 1%, stretch 0%, emergency stretch 12%,
  pretolerance 50, tolerance 500, last-line min 33%.
- Mode 1 builds a paragraph-wide break graph with TeX-style demerits plus
  texture/river/space-rhythm guidance, equalizes actual word-space width,
  and uses bounded emergency stretch. If no bounded path exists, that
  paragraph falls back to legacy greedy layout (no unbounded word-gap
  expansion). Structurally unsupported content (CJK, bidi/RTL, images,
  floats, initial-letter exclusions, preformatted/nowrap, non-constant
  widths) is left entirely on the legacy greedy path.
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

On the 372-page fixture at the profile above:

- Greedy vs KP prose pages 10-320: short lines (<55% column) 4.48% -> 3.45%;
  severe runts (<35% column) 2.65% -> 1.30% (-51%); over-stretched lines
  (>20 px word gap) 0.18% -> 0.22%; max word gap 28 px both; median gap
  8.12 -> 9.35 px, p95 12.75 -> 15.03 px.
- Timing medians of 3 cold-cache runs: load 18.3 ms both; full-book render
  40.1 ms -> 326.5 ms (0.108 -> 0.878 ms/page); page draw mean 0.49 -> 1.30
  ms; startup 6.1 ms both; peak RSS ~47.4 -> 47.7 MB.
- CJK + float compatibility fixture renders are byte-identical (md5) between
  modes; 9 fixture pages without optimizable prose (cover/blank/image etc.)
  are also byte-identical.
- Unacceptable/degraded settings observed: tight limits
  (shrink 34/stretch 25/emergency 6) make almost every paragraph fall back to
  greedy (no benefit); very wide limits (shrink 80/stretch 100/emergency 25)
  produce 8.57% over-stretched lines and p95 gaps 20 px; disabling
  hyphenation degrades both modes on this fixture due to long URL/words
  (greedy max gap 81 px / 5.01% over-stretched, KP 4.24%).
