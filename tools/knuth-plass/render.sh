#!/usr/bin/env bash
# Build (if needed) and run the headless crengine render harness for KOReader.
#
# Usage:
#   tools/knuth-plass/render.sh --mode 0|1|2 --out DIR [--pages 12,13,14] ...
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
cd "$INSTALL_DIR/koreader"
exec ./luajit "$CURDIR/tools/knuth-plass/render.lua" "$@"
