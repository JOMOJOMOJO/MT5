"""Entry-known H1/H4 geometry and Wave1 relationships, offline and read only.

Import the frozen pure HTFStructureCore mirror. Preserve all line aliases and
real source A/B/C separately from translated channel geometry. No outcomes are
read or used to choose features or thresholds in this extractor.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from htf_channel_replay import Bar, HTFCore, Line, core_checks, epoch, stamp, write_csv

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/backtest/analysis/wave33_htf_wave1_rr1_20261028"
META = ROOT / "reports/backtest/analysis/wave33_winner_features_20261027/paths/metadata.csv"
CURRENT_MANIFEST = ROOT / "reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json"
ARCHIVE_MANIFEST = ROOT / "reports/backtest/analysis/wave33_winner_features_20261027/inventory/cohort_manifest.json"
CORE = ROOT / "tools/wave33_visual/htf_channel_replay.py"
FMT = "%Y.%m.%d %H:%M:%S"
PRIMARY = ("obstacle_within_1r", "obstacle_near_w1_peak", "external_obstacle",
           "breakout_held_3", "favorable_then_adverse", "breakout_retest_candidate")
EVENT_COLS = ["event_at", "event_type", "setup_id", "direction", "wave1_start_time", "wave1_start_price",
              "wave1_start_known_at", "wave1_peak_time", "wave1_peak_price", "wave1_peak_known_at",
              "wave1_peak_fixed", "wave1_revision", "wave2_extreme_time", "wave2_extreme_price",
              "wave2_extreme_known_at", "signal_at", "signal_known_at", "entry_price", "sl_price", "risk_points"]


def fingerprint(path: Path) -> dict:
    path = path.resolve()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return {"path": path.relative_to(ROOT).as_posix(), "bytes": path.stat().st_size,
            "sha256": digest.hexdigest()}


def epochs(values: pd.Series) -> np.ndarray:
    return pd.to_datetime(values, format=FMT).to_numpy(dtype="datetime64[ns]").astype(np.int64) // 10**9


def source_paths() -> dict:
    old = ROOT / "reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both"
    frozen = ROOT / "reports/backtest/analysis/wave33_winner_features_20261027/inventory/frozen_v180_2023_2024"
    paths = {
        "archive_2020_v180B": {"lower_bars": old / "lower_bars.csv", "events": old / "events.csv"},
        "archive_2023_2024_v180B": {"lower_bars": frozen / "lower_bars.csv", "events": frozen / "events.csv"},
    }
    current = json.loads(CURRENT_MANIFEST.read_text(encoding="utf-8"))
    for run, value in current.items():
        paths[run] = {name: ROOT / value["source"][name]["path"] for name in ("lower_bars", "events")}
    return paths


def load_orders(path: Path, subset: pd.DataFrame) -> pd.DataFrame:
    ids = set(subset.setup_id)
    hits = []
    for chunk in pd.read_csv(path, sep=";", usecols=EVENT_COLS, keep_default_na=False, chunksize=50000):
        found = chunk.loc[chunk.event_type.eq("ORDER") & chunk.setup_id.isin(ids)]
        if len(found):
            hits.append(found)
    orders = pd.concat(hits, ignore_index=True)
    assert len(orders) == len(subset) and orders.setup_id.is_unique
    return orders


def load_m1(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, sep=";", usecols=["symbol", "tf", "bar_time", "closed_at", "known_at",
                                               "open", "high", "low", "close"])
    assert frame.symbol.eq("XAUUSD+").all() and frame.tf.eq("PERIOD_M1").all()
    for source, target in (("bar_time", "t"), ("closed_at", "closed"), ("known_at", "known")):
        frame[target] = epochs(frame[source])
    assert frame.t.is_unique and frame.t.is_monotonic_increasing and frame.known.is_monotonic_increasing
    assert frame.t.mod(60).eq(0).all() and frame.closed.sub(frame.t).eq(60).all()
    assert frame.known.ge(frame.closed).all()
    assert np.isfinite(frame[["open", "high", "low", "close"]].to_numpy()).all()
    assert frame.low.le(frame.open).all() and frame.low.le(frame.close).all()
    assert frame.high.ge(frame.open).all() and frame.high.ge(frame.close).all()
    return frame


def aggregate(frame: pd.DataFrame, seconds: int) -> tuple[list[Bar], dict]:
    work = frame.assign(bucket=frame.t // seconds * seconds)
    grouped = work.groupby("bucket", sort=True).agg(
        observed=("t", "size"), first=("t", "first"), last=("t", "last"), known=("known", "max"),
        open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"))
    starts = grouped.index.to_numpy()
    complete = grouped.observed.eq(seconds // 60) & grouped["first"].eq(starts) & grouped["last"].eq(starts + seconds - 60)
    kept = grouped.loc[complete]
    bars = [Bar(int(t), int(t) + seconds, int(row.known), float(row.open), float(row.high),
                float(row.low), float(row.close)) for t, row in kept.iterrows()]
    return bars, {"m1_rows": len(frame), "observed_buckets": len(grouped), "complete_source_bars": len(bars),
                  "dropped_incomplete_buckets": int((~complete).sum()),
                  "dropped_incomplete_m1_rows": int(grouped.loc[~complete, "observed"].sum()),
                  "first_complete_bar": stamp(bars[0].time) if bars else "",
                  "last_complete_bar": stamp(bars[-1].time) if bars else "",
                  "max_known_delay_seconds": max((b.known_at - b.closed_at for b in bars), default=0)}


def native_path(reference: Path, source_id: str, tf: str) -> Path:
    cohort = "current_2025_v192" if source_id.startswith("native_") else source_id
    return reference / (cohort + "_" + tf + ".csv")


def compare_native(reference: Path, paths: dict, output: Path) -> dict:
    """Direct raw timestamp/price audit; never silently adopt clock offsets."""
    manifest = json.loads((reference / "manifest.json").read_text(encoding="utf-8"))
    declared = {row["file"]: row["sha256"] for row in manifest["records"] if "file" in row}
    summaries, details, offset_candidates = [], [], []
    for source_id, sources in paths.items():
        frame = load_m1(sources["lower_bars"])
        for tf, seconds in (("PERIOD_H1", 3600), ("PERIOD_H4", 14400)):
            path = native_path(reference, source_id, tf)
            assert fingerprint(path)["sha256"] == declared[path.name]
            native = pd.read_csv(path)
            assert native.time.is_unique and native.time.is_monotonic_increasing
            assert np.array_equal(native.time.to_numpy(), epochs(native.bar_time))
            native = native.set_index("time", drop=False)
            bars, aggregate_audit = aggregate(frame, seconds)
            names = ("open", "high", "low", "close")
            times = np.asarray([bar.time for bar in bars], dtype=np.int64)
            values = np.asarray([[getattr(bar, name) for name in names] for bar in bars])
            native_values = native.reindex(times)[list(names)].to_numpy()
            matched_mask = np.isfinite(native_values).all(axis=1)
            differences = abs(values - native_values)
            equal_mask = matched_mask & np.max(differences, axis=1).__le__(1e-8)
            matched, prices_equal = int(matched_mask.sum()), int(equal_mask.sum())
            maximum = float(np.nanmax(differences)) if matched else 0.0
            for i, bar in enumerate(bars):
                has, equal = bool(matched_mask[i]), bool(equal_mask[i])
                errors = {name: float(differences[i, j]) if has else None for j, name in enumerate(names)}
                details.append({"source_id": source_id, "source_tf": tf, "bar_time": stamp(bar.time),
                                "raw_epoch": bar.time, "native_timestamp_match": has,
                                "all_ohlc_equal_1e8": equal, **{key + "_error": value for key, value in errors.items()}})
            for offset in range(-12, 13):
                if offset == 0:
                    continue
                shifted = native.reindex(times + offset * 3600)[list(names)].to_numpy()
                valid = np.isfinite(shifted).all(axis=1)
                available = int(valid.sum())
                equal = int((valid & (np.max(abs(values - shifted), axis=1) <= 1e-8)).sum())
                offset_candidates.append({"source_id": source_id, "source_tf": tf,
                                          "candidate_offset_hours": offset, "timestamps_found": available,
                                          "all_ohlc_equal": equal, "adopted": False})
            in_range = native.loc[(native.time >= int(frame.t.iloc[0]) // seconds * seconds)
                                  & (native.time <= int(frame.t.iloc[-1]) // seconds * seconds)]
            summary = {"source_id": source_id, "source_tf": tf, "complete_saved_m1_aggregates": len(bars),
                       "direct_raw_timestamp_matches": matched, "direct_equal_ohlc": prices_equal,
                       "direct_equal_rate": prices_equal / len(bars) if bars else None,
                       "max_direct_ohlc_error": maximum, "native_bars_in_saved_window": len(in_range),
                       "native_extra_vs_complete_aggregates": len(in_range) - len(bars),
                       "same_clock_and_price_reference_supported": prices_equal / len(bars) >= 0.99 if bars else False,
                       **aggregate_audit}
            summaries.append(summary)
            print(json.dumps({"native_source_comparison": summary}), flush=True)
    result = {"method": "DIRECT_RAW_EPOCH_AND_OHLC_NATIVE_REFERENCE", "summaries": summaries,
              "all_sources_direct_match_rate_ge_99pct": all(row["same_clock_and_price_reference_supported"] for row in summaries),
              "clock_offsets_adopted": False, "offset_candidates_diagnostic_only": True,
              "native_history_is_current_not_historical_asof": True,
              "limitations": ["Equal complete-bar prices support common source clock and symbol history; current native history can still contain revisions.",
                              "Native partial sessions add source bars omitted by strict complete-M1 aggregation; geometry/pivot sequence can consequently change."]}
    write_csv(output / "reference_comparison.csv", summaries)
    write_csv(output / "reference_bar_comparison.csv", details)
    write_csv(output / "reference_offset_candidates.csv", offset_candidates)
    (output / "reference_comparison.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def load_native_bars(path: Path, frame: pd.DataFrame, seconds: int) -> tuple[list[Bar], dict]:
    """Conservative saved-M1-observation availability for current native bars.

    Earlier history is introduced at the first saved M1 known_at bootstrap.
    Later bars become available at first saved M1 observation at/after nominal
    close. This is not exact historical native-bar availability or a native test.
    """
    native = pd.read_csv(path)
    assert native.time.is_unique and native.time.is_monotonic_increasing
    bootstrap = int(frame.known.iloc[0])
    known = frame.known.to_numpy(dtype=np.int64)
    historic = native.loc[native.time + seconds <= bootstrap].tail(256)
    later = native.loc[native.time + seconds > bootstrap]
    chosen = pd.concat((historic, later), ignore_index=True)
    bars = []
    for row in chosen.itertuples(index=False):
        closed = int(row.time) + seconds
        if closed <= bootstrap:
            available = bootstrap
        else:
            index = int(np.searchsorted(known, closed, side="left"))
            if index == len(known):
                break
            available = int(known[index])
        assert available >= closed
        bars.append(Bar(int(row.time), closed, available, float(row.open), float(row.high), float(row.low), float(row.close)))
    return bars, {"native_rows_read": len(native), "bootstrap_known_at": stamp(bootstrap),
                  "bootstrap_history_bars": len(historic), "complete_source_bars": len(bars),
                  "first_complete_bar": stamp(bars[0].time) if bars else "",
                  "last_complete_bar": stamp(bars[-1].time) if bars else "",
                  "max_known_delay_seconds": max((bar.known_at - bar.closed_at for bar in bars), default=0),
                  "availability_policy": "Prior <=256 native bars known at first savedM1 known_at; later native nominal closes known at first savedM1 known>=close; current historical prices with revision risk",
                  "m1_rows": len(frame), "partial_native_sessions_retained": True}


def family(line: Line) -> str:
    if line.kind.startswith("HORIZONTAL"):
        return "HORIZONTAL"
    if line.kind.startswith("CHANNEL"):
        return "CHANNEL"
    return line.kind  # TREND_HIGH / TREND_LOW preserve source-side distinction.


def priority(line: Line) -> tuple:
    kind = line.kind
    return (0 if kind.startswith("TREND") else 1 if kind.startswith("CHANNEL") else 2, kind, line.identifier())


def geometry_key(line: Line) -> tuple:
    slope = (line.p2 - line.p1) / (line.t2 - line.t1) if line.t2 != line.t1 else 0.0
    # A time-fixed reference avoids a huge absolute epoch-intercept subtraction.
    return (round(slope, 14), round(line.value(1_600_000_000), 8))


def history(frame: pd.DataFrame, at: int) -> tuple[pd.DataFrame, bool]:
    end = at // 60 * 60
    times = frame.t.to_numpy()
    lo, hi = np.searchsorted(times, [end - 3660, end])
    selected = frame.iloc[lo:hi]
    expected = np.arange(end - 3660, end, 60)
    full = (len(selected) == 61 and np.array_equal(selected.t.to_numpy(), expected)
            and selected.known.le(at).all() and selected.closed.le(at).all())
    return selected, bool(full)


def preentry_events(line: Line, frame: pd.DataFrame, full_history: bool, at: int, direction: int,
                    entry: float, risk: float) -> dict:
    result = {"primary_history_eligible": full_history, "line_history_eligible": False,
              "eligible_test_bars": 0, "favorable_crosses": "", "adverse_crosses": "",
              "last_favorable_cross_at": "", "last_adverse_cross_at": "", "bars_after_last_favorable": "",
              "ohlc_retest_candidates": "", "breakout_held_3": "", "favorable_then_adverse": "",
              "breakout_retest_candidate": "", "favorable_line_motion_dominated_count": "",
              "adverse_line_motion_dominated_count": "", "last_favorable_line_motion_dominated": "",
              "last_favorable_price_change_trade": "", "last_favorable_line_change_trade": "",
              "last_favorable_previous_close": "", "last_favorable_current_close": "",
              "last_favorable_line_previous_close": "", "last_favorable_line_current_close": ""}
    if not full_history:
        return result
    rows = list(frame.itertuples(index=False))
    tests = []
    for previous, bar in zip(rows, rows[1:]):
        if line.known_at > int(bar.t):
            continue
        assert previous.closed == bar.t and previous.known <= at and bar.known <= at
        old = direction * (float(previous.close) - line.value(int(previous.closed)))
        new = direction * (float(bar.close) - line.value(int(bar.closed)))
        favorable, adverse = old <= 0 < new, old >= 0 > new
        line_low, line_high = sorted((line.value(int(bar.t)), line.value(int(bar.closed))))
        contact = float(bar.low) <= line_high and float(bar.high) >= line_low and new > 0
        price_change = direction * (float(bar.close) - float(previous.close))
        line_change = direction * (line.value(int(bar.closed)) - line.value(int(previous.closed)))
        # Cross-side change = price_change - line_change. This diagnostic
        # separates crossings driven mostly by TL motion from price momentum.
        favorable_motion = -line_change > max(price_change, 0)
        adverse_motion = line_change > max(-price_change, 0)
        tests.append((int(bar.closed), favorable, adverse, new, contact,
                      favorable_motion, adverse_motion, price_change, line_change,
                      float(previous.close), float(bar.close),
                      line.value(int(previous.closed)), line.value(int(bar.closed))))
    result["eligible_test_bars"] = len(tests)
    # Complete market history is distinct from line maturity. Unknown pre-source
    # behavior never becomes False; an immature line is ineligible for this family.
    if len(tests) != 60:
        return result
    result["line_history_eligible"] = True
    favorable = [i for i, row in enumerate(tests) if row[1]]
    adverse = [i for i, row in enumerate(tests) if row[2]]
    last = favorable[-1] if favorable else None
    after = tests[last + 1:] if last is not None else []
    held = last is not None and len(after) >= 3 and all(row[3] > 0 and not row[2] for row in after)
    false_break = any(any(j > i for j in adverse) for i in favorable)
    retests = [row for row in after if row[4]]
    distance = direction * (line.value(at) - entry) / risk
    retest = bool(retests and -0.5 <= distance <= 0 and tests[-1][3] > 0)
    result.update({"favorable_crosses": len(favorable), "adverse_crosses": len(adverse),
                   "last_favorable_cross_at": stamp(tests[favorable[-1]][0]) if favorable else "",
                   "last_adverse_cross_at": stamp(tests[adverse[-1]][0]) if adverse else "",
                   "bars_after_last_favorable": len(after) if last is not None else "",
                   "ohlc_retest_candidates": len(retests), "breakout_held_3": bool(held),
                   "favorable_then_adverse": bool(false_break), "breakout_retest_candidate": retest,
                   "favorable_line_motion_dominated_count": sum(tests[i][5] for i in favorable),
                   "adverse_line_motion_dominated_count": sum(tests[i][6] for i in adverse),
                   "last_favorable_line_motion_dominated": tests[last][5] if last is not None else "",
                   "last_favorable_price_change_trade": tests[last][7] if last is not None else "",
                   "last_favorable_line_change_trade": tests[last][8] if last is not None else "",
                   "last_favorable_previous_close": tests[last][9] if last is not None else "",
                   "last_favorable_current_close": tests[last][10] if last is not None else "",
                   "last_favorable_line_previous_close": tests[last][11] if last is not None else "",
                   "last_favorable_line_current_close": tests[last][12] if last is not None else ""})
    return result


def anchor_row(trade, order: pd.Series, source: Path) -> dict:
    at = epoch(str(order.event_at))
    assert at == epoch(trade.order_at) and order.direction == trade.direction
    start, peak = epoch(str(order.wave1_start_time)), epoch(str(order.wave1_peak_time))
    direction = 1 if trade.direction == "LONG" else -1
    entry, sl = float(order.entry_price), float(order.sl_price)
    risk = direction * (entry - sl)
    span = direction * (float(order.wave1_peak_price) - float(order.wave1_start_price))
    assert risk > 0 and span > 0 and start < peak <= at
    assert str(order.wave1_peak_fixed) == "1"
    for key in ("wave1_start_known_at", "wave1_peak_known_at", "wave2_extreme_known_at", "signal_known_at"):
        assert 0 < epoch(str(order[key])) <= at
    assert abs(risk - float(order.risk_points) * float(trade.point)) < 1e-7
    return {"sample_id": trade.sample_id, "run": trade.run, "cohort": trade.cohort,
            "setup_id": trade.setup_id, "symbol": trade.symbol, "direction": trade.direction,
            "year": int(trade.entry_month[:4]), "entry_month": trade.entry_month,
            "order_at": trade.order_at, "order_epoch": at, "planned_entry": entry, "planned_sl": sl,
            "planned_risk": risk, "planned_risk_points": float(order.risk_points),
            "actual_entry": float(trade.entry_price), "actual_initial_sl": float(trade.initial_sl),
            "actual_risk": float(trade.risk_price), "order_source": source.relative_to(ROOT).as_posix(),
            "wave1_start_at": stamp(start), "wave1_start_epoch": start,
            "wave1_start_price": float(order.wave1_start_price), "wave1_start_known_at": str(order.wave1_start_known_at),
            "wave1_peak_at": stamp(peak), "wave1_peak_epoch": peak,
            "wave1_peak_price": float(order.wave1_peak_price), "wave1_peak_known_at": str(order.wave1_peak_known_at),
            "wave1_span": span, "wave1_span_r": span / risk, "wave1_revision": int(order.wave1_revision),
            "wave2_extreme_at": str(order.wave2_extreme_time), "wave2_extreme_price": float(order.wave2_extreme_price),
            "wave2_extreme_known_at": str(order.wave2_extreme_known_at), "signal_at": str(order.signal_at),
            "signal_known_at": str(order.signal_known_at), "metadata_source_version": trade.source_version,
            "source_exit_not_used": trade.source_exit, "source_clock": "BROKER_SOURCE_TIME_UNVERIFIED_UTC"}


def replay_tf(anchors: list[dict], bars: list[Bar], frame: pd.DataFrame, tf: str, seconds: int) -> tuple[dict, list[dict], dict]:
    core = HTFCore(tf, seconds, left=2, right=2, history=256)
    cursor = 0
    result, all_lines = {}, []
    for trade in sorted(anchors, key=lambda row: (row["order_epoch"], row["sample_id"])):
        at = trade["order_epoch"]
        while cursor < len(bars) and bars[cursor].known_at <= at:
            assert bars[cursor].closed_at <= at
            core.feed(bars[cursor])
            cursor += 1
        d = 1 if trade["direction"] == "LONG" else -1
        entry, risk, span = trade["planned_entry"], trade["planned_risk"], trade["wave1_span"]
        w1start, w1peak = trade["wave1_start_epoch"], trade["wave1_peak_epoch"]
        valid_lines = [line for line in core.lines if line.value(at) > 0]
        assert all(line.known_at <= at and max(line.origin1_known_at, line.origin2_known_at, line.third_known_at) <= at for line in valid_lines)
        grouped = {}
        for line in valid_lines:
            grouped.setdefault(geometry_key(line), []).append(line)
        unique = [min(group, key=priority) for group in grouped.values()]
        distances = {line.identifier(): d * (line.value(at) - entry) / risk for line in unique}
        nearest = min(unique, key=lambda line: (abs(distances[line.identifier()]), priority(line))) if unique else None
        ahead = [line for line in unique if distances[line.identifier()] > 0]
        obstacle = min(ahead, key=lambda line: (distances[line.identifier()], priority(line))) if ahead else None
        behind = [line for line in unique if distances[line.identifier()] <= 0]
        nearest_behind = min(behind, key=lambda line: (abs(distances[line.identifier()]), priority(line))) if behind else None
        recent, full_history = history(frame, at)
        row = {"line_available": bool(valid_lines), "line_count": len(valid_lines), "unique_geometry_count": len(unique),
               "full_256_source_history": len(core.bars) == 256, "source_bars_fed": cursor,
               "retained_source_bars": len(core.bars), "known_pivots": len(core.pivots),
               "max_source_known_at": stamp(max((b.known_at for b in core.bars), default=0)),
               "nearest_line_id": nearest.identifier() if nearest else "",
               "nearest_line_family": family(nearest) if nearest else "",
               "nearest_ahead_line_id": obstacle.identifier() if obstacle else "",
               "nearest_ahead_line_family": family(obstacle) if obstacle else "",
               "nearest_behind_line_id": nearest_behind.identifier() if nearest_behind else "",
               "nearest_distance_r": distances[nearest.identifier()] if nearest else "",
               "nearest_ahead_distance_r": distances[obstacle.identifier()] if obstacle else "",
               "primary_history_eligible": full_history, "nearest_line_history_eligible": False,
               "obstacle_within_1r": "", "obstacle_near_w1_peak": "", "external_obstacle": "",
               "breakout_held_3": "", "favorable_then_adverse": "", "breakout_retest_candidate": "",
               "channel_available": False, "channel_region": "unavailable", "channel_lower_at_entry": "",
               "channel_upper_at_entry": "", "channel_width_r": "", "channel_direction": ""}
        if unique:
            within = obstacle is not None and distances[obstacle.identifier()] <= 1.0
            row.update({"obstacle_within_1r": within,
                        "obstacle_near_w1_peak": bool(within and abs(obstacle.value(at) - trade["wave1_peak_price"]) / risk <= 0.25),
                        "external_obstacle": any(0 < distances[line.identifier()] <= 1.0 and line.t2 <= w1start for line in unique)})
        channel = [line for line in valid_lines if line.kind.startswith("CHANNEL")]
        if len(channel) == 2:
            low, high = sorted(line.value(at) for line in channel)
            row.update({"channel_available": True, "channel_region": "inside" if low <= entry <= high else (
                "favorableoutside" if d * (entry - high if d > 0 else entry - low) > 0 else "adverseoutside"),
                "channel_lower_at_entry": low, "channel_upper_at_entry": high,
                "channel_width_r": (high - low) / risk, "channel_direction": channel[0].channel_direction})
        for line in valid_lines:
            alias = grouped[geometry_key(line)]
            representative = min(alias, key=priority)
            shift = line.channel_direction * line.channel_width if line.channel_parallel else 0
            dist = d * (line.value(at) - entry) / risk
            events = preentry_events(line, recent, full_history, at, d, entry, risk)
            if nearest is not None and line.identifier() == nearest.identifier():
                row["nearest_line_history_eligible"] = events["line_history_eligible"]
                for key in PRIMARY[3:]:
                    row[key] = events[key]
            lineage = "B_BEFORE_W1_START" if line.t2 <= w1start else ("B_WITHIN_W1" if line.t2 <= w1peak else "B_AFTER_W1_PEAK")
            payload = {"sample_id": trade["sample_id"], "cohort": trade["cohort"], "run": trade["run"],
                       "year": trade["year"], "entry_month": trade["entry_month"], "setup_id": trade["setup_id"],
                       "source_tf": tf, "direction": trade["direction"], "order_at": trade["order_at"],
                       "planned_entry": entry, "planned_sl": trade["planned_sl"], "planned_risk": risk,
                       "wave1_start_at": trade["wave1_start_at"], "wave1_peak_at": trade["wave1_peak_at"],
                       "wave1_start_price": trade["wave1_start_price"], "wave1_peak_price": trade["wave1_peak_price"],
                       "line_id": line.identifier(), "line_kind": line.kind, "line_family": family(line),
                       "unique_geometry": line.identifier() == representative.identifier(),
                       "geometry_representative_id": representative.identifier(), "geometry_alias_count": len(alias),
                       "geometry_alias_kinds": "|".join(sorted({other.kind for other in alias})),
                       "is_nearest": nearest is not None and line.identifier() == nearest.identifier(),
                       "is_nearest_ahead": obstacle is not None and line.identifier() == obstacle.identifier(),
                       "is_nearest_behind": nearest_behind is not None and line.identifier() == nearest_behind.identifier(),
                       "a_at": stamp(line.t1), "a_price": line.p1 - shift, "a_known_at": stamp(line.origin1_known_at),
                       "b_at": stamp(line.t2), "b_price": line.p2 - shift, "b_known_at": stamp(line.origin2_known_at),
                       "c_at": stamp(line.third_time), "c_price": line.third_price if line.third_time else "",
                       "c_known_at": stamp(line.third_known_at), "geometry1_price": line.p1, "geometry2_price": line.p2,
                       "line_available_at": stamp(line.known_at), "line_known_epoch": line.known_at,
                       "line_at_entry": line.value(at), "distance_r": dist,
                       "distance_w1_span": d * (line.value(at) - entry) / span,
                       "distance_from_w1_peak_r": d * (line.value(at) - trade["wave1_peak_price"]) / risk,
                       "distance_from_w1_peak_span": d * (line.value(at) - trade["wave1_peak_price"]) / span,
                       "line_at_w1_start_projected": line.value(w1start), "line_at_w1_peak_projected": line.value(w1peak),
                       "line_available_at_w1_start": line.known_at <= w1start,
                       "line_available_at_w1_peak": line.known_at <= w1peak,
                       "w1_projection_retrospective": True, "lineage": lineage,
                       "source_latest_time_including_c": stamp(max(line.t2, line.third_time)),
                       "all_sources_predate_w1": max(line.t2, line.third_time) <= w1start,
                       "channel_width": line.channel_width, "channel_direction": line.channel_direction,
                       "channel_parallel": line.channel_parallel,
                       "slope_trade_r_per_hour": d * (line.p2 - line.p1) / (line.t2 - line.t1) * 3600 / risk if line.t2 != line.t1 else 0,
                       "obstacle_within_1r": 0 < dist <= 1,
                       "obstacle_near_w1_peak": 0 < dist <= 1 and abs(line.value(at) - trade["wave1_peak_price"]) / risk <= 0.25,
                       "external_obstacle": 0 < dist <= 1 and line.t2 <= w1start,
                       **events}
            all_lines.append(payload)
        result[trade["sample_id"]] = row
    return result, all_lines, {"entries": len(anchors), "line_rows": len(all_lines),
                              "entries_with_lines": sum(row["line_available"] for row in result.values()),
                              "entries_with_channel": sum(row["channel_available"] for row in result.values()),
                              "entries_full_pre60_history": sum(row["primary_history_eligible"] for row in result.values()),
                              "entries_mature_nearest_line": sum(row["nearest_line_history_eligible"] for row in result.values()),
                              "full_source_history_entries": sum(row["full_256_source_history"] for row in result.values()),
                              "channel_regions": dict(Counter(row["channel_region"] for row in result.values()))}


def definitions() -> dict:
    return {"method": "FIXED_ENTRY_KNOWN_H1_H4_WAVE1_GEOMETRY_OFFLINE", "parameters": {
        "pivot_left": 2, "pivot_right": 2, "source_history_bars": 256,
        "complete_m1_required": {"H1": 60, "H4": 240}, "lookback_minutes": 60,
        "obstacle_max_r": 1, "wave1_peak_near_r": 0.25, "breakout_hold_subsequent_bars": 3,
        "retest_behind_max_r": 0.5}, "primary_features_per_tf": list(PRIMARY),
        "feature_reference": "Recorded ORDER entry/sl and initial plannedR, known at order; actual fills kept only as audit, no outcome used",
        "geometry": "Latest two strict same-type pivots, latest high/low horizontal; rising lows or falling highs choose channel base; maximum opposite pivot offset between A/B defines C and translated parallel",
        "channel_inside": "At ORDER time planned entry is between translated channel base and parallel inclusive; not between arbitrary H1 high/low lines",
        "source_provenance": "For CHANNEL_PARALLEL a/b prices are true base pivots; geometry1/2 are shifted. C is real opposite pivot. Known_at is max A/B/C availability",
        "lineage": "true B timestamp<=Wave1start => B_BEFORE_W1_START; within Wave1 => B_WITHIN_W1; later => B_AFTER_W1_PEAK. Channel C can be newer; all_sources_predate_w1 exposes that separately",
        "projections": "Line at Wave1 start/peak is retrospective geometry projection only; availability flags explicitly state whether line was usable then",
        "duplicate_geometry": "Preserve aliases. One representative per identical slope/level; tie priority TREND then CHANNEL then HORIZONTAL; distance selection otherwise price-closest",
        "obstacle_within_1r": "Nearest unique geometry line ahead in trade direction has 0<distance<=1 plannedR, all line families eligible",
        "obstacle_near_w1_peak": "Same nearest ahead line satisfies obstacle_within_1r and abs(line_at_order-Wave1peak)<=0.25 plannedR",
        "external_obstacle": "Any unique geometry ahead within1R with true B<=Wave1start; channel C provenance retained separately",
        "preentry_window": "60 exact consecutive complete M1 tests before floorORDERminute; plus contiguous preceding M1. Every known_at<=ORDER. Every tested bar.open>=line_available_at. Missing60 history OR line younger than60 tests => blank, never False",
        "crossing": "Direction-normalized close-to-line side: previous<=0,current>0 favorable; previous>=0,current<0 adverse; line geometry frozen at ORDER; evaluate line at respective close times",
        "line_motion_dominated_diagnostic": "Cross-side change=directional pricechange-directional linechange. Favorable motion dominated if -linechange>max(pricechange,0); adverse if linechange>max(-pricechange,0). Diagnostic only, does not alter12primary flags",
        "breakout_held_3": "Nearest overall unique geometry only: latest favorable cross in60min,>=3 later complete M1 closes, all remain favorable throughORDER. Same cross bar excluded",
        "favorable_then_adverse": "Nearest overall unique geometry only: favorable cross then later adverse recross in60min; entry direction normalized",
        "breakout_retest_candidate": "Nearest overall only: after latest favorable cross a later OHLC envelope intersects line range and closes favorable, final close favorable, line behind planned entry within0.5R. OHLC candidate is NOT touch/order proof",
        "missing": "No source line => primary flags blank; full60 market history but immature nearest line => entry geometry flags may exist, event flags blank",
        "outcome_policy": "Not read here. Separate fixed full-position TP=+1R/SL=-1R, no partial or stepSL, evaluated by statistics script"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--native-reference", type=Path)
    parser.add_argument("--compare-native-only", action="store_true")
    args = parser.parse_args()
    if args.native_reference is not None:
        args.native_reference = args.native_reference.resolve()
    if args.compare_native_only and args.native_reference is None:
        parser.error("--compare-native-only requires --native-reference")
    if args.native_reference is not None and args.output.resolve() == OUT.resolve() and not args.compare_native_only:
        parser.error("Native sensitivity must use a separate --output; primary outputs are protected")
    args.output.mkdir(parents=True, exist_ok=True)
    metadata = pd.read_csv(META, keep_default_na=False, usecols=[
        "cohort", "sample_id", "run", "setup_id", "symbol", "direction", "order_at", "entry_month",
        "entry_price", "initial_sl", "risk_price", "point", "source_version", "source_exit"])
    assert len(metadata) == 1127 and metadata.sample_id.is_unique
    paths = source_paths()
    comparison = None
    if args.native_reference is not None:
        comparison = compare_native(args.native_reference, paths, args.output)
        if args.compare_native_only:
            return
        if not comparison["all_sources_direct_match_rate_ge_99pct"]:
            raise ValueError("Direct reference match gate failed; do not substitute native source silently")
    protected = [META, CURRENT_MANIFEST, ARCHIVE_MANIFEST, CORE,
                 ROOT / "mql/Include/Wave33Visual/HTFStructureCore.mqh",
                 *(path for sources in paths.values() for path in sources.values())]
    if args.native_reference is not None:
        protected.extend([args.native_reference / "manifest.json", *sorted(set(
            native_path(args.native_reference, source_id, tf) for source_id in paths
            for tf in ("PERIOD_H1", "PERIOD_H4")))])
    before = {path.relative_to(ROOT).as_posix(): fingerprint(path) for path in protected}
    frozen = json.loads(ARCHIVE_MANIFEST.read_text(encoding="utf-8"))
    for name in ("lower_bars", "events"):
        assert before[paths["archive_2023_2024_v180B"][name].relative_to(ROOT).as_posix()]["sha256"] == frozen["source"][name]["sha256"]
    features, lines, anchors_all, coverage = [], [], [], []
    audit = {}
    for source_id, sources in paths.items():
        subset = metadata.loc[metadata.run.eq(source_id)] if source_id.startswith("native_") else metadata.loc[metadata.cohort.eq(source_id)]
        assert len(subset) > 0
        orders = load_orders(sources["events"], subset).set_index("setup_id", drop=False)
        anchors = [anchor_row(trade, orders.loc[trade.setup_id], sources["events"]) for trade in subset.itertuples(index=False)]
        anchors_all.extend(anchors)
        frame = load_m1(sources["lower_bars"])
        combined = {row["sample_id"]: dict(row) for row in anchors}
        for short, tf, seconds in (("h1", "PERIOD_H1", 3600), ("h4", "PERIOD_H4", 14400)):
            if args.native_reference is None:
                bars, aggregation = aggregate(frame, seconds)
            else:
                bars, aggregation = load_native_bars(native_path(args.native_reference, source_id, tf), frame, seconds)
            selected, line_rows, replay_audit = replay_tf(anchors, bars, frame, tf, seconds)
            for sample, payload in selected.items():
                combined[sample].update({short + "_" + key: value for key, value in payload.items()})
            lines.extend(line_rows)
            coverage.append({"source_id": source_id, "source_tf": tf, **aggregation, **replay_audit})
            audit[source_id + "_" + short] = {**aggregation, **replay_audit}
            print(json.dumps({"source_id": source_id, "tf": short, **replay_audit}), flush=True)
        features.extend(combined.values())
    assert len(features) == len(anchors_all) == len(metadata) == 1127
    after = {path.relative_to(ROOT).as_posix(): fingerprint(path) for path in protected}
    assert before == after, "Protected input changed during extraction"
    for name, rows in (("entry_features", features), ("line_features", lines), ("wave1_anchors", anchors_all), ("coverage", coverage)):
        write_csv(args.output / (name + ".csv"), rows)
    self_source = fingerprint(Path(__file__).resolve())
    manifest = {"native_terminal_started": False, "sources_unchanged": True,
                "sources_before": before, "sources_after": after, "extractor": self_source,
                "outcomes_read": False, "entry_rows": len(features), "line_rows": len(lines),
                "continuous_2023_2024": True, "separate_2025_jan_febmar_replay": True,
                "arm": "NATIVE_REFERENCE_CONSERVATIVE_AVAILABILITY_SENSITIVITY" if args.native_reference else "PRIMARY_COMPLETE_M1_AGGREGATES",
                "native_reference_directory": str(args.native_reference) if args.native_reference else None}
    limitations = ["Reconstructed complete exported M1 buckets, not native HTF history; missing partial sessions and short warmup cause unavailable/different contexts.",
                  "2020/2023/2024 archived old v1.80 entries; 2025 current v1.92. Entry-generation differs; no claim all entries would be emitted by currentEA.",
                  "Source broker clock unverified; epochs arithmetic only; H4 bucket alignment assumes source-clock 00/04/08/12/16/20.",
                  "Fixed geometry extrapolation is retrospective for Wave1 times, always flagged; preentry tests never before source availability.",
                  "No higher-timeframe native warmup supplied; missing line contexts remain in denominator."]
    if args.native_reference:
        limitations = ["Current native historical bars including partial sessions, not historical-asof snapshots; revisions possible.",
                       "Conservative approximate availability inferred from savedM1 observations; constituent tick history unavailable.",
                       "Bootstrap history<=256bars is introduced at first savedM1 known_at; no cross before that availability.",
                       "Nominal H4 closes are used even on short sessions; no fabricated early close availability.",
                       "Same original entry cohort and unchanged12 definitions/thresholds; sensitivity is not independent validation."]
    feature_audit = {"status": "PASS_OFFLINE_ENGINEERING_WITH_DATA_LIMITATIONS", "core_checks": core_checks(),
                     "entry_rows": len(features), "line_rows": len(lines), "source_or_anchor_future_violations": 0,
                     "source_unchanged": True, "source_audits": audit, "limitations": limitations,
                     "feature_missing_counts": {tf + "_" + key: sum(row[tf + "_" + key] == "" for row in features)
                                                for tf in ("h1", "h4") for key in PRIMARY}}
    feature_definitions = definitions()
    if args.native_reference:
        feature_definitions.update({
            "method": "NATIVE_SOURCE_REFERENCE_CONSERVATIVE_AVAILABILITY_SENSITIVITY",
            "source_provider": "Current native H1/H4 history including partial sessions; current history may contain revisions",
            "source_availability": "Prior <=256 bars introduced at first savedM1 known_at bootstrap; later native nominal close introduced at firstsavedM1known>=close",
            "primary_feature_definitions_unchanged": True,
            "not_native_backtest": True})
        feature_definitions["parameters"]["complete_m1_required"] = None
    for name, payload in (("source_manifest", manifest), ("feature_audit", feature_audit), ("definitions", feature_definitions)):
        (args.output / (name + ".json")).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"entries": len(features), "lines": len(lines), "status": feature_audit["status"]}), flush=True)


if __name__ == "__main__":
    main()
