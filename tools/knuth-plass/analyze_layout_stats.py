#!/usr/bin/env python3
"""Analyze CR3_KP_STATS_PATH JSONL layout diagnostics.

Measures justified-line natural-space ratios, within-line spacing variance,
adjacent-line deltas/fitness-class jumps, loose/tight runs, vertical
whitespace alignment proxy (rivers), last-line runts/hyphenation, tracking,
and per-page worst cases. Ratios are actual/natural word-space advances.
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


def quantiles(values):
    if not values:
        return {}
    return {
        "min": round(min(values), 4),
        "p01": round(percentile(values, 0.01), 4),
        "p05": round(percentile(values, 0.05), 4),
        "p10": round(percentile(values, 0.10), 4),
        "p25": round(percentile(values, 0.25), 4),
        "p50": round(percentile(values, 0.50), 4),
        "p75": round(percentile(values, 0.75), 4),
        "p90": round(percentile(values, 0.90), 4),
        "p95": round(percentile(values, 0.95), 4),
        "p99": round(percentile(values, 0.99), 4),
        "max": round(max(values), 4),
    }


def ratio_histogram(values):
    edges = [
        ("lt0.60", lambda v: v < 0.60),
        ("0.60_0.70", lambda v: 0.60 <= v < 0.70),
        ("0.70_0.80", lambda v: 0.70 <= v < 0.80),
        ("0.80_0.90", lambda v: 0.80 <= v < 0.90),
        ("0.90_1.10", lambda v: 0.90 <= v < 1.10),
        ("1.10_1.25", lambda v: 1.10 <= v < 1.25),
        ("1.25_1.40", lambda v: 1.25 <= v < 1.40),
        ("1.40_1.60", lambda v: 1.40 <= v < 1.60),
        ("1.60_2.00", lambda v: 1.60 <= v < 2.00),
        ("ge2.00", lambda v: v >= 2.00),
    ]
    total = len(values) or 1
    out = {}
    for name, pred in edges:
        count = sum(1 for v in values if pred(v))
        out[name] = {"count": count, "pct": round(100.0 * count / total, 2)}
    return out


def fitness_class(ratio):
    # Mirrors optimalLineFitnessForSpace(): signed deviation from natural
    # space width, thresholds -0.25 / +0.25 / +0.60.
    dev = ratio - 1.0
    if dev < -0.25:
        return 0  # tight
    if dev <= 0.25:
        return 1  # normal
    if dev <= 0.60:
        return 2  # loose
    return 3      # very loose


def runs_for(values, pred):
    runs = []
    run = 0
    for v in values:
        if pred(v):
            run += 1
        elif run:
            runs.append(run)
            run = 0
    if run:
        runs.append(run)
    return runs


def linear_slope(values):
    n = len(values)
    if n < 2:
        return 0.0
    xm = (n - 1) / 2.0
    ym = sum(values) / n
    num = sum((i - xm) * (v - ym) for i, v in enumerate(values))
    den = sum((i - xm) ** 2 for i in range(n))
    return num / den if den else 0.0


def analyze_records(records, shrink_pct=50.0, stretch_pct=75.0):
    lines = []
    by_para = {}
    all_para_lines = {}
    last_line_rows = []
    greedy_fallback_paras = set()
    all_ratios = []
    all_line_max_ratios = []
    line_pages = {}
    fallback_left_lines = 0
    fallback_left_paras = set()
    fallback_left_pages = {}

    for rec in records:
        page = rec.get("page", 0)
        is_last = rec.get("last", 0)
        align = rec.get("align", 4)
        para_align = rec.get("para_align", 4)
        usable_width = rec.get("usable_width", 0)
        para = rec.get("para")
        if rec.get("greedy_fallback"):
            greedy_fallback_paras.add(para)
        line_no = rec.get("line", 0)
        ends_hyph = rec.get("ends_hyphenated", 0)
        from_hyph = rec.get("from_hyphenation", 0)
        if para_align == 4:
            all_para_lines.setdefault(para, []).append({
                "line": line_no, "last": is_last, "align": align,
                "ends_hyphenated": ends_hyph, "from_hyphenation": from_hyph,
                "page": page, "word_count": rec.get("word_count", 0),
                "line_width": rec.get("line_width", 0),
                "usable_width": usable_width,
            })
        if para_align == 4 and align != 4 and not is_last:
            fallback_left_lines += 1
            fallback_left_paras.add(para)
            fallback_left_pages[page] = fallback_left_pages.get(page, 0) + 1
        if is_last:
            if para_align == 4 and align != 4 and usable_width > 0:
                last_line_rows.append({
                    "page": page, "para": para, "line": line_no,
                    "width_fraction": rec.get("line_width", 0) / usable_width,
                    "word_count": rec.get("word_count", 0),
                    "from_hyphenation": from_hyph,
                    "text": rec.get("text", ""),
                })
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
        centers = rec.get("space_centers") or []
        nat_total_line = rec.get("natural_total", sum(nat))
        act_total_line = rec.get("actual_total", sum(act))
        diff_total = act_total_line - nat_total_line
        if diff_total < 0:
            shrink_cap = nat_total_line * shrink_pct / 100.0
            lsar = diff_total / shrink_cap if shrink_cap > 0 else -2.0
        else:
            stretch_cap = nat_total_line * stretch_pct / 100.0
            lsar = diff_total / stretch_cap if stretch_cap > 0 else 2.0
        line = {
            "page": page, "para": para, "line": line_no,
            "first": rec.get("first", 0),
            "words": rec.get("word_count", 0),
            "line_width": rec.get("line_width", 0),
            "usable_width": usable_width,
            "from_hyphenation": from_hyph,
            "ends_hyphenated": ends_hyph,
            "gaps": len(ratios),
            "natural_total": rec.get("natural_total", sum(nat)),
            "actual_total": rec.get("actual_total", sum(act)),
            "mean_ratio": mean_ratio,
            "lsar": lsar,
            "lsar_abs": abs(lsar),
            "std_ratio": std_ratio,
            "std_px": statistics.pstdev(act) if len(act) > 1 else 0.0,
            "cv_ratio": std_ratio / mean_ratio if mean_ratio else 0.0,
            "min_ratio": min(ratios),
            "max_ratio": max(ratios),
            "mean_abs_dev": statistics.mean(abs(r - 1.0) for r in ratios),
            "max_abs_dev": max(abs(r - 1.0) for r in ratios),
            "tracking_px": rec.get("tracking_px", 0),
            "tracking_words": rec.get("tracking_words", 0),
            "tracking_points": rec.get("tracking_points", 0),
            "centers": centers,
            "text": rec.get("text", ""),
        }
        lines.append(line)
        all_ratios.extend(ratios)
        all_line_max_ratios.append(max(ratios))
        by_para.setdefault(para, []).append(line)
        line_pages.setdefault(page, []).append(line)

    # Adjacent-line deltas, fitness-class jumps, loose/tight runs, rivers.
    adj_abs_diffs = []
    adj_class_jumps = []
    adjacent_same_class = 0
    adjacent_pairs = 0
    loose_run_pairs = 0
    loose_runs_ge2 = 0
    max_loose_run = 0
    tight_run_pairs = 0
    tight_runs_ge2 = 0
    max_tight_run = 0
    river_match_fracs = []
    river_nearest_dist = []
    river_pairs = 0
    paragraph_stds = []
    paragraph_cvs = []
    paragraph_ranges = []
    class_counts = [0, 0, 0, 0]
    arms_paras = []
    max_adj_lsar_paras = []
    slope_paras = []
    drift_first_last_paras = []
    range_lsar_paras = []
    window3_range_paras = []
    window5_range_paras = []
    between_frac_paras = []
    page_lsar = {}
    for para, plines in by_para.items():
        plines.sort(key=lambda x: x["line"])
        means = [x["mean_ratio"] for x in plines]
        classes = [fitness_class(m) for m in means]
        for c in classes:
            class_counts[c] += 1
        if len(means) > 1:
            diffs = [abs(means[i] - means[i - 1]) for i in range(1, len(means))]
            adj_abs_diffs.extend(diffs)
            for i in range(1, len(means)):
                adjacent_pairs += 1
                dj = abs(classes[i] - classes[i - 1])
                adj_class_jumps.append(dj)
                if dj == 0:
                    adjacent_same_class += 1
            pstd = statistics.pstdev(means)
            pmean = statistics.mean(means)
            paragraph_stds.append(pstd)
            paragraph_cvs.append(pstd / pmean if pmean else 0.0)
            paragraph_ranges.append(max(means) - min(means))
            lr = runs_for(means, lambda v: v > 1.25)
            loose_run_pairs += sum(max(0, r - 1) for r in lr)
            loose_runs_ge2 += sum(1 for r in lr if r >= 2)
            if lr:
                max_loose_run = max(max_loose_run, max(lr))
            tr = runs_for(means, lambda v: v < 0.80)
            tight_run_pairs += sum(max(0, r - 1) for r in tr)
            tight_runs_ge2 += sum(1 for r in tr if r >= 2)
            if tr:
                max_tight_run = max(max_tight_run, max(tr))
        # LSAR local/regional homogeneity metrics (Verna, DocEng 2025).
        lsars = [x["lsar"] for x in plines]
        if len(lsars) >= 2:
            lsdiffs = [lsars[i] - lsars[i - 1] for i in range(1, len(lsars))]
            arms_paras.append((sum(d * d for d in lsdiffs) / len(lsdiffs)) ** 0.5)
            max_adj_lsar_paras.append(max(abs(d) for d in lsdiffs))
        if len(lsars) >= 3:
            slope_paras.append(linear_slope(lsars))
            third = max(1, len(lsars) // 3)
            drift_first_last_paras.append(
                    statistics.mean(lsars[-third:]) - statistics.mean(lsars[:third]))
            range_lsar_paras.append(max(lsars) - min(lsars))
        for wsize, dest in ((3, window3_range_paras), (5, window5_range_paras)):
            if len(lsars) >= wsize:
                wmeans = [statistics.mean(lsars[i:i + wsize])
                          for i in range(len(lsars) - wsize + 1)]
                dest.append(max(wmeans) - min(wmeans))
        if len(lsars) >= 4:
            wsize = 3
            wmeans = [statistics.mean(lsars[i:i + wsize])
                      for i in range(len(lsars) - wsize + 1)]
            within = statistics.mean(
                    statistics.pvariance(lsars[i:i + wsize])
                    for i in range(len(lsars) - wsize + 1))
            between = statistics.pvariance(wmeans)
            if within + between > 0:
                between_frac_paras.append(between / (within + between))
        for x in plines:
            page_lsar.setdefault(x["page"], []).append(x)
        # Vertical whitespace alignment proxy: do gap centers of adjacent
        # justified lines line up within a tolerance?
        for i in range(1, len(plines)):
            ca = plines[i - 1]["centers"]
            cb = plines[i]["centers"]
            if not ca or not cb:
                continue
            width = max(plines[i]["usable_width"], plines[i - 1]["usable_width"], 1)
            tol = max(2.0, width * 0.006)
            matched = 0
            nearest_sum = 0.0
            for xa in ca:
                d = min(abs(xa - xb) for xb in cb)
                nearest_sum += d
                if d <= tol:
                    matched += 1
            river_pairs += 1
            river_match_fracs.append(matched / len(ca))
            river_nearest_dist.append(nearest_sum / len(ca))

    # Last-line / runt metrics
    last_widths = [r["width_fraction"] for r in last_line_rows]
    last_words = [r["word_count"] for r in last_line_rows]
    last_from_hyph = [r for r in last_line_rows if r["from_hyphenation"]]
    # Also infer hyphenation from previous line's ends_hyphenated in case
    # from_hyphenation was not set (needed for legacy greedy layout).
    prev_hyph_keys = set()
    for para, plines in all_para_lines.items():
        plines.sort(key=lambda x: x["line"])
        for i, row in enumerate(plines):
            if row["last"] and i > 0 and plines[i - 1]["ends_hyphenated"]:
                prev_hyph_keys.add((para, row["line"]))
    for row in last_line_rows:
        row["from_hyphenation_effective"] = bool(
                row["from_hyphenation"] or
                (row["para"], row["line"]) in prev_hyph_keys)
    inferred_hyph_last = sum(1 for r in last_line_rows if r["from_hyphenation_effective"])
    # Consecutive hyphenated line endings (all lines of justified paragraphs)
    consec_hyph_pairs = 0
    consec_hyph_runs = 0
    max_consec_hyph = 0
    for para, plines in all_para_lines.items():
        plines.sort(key=lambda x: x["line"])
        flags = [1 if x["ends_hyphenated"] else 0 for x in plines if not x["last"]]
        rr = runs_for(flags, lambda v: v == 1)
        consec_hyph_pairs += sum(max(0, r - 1) for r in rr)
        consec_hyph_runs += sum(1 for r in rr if r >= 2)
        if rr:
            max_consec_hyph = max(max_consec_hyph, max(rr))

    # Space-ratio distribution across lines / gaps
    all_means = [x["mean_ratio"] for x in lines]
    line_mean_q = quantiles(all_means)
    line_max_q = quantiles(all_line_max_ratios)
    gap_q = quantiles(all_ratios)
    within_stds = [x["std_ratio"] for x in lines]
    within_cvs = [x["cv_ratio"] for x in lines]

    def pct_lines(pred):
        return round(100.0 * sum(1 for x in lines if pred(x)) / len(lines), 2) if lines else 0.0

    # Per-page metrics
    page_metrics = {}
    for page, plines in line_pages.items():
        if not plines:
            continue
        means = [x["mean_ratio"] for x in plines]
        plsar = [x["lsar"] for x in plines]
        p_lsdiffs = [plsar[i] - plsar[i - 1] for i in range(1, len(plsar))
                     if plines[i]["para"] == plines[i - 1]["para"]]
        p_arms = (sum(d * d for d in p_lsdiffs) / len(p_lsdiffs)) ** 0.5 if p_lsdiffs else 0.0
        p_maxadj = max((abs(d) for d in p_lsdiffs), default=0.0)
        p_maxdev = max((abs(v) for v in plsar), default=0.0)
        p_wmeans = [statistics.mean(plsar[i:i + 3])
                    for i in range(max(0, len(plsar) - 2))]
        p_wrange = (max(p_wmeans) - min(p_wmeans)) if p_wmeans else 0.0
        page_metrics[page] = {
            "lines": len(plines),
            "mean_ratio": round(statistics.mean(means), 4),
            "line_std": round(statistics.pstdev(means), 4) if len(means) > 1 else 0.0,
            "line_cv": round(statistics.pstdev(means) / statistics.mean(means), 4) if len(means) > 1 and statistics.mean(means) else 0.0,
            "within_std_mean": round(statistics.mean([x["std_ratio"] for x in plines]), 4),
            "pct_outside_0.90_1.10": round(100.0 * sum(1 for x in plines if not (0.90 <= x["mean_ratio"] <= 1.10)) / len(plines), 2),
            "pct_outside_0.85_1.15": round(100.0 * sum(1 for x in plines if not (0.85 <= x["mean_ratio"] <= 1.15)) / len(plines), 2),
            "pct_outside_0.80_1.25": round(100.0 * sum(1 for x in plines if not (0.80 <= x["mean_ratio"] <= 1.25)) / len(plines), 2),
            "max_ratio": round(max(x["max_ratio"] for x in plines), 4),
            "min_ratio": round(min(x["min_ratio"] for x in plines), 4),
            "arms_lsar": round(p_arms, 4),
            "max_adj_lsar": round(p_maxadj, 4),
            "max_abs_lsar": round(p_maxdev, 4),
            "lsar_slope": round(linear_slope(plsar), 4),
            "window3_range_lsar": round(p_wrange, 4),
        }
    # Worst pages: prioritize local line variance / out-of-band / max ratio.
    worst_pages = sorted(
        [{"page": int(k), **v} for k, v in page_metrics.items() if v["lines"] >= 5],
        key=lambda p: (-(p.get("arms_lsar", 0) + p.get("max_adj_lsar", 0) +
                         p.get("line_std", 0) + p.get("pct_outside_0.80_1.25", 0) / 100.0)),
    )[:10]

    exp_vals = []
    exp_by_para = {}
    width_residuals = []
    for rec in records:
        if rec.get("para_align") == 4 and rec.get("align") == 4 and not rec.get("last"):
            ev = int(rec.get("glyph_expansion", 0) or 0)
            exp_vals.append(ev)
            exp_by_para.setdefault(rec.get("para"), []).append((rec.get("line", 0), ev))
            usable = rec.get("usable_width", 0)
            if usable:
                width_residuals.append(usable - rec.get("line_width", 0))
    exp_hist = {}
    for v in exp_vals:
        exp_hist[str(v)] = exp_hist.get(str(v), 0) + 1
    exp_adj_deltas = []
    for para, vals in exp_by_para.items():
        vals.sort(key=lambda x: x[0])
        for i in range(1, len(vals)):
            exp_adj_deltas.append(abs(vals[i][1] - vals[i-1][1]))
    exp_nonzero = sum(1 for v in exp_vals if v != 0)
    summary = {
        "lines": len(lines),
        "paragraphs": len(by_para),
        "word_gaps": len(all_ratios),
        "page_count_with_lines": len(page_metrics),
        "ratio_mean": round(statistics.mean(all_means), 4) if all_means else 0,
        "line_mean_ratio_std": round(statistics.pstdev(all_means), 4) if len(all_means) > 1 else 0,
        "line_mean_ratio_cv": round(statistics.pstdev(all_means) / statistics.mean(all_means), 4) if all_means and statistics.mean(all_means) else 0,
        "line_mean_ratio_quantiles": line_mean_q,
        "line_max_gap_ratio_quantiles": line_max_q,
        "gap_ratio_quantiles": gap_q,
        "line_mean_ratio_histogram": ratio_histogram(all_means),
        "gap_ratio_histogram": ratio_histogram(all_ratios),
        "within_line_ratio_std_mean": round(statistics.mean(within_stds), 4) if within_stds else 0,
        "within_line_gap_std_px_mean": round(statistics.mean([x["std_px"] for x in lines]), 3) if lines else 0,
        "within_line_gap_std_px_p95": round(percentile([x["std_px"] for x in lines], 0.95), 3),
        "within_line_ratio_std_p95": round(percentile(within_stds, 0.95), 4),
        "within_line_ratio_std_max": round(max(within_stds), 4) if within_stds else 0,
        "within_line_ratio_cv_mean": round(statistics.mean(within_cvs), 4) if within_cvs else 0,
        "within_line_equal_gap_pct": round(100.0 * sum(1 for x in lines if x["std_ratio"] == 0.0) / len(lines), 2) if lines else 0,
        "line_pct_inside_0.90_1.10": round(100.0 - pct_lines(lambda x: not (0.90 <= x["mean_ratio"] <= 1.10)), 2),
        "line_pct_outside_0.90_1.10": pct_lines(lambda x: not (0.90 <= x["mean_ratio"] <= 1.10)),
        "line_pct_inside_0.85_1.15": round(100.0 - pct_lines(lambda x: not (0.85 <= x["mean_ratio"] <= 1.15)), 2),
        "line_pct_outside_0.85_1.15": pct_lines(lambda x: not (0.85 <= x["mean_ratio"] <= 1.15)),
        "line_pct_inside_0.80_1.25": round(100.0 - pct_lines(lambda x: not (0.80 <= x["mean_ratio"] <= 1.25)), 2),
        "line_pct_outside_0.80_1.25": pct_lines(lambda x: not (0.80 <= x["mean_ratio"] <= 1.25)),
        "line_pct_inside_0.70_1.40": round(100.0 - pct_lines(lambda x: not (0.70 <= x["mean_ratio"] <= 1.40)), 2),
        "line_pct_outside_0.70_1.40": pct_lines(lambda x: not (0.70 <= x["mean_ratio"] <= 1.40)),
        "line_pct_outside_0.80_1.40": pct_lines(lambda x: not (0.80 <= x["mean_ratio"] <= 1.40)),
        "line_mean_abs_dev_from_1": round(statistics.mean([abs(x["mean_ratio"] - 1.0) for x in lines]), 4) if lines else 0,
        "tracking_lines": sum(1 for x in lines if x["tracking_words"] > 0),
        "tracking_line_pct": round(100.0 * sum(1 for x in lines if x["tracking_words"] > 0) / len(lines), 2) if lines else 0,
        "tracking_zero_line_pct": round(100.0 * sum(1 for x in lines if x["tracking_words"] == 0) / len(lines), 2) if lines else 0,
        "tracking_px_min": min((x["tracking_px"] for x in lines), default=0),
        "tracking_px_max": max((x["tracking_px"] for x in lines), default=0),
        "tracking_px_mean_all_lines": round(statistics.mean([x["tracking_px"] for x in lines]), 4) if lines else 0,
        "tracking_px_p95_abs": round(percentile([abs(x["tracking_px"]) for x in lines], 0.95), 3),
        "tracking_px_max_abs": max((abs(x["tracking_px"]) for x in lines), default=0),
        "glyph_expansion_lines": len(exp_vals),
        "glyph_expansion_nonzero_lines": exp_nonzero,
        "glyph_expansion_line_pct": round(100.0 * exp_nonzero / len(exp_vals), 2) if exp_vals else 0,
        "glyph_expansion_abs_mean_percent": round(statistics.mean([abs(v) / 10.0 for v in exp_vals]), 3) if exp_vals else 0,
        "glyph_expansion_max_abs_percent": round(max((abs(v) / 10.0 for v in exp_vals), default=0), 2),
        "glyph_expansion_histogram_milli": dict(sorted(exp_hist.items(), key=lambda kv: int(kv[0]))),
        "glyph_expansion_adjacent_pairs": len(exp_adj_deltas),
        "glyph_expansion_adjacent_changed_pairs": sum(1 for d in exp_adj_deltas if d > 0),
        "glyph_expansion_adjacent_changed_pct": round(100.0 * sum(1 for d in exp_adj_deltas if d > 0) / len(exp_adj_deltas), 2) if exp_adj_deltas else 0,
        "glyph_expansion_adjacent_mean_abs_percent": round(statistics.mean([d / 10.0 for d in exp_adj_deltas]), 3) if exp_adj_deltas else 0,
        "glyph_expansion_adjacent_max_abs_percent": round(max((d / 10.0 for d in exp_adj_deltas), default=0), 2),
        "justified_line_width_residual_abs_max": max((abs(x) for x in width_residuals), default=0),
        "justified_line_width_residual_nonzero": sum(1 for x in width_residuals if x != 0),
        "greedy_fallback_paragraphs": len(greedy_fallback_paras),
        "line_min_ratio_min": round(min((x["min_ratio"] for x in lines), default=0), 4),
        "line_min_ratio_max": round(max((x["min_ratio"] for x in lines), default=0), 4),
        "line_pct_min_ratio_below_0.75": round(100.0 * sum(1 for x in lines if x["min_ratio"] < 0.75) / len(lines), 2) if lines else 0,
        "line_pct_min_ratio_below_0.80": round(100.0 * sum(1 for x in lines if x["min_ratio"] < 0.80) / len(lines), 2) if lines else 0,
        "line_pct_min_ratio_below_0.85": round(100.0 * sum(1 for x in lines if x["min_ratio"] < 0.85) / len(lines), 2) if lines else 0,
        "gap_ratio_min": round(min(all_ratios), 4) if all_ratios else 0,
        "gap_ratio_max": round(max(all_ratios), 4) if all_ratios else 0,
        "left_align_fallback_lines": fallback_left_lines,
        "left_align_fallback_line_pct": round(100.0 * fallback_left_lines / (fallback_left_lines + len(lines)), 2) if (fallback_left_lines + len(lines)) else 0,
        "left_align_fallback_paragraphs": len(fallback_left_paras),
        "left_align_fallback_paragraph_pct": round(100.0 * len(fallback_left_paras) / (len(fallback_left_paras) + len(by_para)), 2) if (fallback_left_paras or by_para) else 0,
        "left_align_fallback_pages": fallback_left_pages,
        "fitness_class_counts": {"tight": class_counts[0], "normal": class_counts[1], "loose": class_counts[2], "very_loose": class_counts[3]},
        "fitness_class_pct": {
            "tight": round(100.0 * class_counts[0] / len(lines), 2) if lines else 0,
            "normal": round(100.0 * class_counts[1] / len(lines), 2) if lines else 0,
            "loose": round(100.0 * class_counts[2] / len(lines), 2) if lines else 0,
            "very_loose": round(100.0 * class_counts[3] / len(lines), 2) if lines else 0,
        },
        "adjacent_line_mean_ratio_absdiff_mean": round(statistics.mean(adj_abs_diffs), 4) if adj_abs_diffs else 0,
        "adjacent_line_mean_ratio_absdiff_quantiles": quantiles(adj_abs_diffs),
        "adjacent_same_fitness_class_pct": round(100.0 * adjacent_same_class / adjacent_pairs, 2) if adjacent_pairs else 0,
        "adjacent_fitness_class_jump_gt1_count": sum(1 for j in adj_class_jumps if j > 1),
        "adjacent_fitness_class_jump_any_count": sum(1 for j in adj_class_jumps if j > 0),
        "paragraph_line_ratio_std_mean": round(statistics.mean(paragraph_stds), 4) if paragraph_stds else 0,
        "paragraph_line_ratio_cv_mean": round(statistics.mean(paragraph_cvs), 4) if paragraph_cvs else 0,
        "paragraph_line_ratio_range_mean": round(statistics.mean(paragraph_ranges), 4) if paragraph_ranges else 0,
        "loose_run_pairs_gt1.25": loose_run_pairs,
        "loose_runs_ge2_gt1.25": loose_runs_ge2,
        "max_loose_run_gt1.25": max_loose_run,
        "tight_run_pairs_lt0.80": tight_run_pairs,
        "tight_runs_ge2_lt0.80": tight_runs_ge2,
        "max_tight_run_lt0.80": max_tight_run,
        "river_pairs_analyzed": river_pairs,
        "river_adjacent_gap_match_pct_mean": round(100.0 * statistics.mean(river_match_fracs), 2) if river_match_fracs else 0,
        "river_adjacent_gap_match_pct_p95": round(100.0 * percentile(river_match_fracs, 0.95), 2),
        "river_nearest_center_dist_mean_px": round(statistics.mean(river_nearest_dist), 3) if river_nearest_dist else 0,
        "river_nearest_center_dist_p95_px": round(percentile(river_nearest_dist, 0.95), 3),
        "last_lines": len(last_line_rows),
        "last_line_width_fraction_mean": round(statistics.mean(last_widths), 4) if last_widths else 0,
        "last_line_width_fraction_quantiles": quantiles(last_widths),
        "last_lines_lt55pct": sum(1 for v in last_widths if v < 0.55),
        "last_line_lt55pct_rate": round(100.0 * sum(1 for v in last_widths if v < 0.55) / len(last_widths), 2) if last_widths else 0,
        "last_lines_lt35pct": sum(1 for v in last_widths if v < 0.35),
        "last_line_lt35pct_rate": round(100.0 * sum(1 for v in last_widths if v < 0.35) / len(last_widths), 2) if last_widths else 0,
        "last_lines_lt25pct": sum(1 for v in last_widths if v < 0.25),
        "last_line_lt25pct_rate": round(100.0 * sum(1 for v in last_widths if v < 0.25) / len(last_widths), 2) if last_widths else 0,
        "last_line_words_mean": round(statistics.mean(last_words), 2) if last_words else 0,
        "last_line_words_p50": percentile(last_words, 0.50),
        "last_line_words_p95": percentile(last_words, 0.95),
        "last_lines_le2_words": sum(1 for w in last_words if w <= 2),
        "last_line_le2_words_rate": round(100.0 * sum(1 for w in last_words if w <= 2) / len(last_words), 2) if last_words else 0,
        "last_lines_le4_words": sum(1 for w in last_words if w <= 4),
        "last_line_le4_words_rate": round(100.0 * sum(1 for w in last_words if w <= 4) / len(last_words), 2) if last_words else 0,
        "last_lines_from_hyphenation": inferred_hyph_last,
        "last_line_from_hyphenation_rate": round(100.0 * inferred_hyph_last / len(last_line_rows), 2) if last_line_rows else 0,
        "last_lines_short35_from_hyphenation": sum(1 for r in last_line_rows if r["width_fraction"] < 0.35 and r["from_hyphenation_effective"]),
        "last_lines_short55_from_hyphenation": sum(1 for r in last_line_rows if r["width_fraction"] < 0.55 and r["from_hyphenation_effective"]),
        "consecutive_hyphenated_line_pairs": consec_hyph_pairs,
        "consecutive_hyphenated_runs_ge2": consec_hyph_runs,
        "max_consecutive_hyphenated_lines": max_consec_hyph,
        "arms_lsar_mean": round(statistics.mean(arms_paras), 4) if arms_paras else 0,
        "arms_lsar_median": round(statistics.median(arms_paras), 4) if arms_paras else 0,
        "arms_lsar_p95": round(percentile(arms_paras, 0.95), 4),
        "arms_lsar_max": round(max(arms_paras), 4) if arms_paras else 0,
        "max_adj_lsar_mean": round(statistics.mean(max_adj_lsar_paras), 4) if max_adj_lsar_paras else 0,
        "max_adj_lsar_p95": round(percentile(max_adj_lsar_paras, 0.95), 4),
        "max_adj_lsar_max": round(max(max_adj_lsar_paras), 4) if max_adj_lsar_paras else 0,
        "lsar_max_abs_p95_lines": round(percentile([x["lsar_abs"] for x in lines], 0.95), 4),
        "lsar_max_abs_max_lines": round(max((x["lsar_abs"] for x in lines), default=0), 4),
        "lsar_slope_abs_mean": round(statistics.mean([abs(v) for v in slope_paras]), 4) if slope_paras else 0,
        "lsar_slope_signed_mean": round(statistics.mean(slope_paras), 4) if slope_paras else 0,
        "lsar_slope_abs_p95": round(percentile([abs(v) for v in slope_paras], 0.95), 4),
        "lsar_first_last_third_diff_abs_mean": round(statistics.mean([abs(v) for v in drift_first_last_paras]), 4) if drift_first_last_paras else 0,
        "lsar_first_last_third_diff_abs_p95": round(percentile([abs(v) for v in drift_first_last_paras], 95), 4) if False else round(percentile([abs(v) for v in drift_first_last_paras], 0.95), 4),
        "lsar_range_mean": round(statistics.mean(range_lsar_paras), 4) if range_lsar_paras else 0,
        "lsar_range_p95": round(percentile(range_lsar_paras, 0.95), 4),
        "lsar_window3_range_mean": round(statistics.mean(window3_range_paras), 4) if window3_range_paras else 0,
        "lsar_window3_range_p95": round(percentile(window3_range_paras, 0.95), 4),
        "lsar_window5_range_mean": round(statistics.mean(window5_range_paras), 4) if window5_range_paras else 0,
        "lsar_window5_range_p95": round(percentile(window5_range_paras, 0.95), 4),
        "lsar_between_window_variance_fraction_mean": round(statistics.mean(between_frac_paras), 4) if between_frac_paras else 0,
    }
    return {
        "summary": summary,
        "lines": lines,
        "page_metrics": page_metrics,
        "worst_pages": worst_pages,
        "last_lines": last_line_rows,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out", help="write full JSON results here")
    ap.add_argument("--per-line", action="store_true", help="include per-line records in stdout")
    ap.add_argument("--shrink-pct", type=float, default=50.0)
    ap.add_argument("--stretch-pct", type=float, default=75.0)
    args = ap.parse_args()
    records = []
    for path in args.paths:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
    result = analyze_records(records, args.shrink_pct, args.stretch_pct)
    if args.out:
        with open(args.out, "w") as f:
            json.dump(result if args.per_line else {"summary": result["summary"], "page_metrics": result["page_metrics"], "worst_pages": result["worst_pages"]}, f, indent=2)
            f.write("\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
