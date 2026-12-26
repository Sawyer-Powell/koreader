#!/usr/bin/env python3
"""Analyze CR3_KP_STATS_PATH JSONL layout diagnostics.

Each line record is one justified non-last line emitted by crengine's formatter:
actual/natural word-space advances in pixels, optional distributed tracking,
and the line text. Ratios are actual_space_px / natural_space_px.
"""
import argparse
import json
import math
import statistics


def percentile(values, p):
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * p))))
    return float(s[idx])


def analyze_records(records):
    lines = []
    by_para = {}
    last_line_widths = []   # ragged final lines of justified paragraphs
    for rec in records:
        is_last = rec.get("last", 0)
        align = rec.get("align", 4)          # LTEXT_ALIGN_WIDTH == 4
        para_align = rec.get("para_align", 4)
        usable_width = rec.get("usable_width", 0)
        if is_last:
            if para_align == 4 and align != 4 and usable_width > 0:
                last_line_widths.append(rec.get("line_width", 0) / usable_width)
            continue
        if align != 4 or para_align != 4:
            continue
        nat = rec.get("natural_spaces") or []
        act = rec.get("actual_spaces") or []
        pairs = [(a, n) for a, n in zip(act, nat) if n > 0]
        if not pairs:
            continue
        ratios = [a / n for a, n in pairs]
        mean_ratio = statistics.mean(ratios)
        std_ratio = statistics.pstdev(ratios) if len(ratios) > 1 else 0.0
        line = {
            "para": rec.get("para"),
            "line": rec.get("line"),
            "first": rec.get("first", 0),
            "words": rec.get("word_count", 0),
            "line_width": rec.get("line_width", 0),
            "gaps": len(ratios),
            "natural_total": rec.get("natural_total", sum(nat)),
            "actual_total": rec.get("actual_total", sum(act)),
            "mean_ratio": mean_ratio,
            "std_ratio": std_ratio,
            "cv_ratio": std_ratio / mean_ratio if mean_ratio else 0.0,
            "min_ratio": min(ratios),
            "max_ratio": max(ratios),
            "min_abs_dev": min(abs(r - 1.0) for r in ratios),
            "mean_abs_dev": statistics.mean(abs(r - 1.0) for r in ratios),
            "max_abs_dev": max(abs(r - 1.0) for r in ratios),
            "mean_ratio_dev": abs(mean_ratio - 1.0),
            "tracking_px": rec.get("tracking_px", 0),
            "tracking_words": rec.get("tracking_words", 0),
            "tracking_points": rec.get("tracking_points", 0),
            "text": rec.get("text", ""),
        }
        lines.append(line)
        by_para.setdefault(line["para"], []).append(line)

    # Paragraph-level ordering and adjacent line differences.
    adj_abs_diffs = []
    paragraph_stds = []
    paragraph_cvs = []
    paragraph_ranges = []
    loose_run_pairs = 0
    loose_runs_ge2 = 0
    max_loose_run = 0
    for para, plines in by_para.items():
        plines.sort(key=lambda x: x["line"])
        means = [x["mean_ratio"] for x in plines]
        if len(means) > 1:
            diffs = [abs(means[i] - means[i - 1]) for i in range(1, len(means))]
            adj_abs_diffs.extend(diffs)
            pstd = statistics.pstdev(means)
            pmean = statistics.mean(means)
            paragraph_stds.append(pstd)
            paragraph_cvs.append(pstd / pmean if pmean else 0.0)
            paragraph_ranges.append(max(means) - min(means))
            # Consecutive loose lines (mean ratio above 1.25).
            run = 0
            runs = []
            for m in means:
                if m > 1.25:
                    run += 1
                elif run:
                    runs.append(run); run = 0
            if run:
                runs.append(run)
            loose_run_pairs += sum(max(0, r - 1) for r in runs)
            loose_runs_ge2 += sum(1 for r in runs if r >= 2)
            if runs:
                max_loose_run = max(max_loose_run, max(runs))

    all_means = [x["mean_ratio"] for x in lines]
    all_ratios = []
    all_line_max_ratios = []
    for rec in records:
        is_last = rec.get("last", 0)
        align = rec.get("align", 4)
        para_align = rec.get("para_align", 4)
        if is_last or align != 4 or para_align != 4:
            continue
        nat = rec.get("natural_spaces") or []
        act = rec.get("actual_spaces") or []
        ratios = [a / n for a, n in zip(act, nat) if n > 0]
        if ratios:
            all_ratios.extend(ratios)
            all_line_max_ratios.append(max(ratios))

    def pct_lines(pred):
        return 100.0 * sum(1 for x in lines if pred(x)) / len(lines) if lines else 0.0

    summary = {
        "lines": len(lines),
        "paragraphs": len(by_para),
        "word_gaps": len(all_ratios),
        "ratio_mean": round(statistics.mean(all_means), 4) if all_means else 0,
        "line_mean_ratio_std": round(statistics.pstdev(all_means), 4) if len(all_means) > 1 else 0,
        "line_mean_ratio_cv": round(statistics.pstdev(all_means) / statistics.mean(all_means), 4) if all_means and statistics.mean(all_means) else 0,
        "line_mean_ratio_min": round(min(all_means), 4) if all_means else 0,
        "line_mean_ratio_p05": round(percentile(all_means, 0.05), 4),
        "line_mean_ratio_p50": round(percentile(all_means, 0.50), 4),
        "line_mean_ratio_p95": round(percentile(all_means, 0.95), 4),
        "line_mean_ratio_max": round(max(all_means), 4) if all_means else 0,
        "within_line_ratio_std_mean": round(statistics.mean([x["std_ratio"] for x in lines]), 4) if lines else 0,
        "within_line_ratio_cv_mean": round(statistics.mean([x["cv_ratio"] for x in lines]), 4) if lines else 0,
        "max_gap_ratio_max": round(max(x["max_ratio"] for x in lines), 4) if lines else 0,
        "max_abs_stretch_ratio": round(max(x["max_ratio"] - 1.0 for x in lines), 4) if lines else 0,
        "max_abs_shrink_ratio": round(max(1.0 - x["min_ratio"] for x in lines), 4) if lines else 0,
        "line_pct_outside_0.85_1.15": round(pct_lines(lambda x: x["mean_ratio"] < 0.85 or x["mean_ratio"] > 1.15), 2),
        "line_pct_outside_0.80_1.25": round(pct_lines(lambda x: x["mean_ratio"] < 0.80 or x["mean_ratio"] > 1.25), 2),
        "line_pct_outside_0.70_1.40": round(pct_lines(lambda x: x["mean_ratio"] < 0.70 or x["mean_ratio"] > 1.40), 2),
        "line_pct_mean_ratio_gt_1.25": round(pct_lines(lambda x: x["mean_ratio"] > 1.25), 2),
        "line_pct_mean_ratio_gt_1.50": round(pct_lines(lambda x: x["mean_ratio"] > 1.50), 2),
        "line_pct_mean_ratio_lt_0.75": round(pct_lines(lambda x: x["mean_ratio"] < 0.75), 2),
        "adjacent_line_mean_ratio_absdiff_mean": round(statistics.mean(adj_abs_diffs), 4) if adj_abs_diffs else 0,
        "adjacent_line_mean_ratio_absdiff_p95": round(percentile(adj_abs_diffs, 0.95), 4),
        "adjacent_line_mean_ratio_absdiff_max": round(max(adj_abs_diffs), 4) if adj_abs_diffs else 0,
        "paragraph_line_ratio_std_mean": round(statistics.mean(paragraph_stds), 4) if paragraph_stds else 0,
        "paragraph_line_ratio_cv_mean": round(statistics.mean(paragraph_cvs), 4) if paragraph_cvs else 0,
        "paragraph_line_ratio_range_mean": round(statistics.mean(paragraph_ranges), 4) if paragraph_ranges else 0,
        "loose_run_pairs_gt1.25": loose_run_pairs,
        "loose_runs_ge2_gt1.25": loose_runs_ge2,
        "max_loose_run_gt1.25": max_loose_run,
        "tracking_lines": sum(1 for x in lines if x["tracking_words"] > 0),
        "tracking_line_pct": round(100.0 * sum(1 for x in lines if x["tracking_words"] > 0) / len(lines), 2) if lines else 0,
        "tracking_px_min": min((x["tracking_px"] for x in lines), default=0),
        "tracking_px_max": max((x["tracking_px"] for x in lines), default=0),
        "tracking_px_mean_all_lines": round(statistics.mean([x["tracking_px"] for x in lines]), 3) if lines else 0,
        "tracking_px_p95_abs": round(percentile([abs(x["tracking_px"]) for x in lines], 0.95), 3),
        "gap_ratio_p95": round(percentile(all_ratios, 0.95), 4),
        "gap_ratio_max": round(max(all_ratios), 4) if all_ratios else 0,
        "line_max_gap_ratio_mean": round(statistics.mean(all_line_max_ratios), 4) if all_line_max_ratios else 0,
        "line_max_gap_ratio_p95": round(percentile(all_line_max_ratios, 0.95), 4),
        "line_mean_abs_dev_from_1": round(statistics.mean([abs(x["mean_ratio"] - 1.0) for x in lines]), 4) if lines else 0,
        "last_lines": len(last_line_widths),
        "last_line_width_fraction_mean": round(statistics.mean(last_line_widths), 4) if last_line_widths else 0,
        "last_lines_lt55pct": sum(1 for v in last_line_widths if v < 0.55),
        "last_line_lt55pct_rate": round(100.0 * sum(1 for v in last_line_widths if v < 0.55) / len(last_line_widths), 2) if last_line_widths else 0,
        "last_lines_lt35pct": sum(1 for v in last_line_widths if v < 0.35),
        "last_line_lt35pct_rate": round(100.0 * sum(1 for v in last_line_widths if v < 0.35) / len(last_line_widths), 2) if last_line_widths else 0,
    }
    return {"summary": summary, "lines": lines, "last_line_widths": last_line_widths}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out", help="write JSON results here")
    ap.add_argument("--per-line", action="store_true", help="include per-line records in output")
    args = ap.parse_args()
    records = []
    for path in args.paths:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
    result = analyze_records(records)
    if not args.per_line:
        result = {"summary": result["summary"]}
    text = json.dumps(result, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
