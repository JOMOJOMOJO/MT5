"""Fixed descriptive HTF cells for the 100 frozen native OFF entries.

Never starts MT5. Native H1 ER is kept distinct from complete-M5-grid H1/H4
OHLC reconstructions. All predictive features use ORDER and causal known_at.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import random
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PARENT = HERE.parent
DT = "%Y.%m.%d %H:%M:%S"
spec = importlib.util.spec_from_file_location("old_htf", ROOT / "tools/wave33_visual/january_higher_tf.py")
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)


def read(path, sep=","):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=sep))


def write(name, rows):
    old.write_csv(HERE / name, rows)


def date(v):
    return datetime.strptime(v, DT) if v else None


def time(v):
    return v.strftime(DT) if v else ""


def val(v):
    return float(v) if v not in (None, "") else None


def ratio(a, b):
    return a / b if a is not None and b not in (None, 0) else None


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def flag(value, pred):
    return None if value is None else bool(pred(value))


def stats(rows):
    rr = [x["net_r"] for x in rows]
    pos = sum(x["net_cash"] for x in rows if x["net_cash"] > 0)
    neg = -sum(x["net_cash"] for x in rows if x["net_cash"] < 0)
    return {"n": len(rows), "days": len({x["order_at"][:10] for x in rows}),
            "wins": sum(x > 0 for x in rr), "losses": sum(x < 0 for x in rr),
            "sum_r": sum(rr), "mean_r": statistics.mean(rr) if rr else None,
            "net_cash": sum(x["net_cash"] for x in rows), "cash_pf": ratio(pos, neg),
            "win_r": sum(x for x in rr if x > 0), "loss_r": sum(x for x in rr if x < 0)}


def reconstruct_pivots(bars):
    """Strict left/right 2, source bar + two right bars all closed and known."""
    result = []
    for i in range(2, len(bars) - 2):
        window = bars[i - 2:i + 3]
        b = bars[i]
        known = max(x["known"] for x in window)
        for high in (True, False):
            key = "high" if high else "low"
            unique = all(b[key] > x[key] if high else b[key] < x[key] for j, x in enumerate(window) if j != 2)
            if unique:
                result.append({"time": b["start"], "known": known, "price": b[key],
                               "is_high": high, "serial": -1, "run": "RECONSTRUCTED"})
    return sorted(result, key=lambda x: (x["known"], x["time"], not x["is_high"]))


def pivot_features(pool, prefix, entry, risk, direction, w1start, w1peak, w1span):
    highs = sorted((p for p in pool if p["is_high"]), key=lambda p: p["time"])
    lows = sorted((p for p in pool if not p["is_high"]), key=lambda p: p["time"])
    warm = len(highs) >= 2 and len(lows) >= 2
    out = {prefix + "_known_pivots": len(pool), prefix + "_known_highs": len(highs),
           prefix + "_known_lows": len(lows), prefix + "_structure_warm": warm,
           prefix + "_history_max_known_at": time(max((p["known"] for p in pool), default=None))}
    for side, members in (("high", highs), ("low", lows)):
        if members:
            p = members[-1]
            out.update({prefix + "_last_" + side + "_time": time(p["time"]),
                        prefix + "_last_" + side + "_known_at": time(p["known"]),
                        prefix + "_last_" + side + "_price": p["price"]})
    if warm:
        dh, dl = highs[-1]["price"] - highs[-2]["price"], lows[-1]["price"] - lows[-2]["price"]
        out[prefix + "_structure_direction"] = 1 if dh > 0 and dl > 0 else -1 if dh < 0 and dl < 0 else 0
        out[prefix + "_structure_alignment"] = direction * out[prefix + "_structure_direction"]
    sides = highs if direction > 0 else lows
    ahead = [p for p in sides if direction * (p["price"] - entry) > 0]
    out[prefix + "_known_ahead_count"] = len(ahead)
    # No known obstacle is not a claim that real resistance does not exist.
    out[prefix + "_obstacle_inside1r"] = False if warm else None
    if ahead:
        p = min(ahead, key=lambda p: direction * (p["price"] - entry))
        r = direction * (p["price"] - entry) / risk
        out.update({prefix + "_obstacle_price": p["price"], prefix + "_obstacle_r": r,
                    prefix + "_obstacle_time": time(p["time"]), prefix + "_obstacle_known_at": time(p["known"]),
                    prefix + "_obstacle_inside1r": r <= 1 + 1e-12 if warm else None})
    prior = [p for p in sides if p["time"] < w1start]
    out[prefix + "_prior_count"] = len(prior)
    out[prefix + "_prior_retest5pct"] = None
    if prior:
        p = min(prior, key=lambda p: abs(p["price"] - w1peak))
        gap = abs(p["price"] - w1peak) / w1span
        out.update({prefix + "_prior_price": p["price"], prefix + "_prior_time": time(p["time"]),
                    prefix + "_prior_known_at": time(p["known"]), prefix + "_prior_gap_fraction": gap,
                    prefix + "_prior_retest5pct": gap <= .05 + 1e-12,
                    prefix + "_prior_distance_r": direction * (p["price"] - entry) / risk})
        beyond = [p for p in prior if direction * (p["price"] - w1peak) > 1e-8]
        out[prefix + "_prior_beyond_peak_count"] = len(beyond)
        if beyond:
            p = min(beyond, key=lambda p: direction * (p["price"] - w1peak))
            out.update({prefix + "_prior_beyond_peak_price": p["price"],
                        prefix + "_prior_beyond_peak_time": time(p["time"]),
                        prefix + "_prior_beyond_peak_known_at": time(p["known"]),
                        prefix + "_prior_beyond_peak_distance_r": direction * (p["price"] - entry) / risk,
                        prefix + "_prior_beyond_peak_gap_fraction": direction * (p["price"] - w1peak) / w1span})
    return out


FIXED = {
    "h1_ema_against": ("h1_ema20_alignment", lambda x: x == "AGAINST", "H1 EMA20/50 against entry; >=50 complete H1 bars"),
    "h4_ema_against": ("h4_ema20_alignment", lambda x: x == "AGAINST", "H4 EMA20/50 against entry; >=50 complete H4 bars"),
    "h1_slope3_against": ("h1_ema20_slope3_atr", lambda x: x < 0, "EMA20[-1]-EMA20[-4], entry-direction, <0"),
    "h4_slope3_against": ("h4_ema20_slope3_atr", lambda x: x < 0, "H4 EMA20[-1]-EMA20[-4], entry-direction, <0"),
    "h1_native_er12_low": ("h1_native_er12", lambda x: x <= .25 + 1e-12, "Native H1 13 closes, ER12<=0.25; exact logged window"),
    "h1_native_momentum3_against": ("h1_native_momentum3_signed", lambda x: x < 0, "Native last closed H1 close minus 3 bars earlier, entry-direction, <0"),
    "h1_last_body_against": ("h1_body_signed", lambda x: x < 0, "Latest complete H1 body opposite entry"),
    "h4_last_body_against": ("h4_body_signed", lambda x: x < 0, "Latest complete H4 body opposite entry"),
    "h1_rejection_wick50": ("h1_entry_facing_wick_ratio", lambda x: x >= .5, "LONG upper wick / range >=0.5; SHORT lower wick"),
    "h4_rejection_wick50": ("h4_entry_facing_wick_ratio", lambda x: x >= .5, "LONG upper wick / range >=0.5; SHORT lower wick"),
    "h1_vol_expansion15": ("h1_atr14_to_atr50", lambda x: x >= 1.5, "SMA(TR,14)/SMA(TR,50)>=1.5; not Wilder ATR"),
    "h4_vol_expansion15": ("h4_atr14_to_atr50", lambda x: x >= 1.5, "H4 SMA(TR,14)/SMA(TR,50)>=1.5; not Wilder ATR"),
    "h1_outer_quartile24": ("h1_directional_position24", lambda x: x >= .75, "Order planned entry in directional outer quartile of last24 complete H1 range"),
    "h4_outer_quartile24": ("h4_directional_position24", lambda x: x >= .75, "Order planned entry in directional outer quartile of last24 complete H4 range"),
    "h1_stretched1atr": ("h1_close_to_ema20_atr", lambda x: x >= 1, "Order planned entry >=1 SMA(TR,14) beyond EMA20 in entry direction"),
    "h1_native_structure_against": ("h1_native_log_structure", lambda x: x == "AGAINST_H1", "Existing ORDER H1 structure; available only with >=2 known highs and lows in original run"),
    "h1_native_structure_range": ("h1_native_log_structure", lambda x: x == "H1_RANGE", "Existing ORDER H1 RANGE; cold startup kept missing"),
    "h1_context_structure_against": ("h1_context_structure_alignment", lambda x: x < 0, "Last2 native archived known H1 highs/lows both oppose; prior-run history may be included"),
    "h4_context_structure_against": ("h4_context_structure_alignment", lambda x: x < 0, "Last2 complete-aggregate H4 strict left/right2 pivots both oppose"),
    "h1_known_obstacle_inside1r": ("h1_context_obstacle_inside1r", bool, "Nearest known native archived H1 high/low ahead <=1 planned risk R; requires >=2 highs/lows"),
    "h4_known_obstacle_inside1r": ("h4_context_obstacle_inside1r", bool, "Nearest known complete-aggregate H4 pivot ahead <=1 planned R; requires >=2 highs/lows"),
    "h1_prior_retest5pct": ("h1_context_prior_retest5pct", bool, "Prior H1 pivot source before W1 origin within0.05*W1span of W1 peak"),
    "h4_prior_retest5pct": ("h4_context_prior_retest5pct", bool, "Prior H4 strict pivot source before W1 origin within0.05*W1span of W1 peak"),
    "ea_obstacle_inside1r": ("ea_nearest_obstacle_r_planned", lambda x: 0 < x <= 1 + 1e-12, "Original EA nearest obstacle (multiTF/W1) ahead within planned1R; actual logged candidate only"),
}


def clean_feature_map(features):
    return {k: (None if v in ("UNAVAILABLE", "UNAVAILABLE_WARMUP") else v) for k, v in features.items()}


def main():
    manifest = json.loads((PARENT / "source_manifest.json").read_text(encoding="utf-8"))
    entries = read(PARENT / "entries.csv")
    assert len(entries) == 100 and len({r["sample_id"] for r in entries}) == 100
    sources, union, duplicates = {}, {}, []
    hash_checks = []
    all_native_pivots = []
    for run, meta in manifest.items():
        for label in ("config", "events", "upper_bars", "h1_efficiency"):
            src = meta["source"][label]
            actual = digest(ROOT / src["path"])
            assert actual == src["sha256"], (run, label)
            hash_checks.append({"run": run, "source": label, "sha256": actual, "match": True})
        ev = read(ROOT / meta["source"]["events"]["path"], ";")
        config = {r["parameter"]: r["value"] for r in read(ROOT / meta["source"]["config"]["path"], ";")}
        assert config["symbol"] == "XAUUSD+" and config["upper_tf"] == "PERIOD_M5" and config["lower_tf"] == "PERIOD_M1"
        orders = {}
        h1filterevents = defaultdict(list)
        native_pivots = []
        for serial, r in enumerate(ev):
            r["serial"] = serial
            if r["event_type"] == "ORDER":
                assert r["setup_id"] not in orders
                orders[r["setup_id"]] = r
            if r["event_type"] == "H1_ER_ENTRY_FILTER":
                h1filterevents[r["setup_id"]].append(r)
            if r["event_type"] == "PIVOT_CONFIRMED" and r["observed_pivot_tf"] == "PERIOD_H1":
                p = {"time": date(r["observed_pivot_time"]), "known": max(date(r["observed_pivot_known_at"]), date(r["event_at"])),
                     "price": float(r["observed_pivot_price"]), "is_high": r["observed_pivot_label"] in ("H", "HH", "LH"),
                     "serial": serial, "run": run}
                assert p["known"] >= p["time"] + timedelta(hours=3)
                native_pivots.append(p)
                all_native_pivots.append(p)
        bars = old.load_bars(ROOT / meta["source"]["upper_bars"]["path"])
        for b in bars:
            key = b["start"]
            if key in union:
                previous = union[key]
                assert all(abs(previous[x] - b[x]) <= 1e-8 for x in old.FIELDS), key
                duplicates.append({"bar_time": time(key), "old_known": time(previous["known"]), "new_known": time(b["known"]), "ohlc_match": True})
                # Earliest archived observation genuinely available at that time.
                if b["known"] < previous["known"]:
                    union[key] = b
            else:
                union[key] = b
        h1rows = defaultdict(list)
        for r in read(ROOT / meta["source"]["h1_efficiency"]["path"], ";"):
            h1rows[r["setup_id"]].append(r)
        sources[run] = {"orders": orders, "pivots": native_pivots, "h1rows": h1rows,
                        "h1filterevents": h1filterevents, "bars": bars}
    bars = sorted(union.values(), key=lambda b: b["start"])
    assert all(a["start"] < b["start"] for a, b in zip(bars, bars[1:]))
    aggregates = {}
    incomplete = {}
    for hours in (1, 4):
        aggregates[hours], incomplete[hours] = old.aggregate(bars, hours)
        write(f"incomplete_h{hours}.csv", incomplete[hours])
    h4pivots = reconstruct_pivots(aggregates[4])
    features = []
    audits = []
    prefix_checks = []
    for base in entries:
        run, sid = base["run"], base["setup_id"]
        order = sources[run]["orders"][sid]
        at = date(order["event_at"])
        assert at <= date(base["fill_at"])
        direction = 1 if base["direction"] == "LONG" else -1
        planned_entry, planned_sl = float(order["entry_price"]), float(order["sl_price"])
        risk = direction * (planned_entry - planned_sl)
        assert risk > 0
        start = date(order["wave1_start_time"])
        peak = float(order["wave1_peak_price"])
        w1span = abs(peak - float(order["wave1_start_price"]))
        assert w1span > 0 and date(order["wave1_peak_known_at"]) <= at
        row = {"sample_id": base["sample_id"], "run": run, "setup_id": sid,
               "direction": base["direction"], "month": base["entry_month"],
               "order_at": time(at), "order_event_serial": order["serial"],
               "fill_at": base["fill_at"], "net_r": float(base["net_r"]), "net_cash": float(base["net_cash"]),
               "planned_entry": planned_entry, "planned_sl": planned_sl, "planned_risk_price": risk,
               "actual_entry": float(base["entry_price"]), "actual_risk_price": float(base["original_risk_price"]),
               "wave1_start_time": order["wave1_start_time"], "wave1_peak_price": peak, "wave1_span": w1span}
        # Native H1: independent numeric/timing recalc of the exact at-signal window.
        eligible = [r for r in sources[run]["h1rows"][sid] if date(r["decision_at"]) <= at]
        assert len(eligible) == 1
        h = eligible[0]
        h1events = [r for r in sources[run]["h1filterevents"][sid]
                    if r["serial"] < order["serial"] and r["event_at"] == h["decision_at"]]
        assert len(h1events) == 1
        assert h["valid"] == "true"
        hcloses = [float(v) for v in h["closes"].split("|")]
        htimes = [date(v) for v in h["bar_open_times"].split("|")]
        assert len(hcloses) == len(htimes) == 13
        assert all(t + timedelta(hours=1) <= at for t in htimes)
        path = sum(abs(b - a) for a, b in zip(hcloses, hcloses[1:]))
        er = abs(hcloses[-1] - hcloses[0]) / path
        assert abs(er - float(h["er"])) < 1e-12
        assert abs(er - float(base["er"])) < 1e-12
        row.update({"h1_native_er12": er, "h1_native_roundtrip": 1 - er,
                    "h1_native_momentum3_signed": direction * (hcloses[-1] - hcloses[-4]),
                    "h1_native_net12_signed": direction * (hcloses[-1] - hcloses[0]),
                    "h1_native_window_known_at": h["decision_at"], "h1_native_last_close_at": h["last_close"],
                    "h1_native_filter_event_serial": h1events[0]["serial"],
                    "h1_native_gap_count": int(h["gap_count"]), "h1_native_span_hours": float(h["span_seconds"]) / 3600})
        assert date(h["decision_at"]) <= at
        for hours in (1, 4):
            prefix = f"h{hours}"
            known = [b for b in aggregates[hours] if b["end"] <= at and b["known"] <= at]
            available_m5 = [b for b in bars if b["end"] <= at and b["known"] <= at]
            rebuilt, _ = old.aggregate(available_m5, hours)
            assert rebuilt == known, (sid, hours)
            prefix_checks.append({"sample_id": base["sample_id"], "hours": hours, "known_bars": len(known), "prefix_invariant": True})
            row.update(clean_feature_map(old.bar_features(known, prefix, at, planned_entry, risk, direction)))
            if known:
                # Measurement sensitivity only: alternative causal EMA seed, no boundary search.
                closes = [b["close"] for b in known]
                firstseed = closes[0]
                alpha = 2 / 21
                for c in closes[1:]:
                    firstseed = alpha * c + (1 - alpha) * firstseed
                row[prefix + "_ema20_firstclose_seed"] = firstseed
                row[prefix + "_stretch_firstclose_seed_atr"] = ratio(direction * (planned_entry - firstseed), row.get(prefix + "_atr14"))
                row[prefix + "_ema20_seed_difference_atr"] = ratio(firstseed - row.get(prefix + "_ema20"), row.get(prefix + "_atr14")) if row.get(prefix + "_ema20") is not None else None
            row[prefix + "_entry_facing_wick_ratio"] = row.get(prefix + ("_upper_wick_ratio" if direction > 0 else "_lower_wick_ratio"))
            position = row.get(prefix + "_range24_position")
            row[prefix + "_directional_position24"] = position if direction > 0 else 1 - position if position is not None else None
        # Original-run H1 structure preserves reset/cold semantics and event ordering.
        original = [p for p in sources[run]["pivots"] if p["known"] <= at and p["serial"] < order["serial"]]
        native = pivot_features(original, "h1_native", planned_entry, risk, direction, start, peak, w1span)
        row.update(native)
        row["h1_native_log_structure"] = order["h1_direction"] if native["h1_native_structure_warm"] else None
        # Archived known native H1 pivots, deduped by source and side, earliest genuine known.
        pool = {}
        for p in all_native_pivots:
            if p["known"] > at or (p["run"] == run and p["serial"] >= order["serial"]):
                continue
            key = (p["time"], p["is_high"])
            if key in pool:
                assert abs(pool[key]["price"] - p["price"]) < 1e-8
            if key not in pool or p["known"] < pool[key]["known"]:
                pool[key] = p
        row.update(pivot_features(list(pool.values()), "h1_context", planned_entry, risk, direction, start, peak, w1span))
        known_h4 = [p for p in h4pivots if p["known"] <= at]
        rebuild_h4 = reconstruct_pivots([b for b in aggregates[4] if b["end"] <= at and b["known"] <= at])
        assert known_h4 == rebuild_h4
        row.update(pivot_features(known_h4, "h4_context", planned_entry, risk, direction, start, peak, w1span))
        obstacle = float(order["nearest_obstacle_price"])
        obstacle_known = date(order["nearest_obstacle_known_at"])
        row.update({"ea_nearest_obstacle_price": obstacle if obstacle > 0 else None,
                    "ea_nearest_obstacle_tf": order["nearest_obstacle_tf"],
                    "ea_nearest_obstacle_source": order["nearest_obstacle_source"],
                    "ea_nearest_obstacle_time": order["nearest_obstacle_time"],
                    "ea_nearest_obstacle_known_at": order["nearest_obstacle_known_at"],
                    "ea_nearest_obstacle_r_planned": direction * (obstacle - planned_entry) / risk if obstacle > 0 else None})
        row["ea_obstacle_beyond_w1peak"] = direction * (obstacle - peak) > 0 if obstacle > 0 else None
        if obstacle > 0:
            assert obstacle_known is not None and obstacle_known <= at
        for key, (source, predicate, _) in FIXED.items():
            row["flag_" + key] = flag(row.get(source), predicate)
        audits.append({"sample_id": base["sample_id"], "order_before_fill": True,
                       "native_er_recalc_match": True, "native_h1_all_closes_closed": True,
                       "h1_h4_aggregation_prefix_invariant": True, "h4_pivot_prefix_invariant": True,
                       "original_pivots_before_order_serial": True, "all_pivots_known_before_order": True,
                       "obstacle_known_before_order": True})
        features.append(row)
    write("features.csv", features)
    write("entry_causal_audit.csv", audits)
    write("aggregate_prefix_audit.csv", prefix_checks)
    write("crossrun_overlap_audit.csv", duplicates)
    groups = {("ALL", "ALL"): features}
    for month in ("2025-01", "2025-02", "2025-03"):
        groups[(month, "ALL")] = [r for r in features if r["month"] == month]
    for direction in ("LONG", "SHORT"):
        groups[("ALL", direction)] = [r for r in features if r["direction"] == direction]
        for month in ("2025-01", "2025-02", "2025-03"):
            groups[(month, direction)] = [r for r in features if r["month"] == month and r["direction"] == direction]
    cells, contrasts, members = [], [], []
    for (month, direction), group in groups.items():
        for name, (key, _, description) in FIXED.items():
            flagkey = "flag_" + name
            for state in (True, False, None):
                selected = [r for r in group if r[flagkey] is state]
                cells.append({"month": month, "direction": direction, "feature": name,
                              "state": "MISSING" if state is None else str(state).upper(), **stats(selected)})
            t = [r for r in group if r[flagkey] is True]
            f = [r for r in group if r[flagkey] is False]
            contrasts.append({"month": month, "direction": direction, "feature": name,
                              "true_n": len(t), "false_n": len(f), "missing_n": sum(r[flagkey] is None for r in group),
                              "mean_r_true": stats(t)["mean_r"], "mean_r_false": stats(f)["mean_r"],
                              "true_minus_false_r": statistics.mean(r["net_r"] for r in t) - statistics.mean(r["net_r"] for r in f) if t and f else None})
        if month == "ALL" and direction == "ALL":
            for r in group:
                for name in FIXED:
                    state = r["flag_" + name]
                    members.append({"feature": name, "state": "MISSING" if state is None else str(state).upper(),
                                    "sample_id": r["sample_id"], "order_at": r["order_at"], "month": r["month"],
                                    "direction": r["direction"], "net_r": r["net_r"],
                                    "outcome": "WIN" if r["net_r"] > 0 else "LOSS" if r["net_r"] < 0 else "FLAT"})
    write("fixed_cells.csv", cells)
    write("fixed_contrasts.csv", contrasts)
    write("all_cell_members.csv", members)
    continuous = []
    excluded = {"net_r", "net_cash", "actual_entry", "actual_risk_price", "planned_entry", "planned_sl", "order_event_serial"}
    numeric_keys = [k for k in features[-1] if k not in excluded and not k.startswith("flag_") and any(isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool) for r in features)]
    for key in numeric_keys:
        for outcome, pred in (("WIN", lambda r: r["net_r"] > 0), ("LOSS", lambda r: r["net_r"] < 0)):
            values = sorted(r[key] for r in features if pred(r) and isinstance(r.get(key), (int, float)) and not isinstance(r.get(key), bool))
            continuous.append({"feature": key, "outcome": outcome, "n": len(values), "missing": sum(pred(r) and not isinstance(r.get(key), (int, float)) for r in features),
                               "min": min(values) if values else None, "q25": statistics.quantiles(values, n=4)[0] if len(values) > 1 else None,
                               "median": statistics.median(values) if values else None,
                               "q75": statistics.quantiles(values, n=4)[2] if len(values) > 1 else None, "max": max(values) if values else None})
    write("continuous_by_outcome.csv", continuous)
    # Leave one entry day out: sensitivity only, no optimized boundary.
    lodo = []
    days = sorted({r["order_at"][:10] for r in features})
    for name in FIXED:
        effects = []
        for day in days:
            kept = [r for r in features if r["order_at"][:10] != day]
            t = [r["net_r"] for r in kept if r["flag_" + name] is True]
            f = [r["net_r"] for r in kept if r["flag_" + name] is False]
            if t and f:
                effect = statistics.mean(t) - statistics.mean(f)
                effects.append(effect)
                lodo.append({"feature": name, "omitted_day": day, "true_minus_false_r": effect})
    write("leave_one_day_out.csv", lodo)
    audit = {"entries": len(features), "sources_hash_match": hash_checks,
             "reused_helper_sha256": digest(ROOT / "tools/wave33_visual/january_higher_tf.py"),
             "analysis_script_sha256": digest(Path(__file__)),
             "union_m5_rows": len(bars), "crossrun_duplicate_m5_rows": len(duplicates),
             "crossrun_ohlc_conflicts": 0, "crossrun_merge": "same-symbol same-broker (parent manifest) native OFF M5; duplicates if any must match OHLC; minimum actual archived known_at; current sources have zero overlap so no crossrun price parity can be independently inferred",
             "first_union_m5": time(bars[0]["start"]), "last_union_m5": time(bars[-1]["end"]),
             "native_h1_er_matches": 100, "aggregation_prefix_checks": len(prefix_checks), "h4_pivot_prefix_checks": 100,
             "fixed_conditions": len(FIXED), "missing_by_flag": {k: sum(r["flag_" + k] is None for r in features) for k in FIXED},
             "measurement_limit": "Native H1 ER exact; OHLC H1/H4 complete-grid reconstructed, partial session bars omitted; SMA true range not native Wilder ATR; seeded EMA differs from native cache",
             "predictor_scope": "ORDER time and serial, archived known<=ORDER. Planned entry-risk distances executable plan geometry; actual fill-risk retained separately and never used for flags.",
             "exploratory": True, "threshold_search": False, "mt5_started": False}
    (HERE / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    (HERE / "definitions.json").write_text(json.dumps({name: {"column": "flag_" + name, "source": s, "definition": d, "available_at": "ORDER time, causal source known_at; same-run native pivots event serial < ORDER"} for name, (s, _, d) in FIXED.items()}, ensure_ascii=False, indent=2), encoding="utf-8")
    baselines = [{"month": m, "direction": d, **stats(rs)} for (m, d), rs in groups.items()]
    write("baseline.csv", baselines)
    print(json.dumps({"audit": audit, "overall_contrasts": [r for r in contrasts if r["month"] == "ALL" and r["direction"] == "ALL"]}, indent=2))


if __name__ == "__main__":
    main()
