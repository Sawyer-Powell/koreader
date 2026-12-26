#!/usr/bin/env bash
set -euo pipefail
CURDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$CURDIR"
INSTALL_DIR="$(find . -maxdepth 1 -type d -name 'koreader-emulator-*' | head -n1)"
if [[ -z "$INSTALL_DIR" || ! -x "$INSTALL_DIR/koreader/luajit" ]]; then
    echo "Emulator build not found" >&2; exit 1
fi
ARGS=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --glyph-expansion) export CR3_KP_GLYPH_EXPANSION="${2:-1}"; shift 2 ;;
        --glyph-levels) export CR3_KP_GLYPH_LEVELS="${2:-}"; shift 2 ;;
        --glyph-line-penalty) export CR3_KP_GLYPH_LINE_PENALTY="${2:-}"; shift 2 ;;
        --glyph-adj-penalty) export CR3_KP_GLYPH_ADJ_PENALTY="${2:-}"; shift 2 ;;
        --min-space-ratio) export CR3_KP_MIN_SPACE_RATIO="${2:-}"; shift 2 ;;
        *) ARGS+=("$1"); shift ;;
    esac
done
cd "$INSTALL_DIR/koreader"
exec ./luajit "$CURDIR/tools/knuth-plass/latency.lua" "${ARGS[@]}"
