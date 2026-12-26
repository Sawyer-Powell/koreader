#!/usr/bin/env python3
"""Extract spacing and runt-line metrics from rendered page PNGs.

Run under a Python with pillow + numpy (e.g. `nix-shell -p python3Packages.pillow python3Packages.numpy --run ...`).
"""
import argparse
import glob
import json
import math
import os
import statistics
import sys

import numpy as np
from PIL import Image


def analyze_page(path, header_crop=45):
    img = Image.open(path).convert("L")
    arr = np.asarray(img)
    h, w = arr.shape
    ink = arr < 128

    # Find text lines from horizontal ink projection; merge rows separated by <= 2 blank rows.
    row_counts = ink.sum(axis=1)
    lines = []
    in_line = False
    start = last = 0
    for y in range(header_crop, h):
        if row_counts[y] > 2:
            if not in_line:
                start = y
                in_line = True
            last = y
        elif in_line and y - last > 2:
            lines.append((start, last))
            in_line = False
    if in_line:
        lines.append((start, last))

    gaps = []              # all word-gap widths (px) across body lines
    per_line_max_gap = []
    per_line_stats = []
    line_widths = []
    short_lines = []       # lines much shorter than the text column
    naked_short_gaps = []  # gaps on short/left-aligned lines (natural baseline)
    body_lines = 0
    text_left = w
    text_right = 0
    parsed_lines = []

    for (y0, y1) in lines:
        if y1 - y0 < 6:
            continue
        band = ink[y0:y1 + 1, :]
        col = band.any(axis=0)
        xs = np.flatnonzero(col)
        if xs.size == 0:
            continue
        x0, x1 = int(xs[0]), int(xs[-1])
        width = x1 - x0 + 1
        # Ignore very wide/tall headings? Keep body line metrics only for typical line heights.
        line_h = y1 - y0 + 1
        if line_h > 27:
            continue
        text_left = min(text_left, x0)
        text_right = max(text_right, x1)
        parsed_lines.append((y0, y1, x0, x1, width))

    column_width = max(1, text_right - text_left + 1)
    for (y0, y1, x0, x1, width) in parsed_lines:
        body_lines += 1
        line_widths.append(width / column_width)
        # Word gaps: runs of >=4 blank columns between first and last ink.
        band = ink[y0:y1 + 1, x0:x1 + 1]
        col = band.any(axis=0)
        # compute blank runs
        blank = ~col
        # run-length encode blank runs
        padded = np.concatenate(([False], blank, [False]))
        starts = np.flatnonzero(~padded[:-1] & padded[1:])
        ends = np.flatnonzero(padded[:-1] & ~padded[1:])
        line_gaps = [int(e - s) for s, e in zip(starts, ends) if (e - s) >= 4]
        if line_gaps:
            gaps.extend(line_gaps)
            per_line_max_gap.append(max(line_gaps))
            lmean = statistics.mean(line_gaps)
            lstd = statistics.pstdev(line_gaps) if len(line_gaps) > 1 else 0.0
            stats = {
                "y": y0, "width_fraction": round(width / column_width, 4),
                "spaces": len(line_gaps), "gap_min_px": min(line_gaps),
                "gap_mean_px": round(lmean, 3), "gap_max_px": max(line_gaps),
                "gap_std_px": round(lstd, 3),
                "gap_range_px": max(line_gaps) - min(line_gaps),
                "gap_cv": round(lstd / lmean, 4) if lmean else 0.0,
                "gaps": line_gaps,
            }
        else:
            per_line_max_gap.append(0)
            stats = {
                "y": y0, "width_fraction": round(width / column_width, 4),
                "spaces": 0, "gap_min_px": 0, "gap_mean_px": 0.0,
                "gap_max_px": 0, "gap_std_px": 0.0, "gap_range_px": 0,
                "gap_cv": 0.0, "gaps": [],
            }
        per_line_stats.append(stats)
        if width < 0.55 * column_width:
            short_lines.append(width / column_width)
            naked_short_gaps.extend(line_gaps)

    def pct(values, p):
        if not values:
            return 0.0
        s = sorted(values)
        idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * p))))
        return float(s[idx])

    median_gap = statistics.median(gaps) if gaps else 0.0
    mean_gap = statistics.mean(gaps) if gaps else 0.0
    std_gap = statistics.pstdev(gaps) if len(gaps) > 1 else 0.0
    overstretched_lines = sum(1 for g in per_line_max_gap if g > 20)
    extreme_lines = sum(1 for g in per_line_max_gap if g > 30)
    spaced_lines = [ls for ls in per_line_stats if ls["spaces"] > 0]
    within_std_mean = statistics.mean([ls["gap_std_px"] for ls in spaced_lines]) if spaced_lines else 0.0
    within_cv_mean = statistics.mean([ls["gap_cv"] for ls in spaced_lines]) if spaced_lines else 0.0
    line_mean_std = statistics.pstdev([ls["gap_mean_px"] for ls in spaced_lines]) if len(spaced_lines) > 1 else 0.0
    # Consecutive over-stretched lines (max word gap > 20 px).
    runs = []
    run = 0
    for g in per_line_max_gap:
        if g > 20:
            run += 1
        elif run:
            runs.append(run); run = 0
    if run:
        runs.append(run)
    consecutive_pairs = sum(max(0, r - 1) for r in runs)
    return {
        "file": path,
        "page": int(os.path.splitext(os.path.basename(path))[0].split("_p")[-1]),
        "body_lines": body_lines,
        "column_width_px": column_width,
        "line_width_fraction_mean": round(statistics.mean(line_widths), 4) if line_widths else 0,
        "short_lines_lt55pct": len(short_lines),
        "short_line_width_mean": round(statistics.mean(short_lines), 4) if short_lines else 0,
        "severe_runts_lt35pct": sum(1 for v in short_lines if v < 0.35),
        "word_gaps": len(gaps),
        "gap_median_px": round(median_gap, 3),
        "gap_mean_px": round(mean_gap, 3),
        "gap_std_px": round(std_gap, 3),
        "gap_p90_px": round(pct(gaps, 0.90), 3),
        "gap_p95_px": round(pct(gaps, 0.95), 3),
        "gap_max_px": max(gaps) if gaps else 0,
        "overstretched_lines_gt20px": overstretched_lines,
        "extreme_gap_lines_gt30px": extreme_lines,
        "overstretched_runs": len([r for r in runs if r >= 2]),
        "max_consecutive_overstretched": max(runs, default=0),
        "consecutive_overstretched_pairs": consecutive_pairs,
        "within_line_gap_std_mean_px": round(within_std_mean, 3),
        "within_line_gap_cv_mean": round(within_cv_mean, 4),
        "line_mean_gap_std_px": round(line_mean_std, 3),
        "natural_short_line_gap_median_px": round(statistics.median(naked_short_gaps), 3) if naked_short_gaps else 0.0,
        "line_stats": per_line_stats,
    }


def aggregate(pages):
    total_lines = sum(p["body_lines"] for p in pages)
    total_short = sum(p["short_lines_lt55pct"] for p in pages)
    total_severe = sum(p["severe_runts_lt35pct"] for p in pages)
    total_gaps = sum(p["word_gaps"] for p in pages)
    total_over = sum(p["overstretched_lines_gt20px"] for p in pages)
    total_extreme = sum(p["extreme_gap_lines_gt30px"] for p in pages)
    total_pairs = sum(p["consecutive_overstretched_pairs"] for p in pages)
    total_runs = sum(p["overstretched_runs"] for p in pages)
    # weighted approximations from per-page summary
    def wmean(key, weight_key):
        denom = sum(p[weight_key] for p in pages)
        return sum(p[key] * p[weight_key] for p in pages) / denom if denom else 0.0
    return {
        "pages": len(pages),
        "body_lines": total_lines,
        "short_lines_lt55pct": total_short,
        "short_line_rate_pct": round(100.0 * total_short / total_lines, 2) if total_lines else 0,
        "severe_runts_lt35pct": total_severe,
        "severe_runt_rate_pct": round(100.0 * total_severe / total_lines, 2) if total_lines else 0,
        "word_gaps": total_gaps,
        "gap_median_px": round(statistics.median([p["gap_median_px"] for p in pages if p["word_gaps"]]), 3) if any(p["word_gaps"] for p in pages) else 0,
        "gap_p95_px_mean": round(wmean("gap_p95_px", "word_gaps"), 3),
        "gap_max_px": max((p["gap_max_px"] for p in pages), default=0),
        "overstretched_lines_gt20px": total_over,
        "overstretched_line_rate_pct": round(100.0 * total_over / total_lines, 2) if total_lines else 0,
        "extreme_gap_lines_gt30px": total_extreme,
        "extreme_gap_line_rate_pct": round(100.0 * total_extreme / total_lines, 2) if total_lines else 0,
        "consecutive_overstretched_pairs": total_pairs,
        "overstretched_runs_ge2": total_runs,
        "within_line_gap_std_mean_px": round(statistics.mean([p["within_line_gap_std_mean_px"] for p in pages]), 3) if pages else 0.0,
        "within_line_gap_cv_mean": round(statistics.mean([p["within_line_gap_cv_mean"] for p in pages]), 4) if pages else 0.0,
        "line_mean_gap_std_mean_px": round(statistics.mean([p["line_mean_gap_std_px"] for p in pages]), 3) if pages else 0.0,
        "natural_short_line_gap_median_px": round(statistics.median([p["natural_short_line_gap_median_px"] for p in pages if p["natural_short_line_gap_median_px"]]), 3) if pages else 0.0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+", help="PNG files or globs")
    ap.add_argument("--out", help="write JSON results here")
    ap.add_argument("--header-crop", type=int, default=45)
    args = ap.parse_args()
    files = []
    for pattern in args.paths:
        matches = sorted(glob.glob(pattern))
        if not matches:
            matches = [pattern]
        files.extend(matches)
    pages = [analyze_page(f, args.header_crop) for f in files]
    result = {"aggregate": aggregate(pages), "pages": pages}
    text = json.dumps(result, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
