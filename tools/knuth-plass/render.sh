#!/usr/bin/env bash
# Build (if needed) and run the headless crengine render harness for KOReader.
#
# Usage:
#   tools/knuth-plass/render.sh --mode 0|1|2 --out DIR [--pages 12,13,14] ...
# Glyph-expansion prototype flags (default off):
#   --glyph-expansion 1            enable per-line horizontal glyph expansion
#   --glyph-levels -25,0,25        signed per-mille levels (default 3 levels ±2.5%)
#   --glyph-line-penalty 50        |epsilon| penalty per line (per-mille cost)
#   --glyph-adj-penalty 2000       adjacent-line epsilon difference penalty
#
# Requires the emulator build (`./kodev build -n emulator` inside the Nix
# shell from tools/shell.nix). Runs the installed emulator's luajit + shared
# libraries from the install directory, with no display/SDL window.
set -euo pipefail
CURDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$CURDIR"

INSTALL_DIR="$(find . -maxdepth 1 -type d -name 'koreader-emulator-*' | head -n1)"
if [[ -z "$INSTALL_DIR" || ! -x "$INSTALL_DIR/koreader/luajit" ]]; then
    echo "Emulator build not found; run (in nix-shell tools/shell.nix): ./kodev build -n emulator" >&2
    exit 1
fi

# On NixOS, the emulator's bundled libs need the host library path for SDL etc.;
# this harness only loads libkoreader-cre and its bundled third-party libs.
ARGS=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --glyph-expansion)
            export CR3_KP_GLYPH_EXPANSION="${2:-1}"; shift 2 ;;
        --glyph-levels)
            export CR3_KP_GLYPH_LEVELS="${2:-}"; shift 2 ;;
        --glyph-line-penalty)
            export CR3_KP_GLYPH_LINE_PENALTY="${2:-}"; shift 2 ;;
        --glyph-adj-penalty)
            export CR3_KP_GLYPH_ADJ_PENALTY="${2:-}"; shift 2 ;;
        --min-space-ratio)
            export CR3_KP_MIN_SPACE_RATIO="${2:-}"; shift 2 ;;
        *)
            ARGS+=("$1"); shift ;;
    esac
done

cd "$INSTALL_DIR/koreader"
exec ./luajit "$CURDIR/tools/knuth-plass/render.lua" "${ARGS[@]}"
