"""Independent geometry/accounting audit of the fixed H1 archive extension.

Rebuilds pivots/channel with vectorized centered windows, independently of the
production port. Uses raw exported M1 and frozen metadata; never starts MT5.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/backtest/analysis/wave33_htf_channel_validation_20261028"
PRIOR = ROOT / "reports/backtest/analysis/wave33_winner_features_20261027"
FMT = "%Y.%m.%d %H:%M:%S"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def epochs(series):
    return pd.to_datetime(series, format=FMT).to_numpy(dtype="datetime64[ns]").astype("int64") // 10**9


def aggregate_independent(path):
    m = pd.read_csv(path, sep=";", usecols=["bar_time", "closed_at", "known_at", "open", "high", "low", "close"])
    m["t"] = epochs(m.bar_time)
    m["known"] = epochs(m.known_at)
    m["closed"] = epochs(m.closed_at)
    assert m.t.is_unique and m.t.is_monotonic_increasing
    assert m.t.mod(60).eq(0).all() and m.closed.sub(m.t).eq(60).all()
    assert m.known.ge(m.closed).all()
    m["hour"] = m.t - m.t.mod(3600)
    # Exactly sixty distinct minute-aligned timestamps in the same hour proves
    # the complete scheduled constituent set; no missing-hour imputation.
    g = m.groupby("hour", sort=True)
    counts = g.t.nunique()
    a = g.agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
              close=("close", "last"), known=("known", "max"))
    a = a.loc[counts.eq(60)].copy()
    a["closed"] = a.index + 3600
    assert a.known.ge(a.closed).all() and a.known.is_monotonic_increasing
    return m, a, {"m1_rows": len(m), "complete_hours": len(a), "dropped_hours": int(counts.ne(60).sum())}


def independent_snapshot(hours, cut):
    h = hours.loc[hours.known.le(cut) & hours.closed.le(cut)]
    if not len(h):
        return [], pd.DataFrame(), h
    # Compare the four strict neighbors rather than sharing the streaming feed.
    high = pd.Series(True, index=h.index)
    low = high.copy()
    for offset in [-2, -1, 1, 2]:
        high &= h.high.gt(h.high.shift(offset))
        low &= h.low.lt(h.low.shift(offset))
    known = pd.concat([h.known.shift(k) for k in [-2, -1, 0, 1, 2]], axis=1).max(axis=1)
    pivots = []
    for is_high, mask, col in [(True, high, "high"), (False, low, "low")]:
        for t in h.index[mask]:
            if t >= h.index[max(0, len(h) - 256)]:
                pivots.append({"time": int(t), "known": int(known.loc[t]), "price": float(h.at[t, col]), "is_high": is_high})
    pivots.sort(key=lambda p: (p["time"], not p["is_high"]))
    p = pd.DataFrame(pivots)
    lines, pairs = [], {}

    def line(kind, a, b):
        return {"kind": kind, "t1": a["time"], "t2": b["time"], "p1": a["price"], "p2": b["price"],
                "known_at": max(a["known"], b["known"]), "origin1_known_at": a["known"], "origin2_known_at": b["known"],
                "third_time": 0, "third_known_at": 0, "third_price": 0., "channel_width": 0.,
                "channel_direction": 0, "channel_parallel": False}

    for side, suffix in [(True, "HIGH"), (False, "LOW")]:
        pairs[side] = [v for v in pivots if v["is_high"] == side][-2:]
        pair = pairs[side]
        if pair:
            lines.append(line("HORIZONTAL_" + suffix, pair[-1], pair[-1]))
        if len(pair) == 2:
            lines.append(line("TREND_" + suffix, *pair))
    highs, lows = pairs[True], pairs[False]
    rising = len(lows) == 2 and lows[-1]["price"] > lows[0]["price"]
    falling = len(highs) == 2 and highs[-1]["price"] < highs[0]["price"]
    selected = (lows, 1) if rising and (not falling or lows[-1]["time"] >= highs[-1]["time"]) else ((highs, -1) if falling else None)
    if selected:
        pair, d = selected
        base = line("CHANNEL_BASE", *pair)
        candidates = [(d * (v["price"] - value(base, v["time"])), v["time"], v) for v in pivots
                      if v["is_high"] == (d > 0) and base["t1"] <= v["time"] <= base["t2"]]
        candidates = [v for v in candidates if v[0] > 0]
        if candidates:
            width, _, third = max(candidates, key=lambda v: (v[0], v[1]))
            base.update(third_time=third["time"], third_known_at=third["known"], third_price=third["price"],
                        channel_width=width, channel_direction=d, known_at=max(base["known_at"], third["known"]))
            parallel = {**base, "kind": "CHANNEL_PARALLEL", "channel_parallel": True,
                        "p1": base["p1"] + d * width, "p2": base["p2"] + d * width}
            if min(parallel["p1"], parallel["p2"]) > 0:
                lines += [base, parallel]
    return lines, p, h


def value(l, at):
    return l["p1"] if l["t1"] == l["t2"] else l["p1"] + (l["p2"] - l["p1"]) * (at - l["t1"]) / (l["t2"] - l["t1"])


def category(lines, at, price, direction):
    pair = [l for l in lines if l["kind"].startswith("CHANNEL_")]
    if len(pair) != 2:
        return "unavailable"
    lo, hi = sorted(value(l, at) for l in pair)
    if lo <= price <= hi:
        return "inside"
    return "favorableoutside" if (price > hi if direction == "LONG" else price < lo) else "adverseoutside"


def sample30(features):
    f = features.copy()
    f["winner"] = f.actual_net_r.gt(0)
    f["hash"] = f.sample_id.map(lambda s: hashlib.sha256(s.encode()).hexdigest())
    selected = []
    for i, year in enumerate([2020, 2023, 2024]):
        for win in [False, True]:
            for side in ["LONG", "SHORT"]:
                n = 3 if (side == ("LONG" if (i + int(win)) % 2 else "SHORT")) else 2
                g = f.loc[f.year.eq(year) & f.winner.eq(win) & f.direction.eq(side)].sort_values("hash")
                assert len(g) >= n
                selected.append(g.head(n))
    s = pd.concat(selected)
    assert len(s) == 30 and s.sample_id.is_unique and s.winner.sum() == 15
    return s


def check_statistics(features, metadata):
    """Re-sum exported partitions without importing the statistical script."""
    discovery = pd.read_csv(ROOT / "reports/backtest/analysis/wave33_htf_channels_20261028/reconstructed_features.csv")
    regions = {}
    for t in discovery.itertuples():
        regions[t.sample_id] = ("inside" if t.h1_channel_inside == True else "favorableoutside" if t.h1_channel_trade_side_outside == True
                               else "adverseoutside" if t.h1_channel_wrong_side_outside == True else "unavailable")
    regions.update(features.set_index("sample_id").h1_channel_region.to_dict())
    m = metadata.copy()
    m["region"] = m.sample_id.map(regions)
    m["year"] = m.fill_at.str[:4].astype(int)
    assert not m.region.isna().any() and len(m) == 1127
    groups = pd.read_csv(OUT / "group_summary.csv")
    attr = pd.read_csv(OUT / "attribution.csv")
    labels = pd.read_csv(PRIOR / "paths/barrier_labels.csv", keep_default_na=False)
    labels = labels.loc[labels.rr.isin([1, 2])].copy()
    labels["region"] = labels.sample_id.map(regions)
    labels["year"] = labels.fill_at.str[:4].astype(int)
    barrier = pd.read_csv(OUT / "barrier_summary.csv")

    def subset(g, category):
        if category == "all":
            return g
        if category == "noninside_available":
            return g.loc[g.region.isin(["favorableoutside", "adverseoutside"])]
        if category == "retained_exclude_inside":
            return g.loc[g.region.ne("inside")]
        return g.loc[g.region.eq(category)]

    for row in groups.itertuples():
        g = subset(m.loc[m.year.eq(row.year)], row.category)
        r = g.actual_net_r.to_numpy()
        assert len(g) == row.n
        assert int((r > 0).sum()) == row.wins and int((r < 0).sum()) == row.losses
        assert int((r == 0).sum()) == row.breakeven
        assert abs(r.sum() - row.sum_r) < 1e-8
        assert abs(r.mean() - row.mean_r) < 1e-8
    for row in attr.itertuples():
        g = m.loc[m.year.eq(row.year)]
        removed, kept = subset(g, "inside"), subset(g, "retained_exclude_inside")
        assert len(g) == row.baseline_n and len(removed) == row.removed_n and len(kept) == row.retained_n
        assert len(g) == len(removed) + len(kept)
        assert abs(g.actual_net_r.sum() - removed.actual_net_r.sum() - kept.actual_net_r.sum()) < 1e-8
        assert abs(row.mean_r_change - (kept.actual_net_r.mean() - g.actual_net_r.mean())) < 1e-8
        assert abs(row.total_r_change + removed.actual_net_r.sum()) < 1e-8
        assert row.new_trades_n == 0
    for row in barrier.itertuples():
        g = labels.loc[labels.year.eq(row.year) & labels.rr.eq(row.rr)]
        is_optimistic = g.price_model.eq("SHORT_BID_ZERO_SPREAD_OPTIMISTIC")
        g = g.loc[is_optimistic if row.price_group.startswith("SENSITIVITY") else ~is_optimistic]
        g = subset(g, row.category)
        assert len(g) == row.n and not g.sample_id.duplicated().any()
        for status, field in [("CONFIRMED_WIN", "confirmed_win"), ("CONFIRMED_LOSS", "confirmed_loss"),
                              ("TIMEOUT", "timeout"), ("AMBIGUOUS", "ambiguous"), ("CENSORED", "censored")]:
            assert g.status.eq(status).sum() == getattr(row, field)
        lower = g.status.eq("CONFIRMED_WIN").sum()
        unresolved = g.loc[g.status.isin(["AMBIGUOUS", "CENSORED"])]
        upper = lower + sum("TP" in value or "UNKNOWN" in value for value in unresolved.possible_results)
        assert abs(row.tp_rate_lower_all - lower / len(g)) < 1e-12
        assert abs(row.tp_rate_upper_all - upper / len(g)) < 1e-12
        assert row.confirmed_win + row.confirmed_loss + row.timeout + row.ambiguous + row.censored == row.n
    primary = labels.loc[labels.price_model.ne("SHORT_BID_ZERO_SPREAD_OPTIMISTIC")]
    assert len(primary) == 1127 * 2 and not primary.duplicated(["sample_id", "rr"]).any()
    crosswalk = pd.read_csv(OUT / "barrier_actual_crosswalk.csv")
    p1 = primary.loc[primary.rr.eq(1)].copy()
    p1["exit_epoch"] = epochs(p1.actual_exit_at)
    p1["resolution_epoch"] = pd.to_datetime(p1.terminal_observed_bar, format="mixed").to_numpy(dtype="datetime64[ns]").astype("int64") // 10**9
    for row in crosswalk.itertuples():
        g = p1.loc[p1.year.eq(row.year) & p1.region.eq(row.category) & p1.status.eq(row.rr1_status)]
        assert len(g) == row.n
        assert g.actual_net_r.gt(0).sum() == row.actual_win_n and g.actual_net_r.lt(0).sum() == row.actual_loss_n
        assert abs(g.actual_net_r.sum() - row.actual_sum_r) < 1e-8
        before = g.exit_epoch.lt(g.resolution_epoch)
        after = g.exit_epoch.ge(g.resolution_epoch + 60)
        assert before.sum() == row.native_exit_before_resolution_bar_n
        assert after.sum() == row.native_exit_after_resolution_bar_end_n
        assert len(g) - before.sum() - after.sum() == row.native_exit_within_resolution_minute_n
        assert (after & g.actual_net_r.lt(0)).sum() == row.actual_loss_exit_after_resolution_bar_end_n
    return {"actual_group_rows_recomputed": len(groups), "attribution_year_rows_recomputed": len(attr),
            "barrier_group_rows_recomputed": len(barrier), "primary_label_rows": len(primary),
            "barrier_actual_crosswalk_rows_recomputed": len(crosswalk),
            "all_candidate_denominators_keep_censor_and_ambiguity": True,
            "2024_flat_positions": int(m.loc[m.year.eq(2024)].actual_net_r.eq(0).sum()),
            "same_exit_native_comparison_not_claimed": True}


def main():
    manifest = json.loads((OUT / "source_manifest.json").read_text(encoding="utf-8"))
    files = manifest["sources_before"]
    source_checks = []
    for path, meta in files.items():
        got = sha(ROOT / path)
        assert got == meta["sha256"] == manifest["sources_after"][path]["sha256"]
        source_checks.append({"path": path, "sha256": got, "matches_before_after": True})
    features = pd.read_csv(OUT / "entry_features.csv", keep_default_na=False)
    lines = pd.read_csv(OUT / "entry_lines.csv", keep_default_na=False)
    meta = pd.read_csv(PRIOR / "paths/metadata.csv", keep_default_na=False)
    expected = meta.loc[meta.cohort.ne("current_2025_v192")].set_index("sample_id")
    assert len(features) == len(expected) == 1027 and features.sample_id.is_unique
    assert set(features.sample_id) == set(expected.index)
    for t in features.itertuples():
        m = expected.loc[t.sample_id]
        for col in ["entry_price", "initial_sl", "risk_price", "actual_net_r", "fill_msc"]:
            assert abs(float(getattr(t, col)) - float(m[col])) < 1e-8
        assert t.direction == m.direction and t.order_at == m.order_at
        assert int(t.order_epoch) <= int(t.fill_msc) / 1000
    assert set(features.h1_channel_region) == {"inside", "favorableoutside", "adverseoutside", "unavailable"}
    assert len(lines) == len(lines[["sample_id", "kind"]].drop_duplicates())
    order_times = features.set_index("sample_id").order_epoch.to_dict()
    for l in lines.itertuples():
        assert max(l.known_at, l.origin1_known_at, l.origin2_known_at, l.third_known_at) <= order_times[l.sample_id]
        v = value(l._asdict(), l.fill_msc / 1000)
        assert abs(v - l.line_at_fill) < 1e-8
    chosen = sample30(features)
    checks = []
    raw_audits = []
    import htf_channel_replay as original
    for cohort, group in chosen.groupby("cohort"):
        candidate = [p for p in files if p.endswith("/lower_bars.csv") and (("v180_b_both" in p) == (cohort == "archive_2020_v180B"))]
        assert len(candidate) == 1
        raw, hours, agg_audit = aggregate_independent(ROOT / candidate[0])
        raw_audits.append({"cohort": cohort, **agg_audit})
        for t in group.itertuples():
            independent, pivots, h = independent_snapshot(hours, t.order_epoch)
            recorded = lines.loc[lines.sample_id.eq(t.sample_id)].set_index("kind")
            assert {l["kind"] for l in independent} == set(recorded.index)
            err = 0.
            for l in independent:
                r = recorded.loc[l["kind"]]
                for field in ["t1", "t2", "known_at", "origin1_known_at", "origin2_known_at", "third_time", "third_known_at", "channel_direction"]:
                    assert l[field] == r[field], (t.sample_id, l["kind"], field)
                for field in ["p1", "p2", "third_price", "channel_width"]:
                    err = max(err, abs(l[field] - r[field]))
                    assert abs(l[field] - r[field]) < 1e-8
            got = category(independent, t.fill_msc / 1000, t.entry_price, t.direction)
            assert got == t.h1_channel_region
            # Raw-M1 availability audit: no aggregate constituent after order;
            # every retained H1 hour has all sixty raw source minutes.
            needed = set(h.index[-258:])
            constituents = raw.loc[raw.hour.isin(needed)]
            assert constituents.groupby("hour").size().eq(60).all()
            assert constituents.known.le(t.order_epoch).all() and constituents.closed.le(t.order_epoch).all()
            # Prefix invariance of the *original exposed API*, using independent
            # aggregate rows; full future input versus truncated known prefix.
            full_bars = [original.Bar(int(start), int(z.closed), int(z.known), z.open, z.high, z.low, z.close)
                         for start, z in hours.iterrows()]
            known_bars = [b for b in full_bars if b.known_at <= t.order_epoch]
            a = original.replay_snapshots(full_bars, 3600, [int(t.order_epoch)])[int(t.order_epoch)][0]
            b = original.replay_snapshots(known_bars, 3600, [int(t.order_epoch)])[int(t.order_epoch)][0]
            assert a == b
            assert {l.kind for l in a} == set(recorded.index)
            checks.append({"sample_id": t.sample_id, "year": t.year, "direction": t.direction,
                           "winner": t.actual_net_r > 0, "region": got, "line_count": len(independent),
                           "max_geometry_price_error": err, "raw_m1_constituents_checked": len(constituents),
                           "independent_geometry_match": True, "available_before_order": True, "prefix_invariant": True})
        print(json.dumps({"cohort": cohort, "sample_checked": len(group)}), flush=True)
    pd.DataFrame(checks).to_csv(OUT / "independent_sample_checks.csv", index=False)
    pd.DataFrame(source_checks).to_csv(OUT / "independent_source_checks.csv", index=False)
    pd.DataFrame(raw_audits).to_csv(OUT / "independent_aggregation_checks.csv", index=False)
    statistics_checks = check_statistics(features, meta)
    result = {"status": "PASS_GEOMETRY_AND_ACCOUNTING_WITH_DATA_LIMITATIONS", "native_started": False,
              "positions_checked_against_metadata": len(features), "all_line_rows_availability_checked": len(lines),
              "independent_sample": {"n": len(checks), "wins": 15, "losses": 15,
                  "selection": "SHA256 deterministic 10 per year, 5 wins/5 losses with side balance; verification only, not representative effect estimate",
                  "regions": pd.Series([r["region"] for r in checks]).value_counts().to_dict(),
                  "source_m1_constituents_checked_with_repeat": sum(c["raw_m1_constituents_checked"] for c in checks),
                  "max_geometry_price_error": max(c["max_geometry_price_error"] for c in checks),
                  "prefix_invariant": True}, "source_sha_checks": len(source_checks), "raw_aggregation": raw_audits,
              "group_counts": features.groupby(["year", "h1_channel_region"]).size().unstack(fill_value=0).to_dict(),
              "statistics_checks": statistics_checks,
              "not_established": ["Native H1 candle parity for these archives", "Current v1.92/v1.97 strategy return improvement",
                                  "Pristine out-of-sample performance", "Archive 2023/2024 contemporaneous EX5 identity or real tick quality"]}
    (OUT / "audit.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "sample": len(checks), "positions": len(features)}), flush=True)


if __name__ == "__main__":
    main()
