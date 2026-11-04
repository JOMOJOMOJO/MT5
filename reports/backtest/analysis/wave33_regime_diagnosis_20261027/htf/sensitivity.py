"""Exploratory day-cluster uncertainty and composition checks; no fit/search."""
import csv
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def write(name, rows):
    if not rows:
        return
    with (HERE / name).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def quantile(values, p):
    a = sorted(values)
    x = p * (len(a) - 1)
    i = int(x)
    return a[i] + (a[min(i + 1, len(a) - 1)] - a[i]) * (x - i)


def main():
    with (HERE / "features.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    names = list(json.loads((HERE / "definitions.json").read_text(encoding="utf-8")))
    for r in rows:
        r["net_r"] = float(r["net_r"])
    days = sorted({r["order_at"][:10] for r in rows})
    rng = random.Random(20261027)
    # One common set of resampled source entry-days for all prespecified cells.
    resampled = [[rng.choice(days) for _ in days] for _ in range(5000)]
    boot = []
    standardized = []
    for name in names:
        key = "flag_" + name
        buckets = {day: {state: [r["net_r"] for r in rows if r["order_at"][:10] == day and r[key] == state]
                         for state in ("True", "False")} for day in days}
        sums = {day: {state: (sum(vals), len(vals)) for state, vals in states.items()} for day, states in buckets.items()}
        deltas = []
        for draw in resampled:
            t_sum = t_n = f_sum = f_n = 0
            for day in draw:
                s, n = sums[day]["True"]
                t_sum += s
                t_n += n
                s, n = sums[day]["False"]
                f_sum += s
                f_n += n
            if t_n and f_n:
                deltas.append(t_sum / t_n - f_sum / f_n)
        boot.append({"feature": name, "entry_days": len(days), "resamples": len(resampled),
                     "valid_resamples": len(deltas), "seed": 20261027,
                     "true_minus_false_ci025": quantile(deltas, .025) if deltas else None,
                     "true_minus_false_ci975": quantile(deltas, .975) if deltas else None,
                     "interpretation": "Exploratory pointwise CI only; 24 correlated fixed tests, not multiplicity-adjusted; not evidence of causation"})
        parts = []
        for month in ("2025-01", "2025-02", "2025-03"):
            for direction in ("LONG", "SHORT"):
                group = [r for r in rows if r["month"] == month and r["direction"] == direction]
                t = [r["net_r"] for r in group if r[key] == "True"]
                f = [r["net_r"] for r in group if r[key] == "False"]
                delta = statistics.mean(t) - statistics.mean(f) if t and f else None
                standardized.append({"feature": name, "month": month, "direction": direction,
                                     "baseline_n": len(group), "true_n": len(t), "false_n": len(f),
                                     "true_minus_false_r": delta, "weight_n": len(group) if delta is not None else 0})
                if delta is not None:
                    parts.append((delta, len(group)))
        standardized.append({"feature": name, "month": "STANDARDIZED", "direction": "BOTH",
                             "baseline_n": len(rows), "true_n": sum(r[key] == "True" for r in rows),
                             "false_n": sum(r[key] == "False" for r in rows),
                             "true_minus_false_r": sum(d * n for d, n in parts) / sum(n for _, n in parts) if parts else None,
                             "weight_n": sum(n for _, n in parts)})
    write("day_cluster_bootstrap.csv", boot)
    write("month_direction_standardized.csv", standardized)
    overlaps = []
    for a, b in (("h1_stretched1atr", "h1_outer_quartile24"),
                 ("h1_stretched1atr", "h1_native_structure_against"),
                 ("h1_outer_quartile24", "h1_native_structure_against")):
        for av in ("True", "False", ""):
            for bv in ("True", "False", ""):
                cell = [r for r in rows if r["flag_" + a] == av and r["flag_" + b] == bv]
                overlaps.append({"feature_a": a, "feature_b": b, "a": av or "MISSING", "b": bv or "MISSING",
                                 "n": len(cell), "wins": sum(r["net_r"] > 0 for r in cell),
                                 "losses": sum(r["net_r"] < 0 for r in cell),
                                 "sum_r": sum(r["net_r"] for r in cell),
                                 "mean_r": statistics.mean(r["net_r"] for r in cell) if cell else None,
                                 "interpretation": "overlap description only, never proposed as combined gate"})
    write("descriptive_overlaps.csv", overlaps)
    print(json.dumps({"bootstrap": [x for x in boot if x["feature"] in ("h1_stretched1atr", "h1_outer_quartile24", "h1_native_structure_against")],
                      "standardized": [x for x in standardized if x["month"] == "STANDARDIZED" and x["feature"] in ("h1_stretched1atr", "h1_outer_quartile24", "h1_native_structure_against")]}, indent=2))


if __name__ == "__main__":
    main()
