"""Frozen H1-channel location validation on existing 2020/2023/2024 archives.

Imports the previous study's pure core unchanged. This script never invokes
MetaTrader, changes orders, scans thresholds, or changes the strategy. Geometry
is restricted to information known at order_at, then evaluated at recorded fill
time/price. The fill reference is retrospective position diagnosis, not an
assertion that actual future fill was known when submitting the order.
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

from htf_channel_replay import Bar, HTFCore, core_checks, stamp, write_csv

ROOT = Path(__file__).resolve().parents[2]
FMT = "%Y.%m.%d %H:%M:%S"
OUT = ROOT / "reports/backtest/analysis/wave33_htf_channel_validation_20261028"
METADATA = ROOT / "reports/backtest/analysis/wave33_winner_features_20261027/paths/metadata.csv"
ARCHIVE_MANIFEST = ROOT / "reports/backtest/analysis/wave33_winner_features_20261027/inventory/cohort_manifest.json"
CORE = ROOT / "tools/wave33_visual/htf_channel_replay.py"
SOURCES = {
    "archive_2020_v180B": ROOT / "reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/lower_bars.csv",
    "archive_2023_2024_v180B": ROOT / "reports/backtest/analysis/wave33_winner_features_20261027/inventory/frozen_v180_2023_2024/lower_bars.csv",
}


def fingerprint(path: Path) -> dict:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return {"path": path.relative_to(ROOT).as_posix(), "bytes": path.stat().st_size,
            "sha256": digest.hexdigest()}


def epoch_column(values: pd.Series) -> np.ndarray:
    return pd.to_datetime(values, format=FMT).to_numpy(dtype="datetime64[ns]").astype(np.int64) // 10**9


def aggregate_h1(path: Path) -> tuple[list[Bar], dict]:
    """Vectorized complete-hour aggregation, with no imputation of missing M1s."""
    frame = pd.read_csv(path, sep=";", usecols=["symbol", "tf", "bar_time", "closed_at", "known_at",
                                               "open", "high", "low", "close"])
    assert frame.symbol.eq("XAUUSD+").all() and frame.tf.eq("PERIOD_M1").all()
    frame["t"] = epoch_column(frame.bar_time)
    frame["closed"] = epoch_column(frame.closed_at)
    frame["known"] = epoch_column(frame.known_at)
    assert frame.t.is_unique and frame.t.is_monotonic_increasing
    assert frame.known.is_monotonic_increasing
    assert ((frame.closed - frame.t) == 60).all() and frame.t.mod(60).eq(0).all()
    assert frame.known.ge(frame.closed).all()
    values = frame[["open", "high", "low", "close"]].to_numpy()
    assert np.isfinite(values).all() and (values > 0).all()
    assert frame.low.le(frame.open).all() and frame.low.le(frame.close).all()
    assert frame.high.ge(frame.open).all() and frame.high.ge(frame.close).all()
    frame["bucket"] = frame.t // 3600 * 3600
    grouped = frame.groupby("bucket", sort=True).agg(
        observed=("t", "size"), first=("t", "first"), last=("t", "last"),
        max_close=("closed", "max"), known=("known", "max"),
        open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"))
    starts = grouped.index.to_numpy()
    complete = grouped.observed.eq(60) & grouped["first"].eq(starts) & grouped["last"].eq(starts + 3540)
    kept = grouped.loc[complete]
    bars = [Bar(int(t), int(t) + 3600, int(row.known), float(row.open), float(row.high),
                float(row.low), float(row.close)) for t, row in kept.iterrows()]
    assert all(b.known_at >= b.closed_at for b in bars)
    assert all(a.known_at <= b.known_at for a, b in zip(bars, bars[1:]))
    audit = {
        "m1_rows": len(frame), "m1_first_bar": stamp(int(frame.t.iloc[0])),
        "m1_last_bar": stamp(int(frame.t.iloc[-1])), "observed_h1_buckets": len(grouped),
        "complete_h1_bars": len(bars), "dropped_incomplete_h1_buckets": int((~complete).sum()),
        "dropped_incomplete_m1_rows": int(grouped.loc[~complete, "observed"].sum()),
        "first_complete_h1_bar": stamp(bars[0].time) if bars else "",
        "last_complete_h1_bar": stamp(bars[-1].time) if bars else "",
        "max_aggregate_known_delay_seconds": max((b.known_at - b.closed_at for b in bars), default=0),
        "h1_bars_with_delayed_availability": sum(b.known_at > b.closed_at for b in bars),
        "aggregation_policy": "60 unique minute-aligned consecutive M1; all closed and known; no partial hour or imputation",
    }
    return bars, audit


def region(entry: float, low: float, high: float, direction: int) -> str:
    if low <= entry <= high:
        return "inside"
    return "favorableoutside" if (entry > high if direction > 0 else entry < low) else "adverseoutside"


def replay(cohort: str, subset: pd.DataFrame, bars: list[Bar]) -> tuple[list[dict], list[dict], dict]:
    core = HTFCore("PERIOD_H1", 3600, left=2, right=2, history=256)
    next_bar = 0
    features, lines_out = [], []
    known_violations = 0
    for trade in subset.sort_values(["order_epoch", "sample_id"]).itertuples(index=False):
        order_at = int(trade.order_epoch)
        fill_at = int(trade.fill_msc) / 1000
        assert fill_at >= order_at and float(trade.risk_price) > 0
        while next_bar < len(bars) and bars[next_bar].known_at <= order_at:
            assert bars[next_bar].closed_at <= order_at
            core.feed(bars[next_bar])
            next_bar += 1
        assert all(b.known_at <= order_at and b.closed_at <= order_at for b in core.bars)
        d = 1 if trade.direction == "LONG" else -1
        entry, risk = float(trade.entry_price), float(trade.risk_price)
        assert abs(abs(entry - float(trade.initial_sl)) - risk) < 1e-7
        channel = [line for line in core.lines if line.kind.startswith("CHANNEL_")]
        pair = len(channel) == 2 and {line.kind for line in channel} == {"CHANNEL_BASE", "CHANNEL_PARALLEL"}
        max_source_known = max((b.known_at for b in core.bars), default=0)
        max_line_known = max((line.known_at for line in core.lines), default=0)
        row = {
            "sample_id": trade.sample_id, "cohort": cohort, "run": trade.run, "setup_id": trade.setup_id,
            "symbol": trade.symbol, "year": int(trade.entry_month[:4]), "entry_month": trade.entry_month,
            "direction": trade.direction, "order_at": trade.order_at, "order_epoch": order_at,
            "fill_at": trade.fill_at, "fill_msc": int(trade.fill_msc),
            "fill_timestamp_precision": trade.fill_timestamp_precision,
            "order_to_fill_seconds": fill_at - order_at,
            "geometry_cutoff": "order_at", "level_evaluated_at": "recorded_fill_msc",
            "entry_reference": "actual_fill_retrospective_position_diagnosis",
            "entry_price": entry, "initial_sl": float(trade.initial_sl), "risk_price": risk,
            "actual_net_r": float(trade.actual_net_r), "source_version": trade.source_version,
            "source_exit": trade.source_exit, "tick_limit": trade.tick_limit,
            "h1_channel_region": "unavailable", "h1_channel_available": pair,
            "h1_channel_width_r": "", "h1_channel_fraction_trade": "",
            "h1_channel_lower_at_fill": "", "h1_channel_upper_at_fill": "",
            "h1_channel_lower_at_order": "", "h1_channel_upper_at_order": "",
            "h1_channel_region_at_order_actual_fill_reference": "unavailable",
            "h1_region_changed_by_line_extrapolation_to_fill": False,
            "h1_channel_base_line_id": "", "h1_channel_parallel_line_id": "",
            "h1_channel_direction": "", "h1_channel_known_at": "",
            "h1_channel_max_anchor_known_at": "", "h1_channel_max_anchor_time": "",
            "h1_source_bars_fed": next_bar, "h1_retained_source_bars": len(core.bars),
            "h1_has_full_256bar_history": len(core.bars) == 256,
            "h1_known_pivots": len(core.pivots), "h1_line_count": len(core.lines),
            "h1_max_source_known_at": stamp(max_source_known),
            "h1_max_source_closed_at": stamp(max((b.closed_at for b in core.bars), default=0)),
            "h1_max_line_known_at": stamp(max_line_known),
        }
        if pair:
            low, high = sorted(line.value(fill_at) for line in channel)
            low_order, high_order = sorted(line.value(order_at) for line in channel)
            assert low > 0 and high > low
            base = next(line for line in channel if line.kind == "CHANNEL_BASE")
            parallel = next(line for line in channel if line.kind == "CHANNEL_PARALLEL")
            row.update({
                "h1_channel_region": region(entry, low, high, d),
                "h1_channel_width_r": (high - low) / risk,
                "h1_channel_fraction_trade": (entry - low) / (high - low) if d > 0 else (high - entry) / (high - low),
                "h1_channel_lower_at_fill": low, "h1_channel_upper_at_fill": high,
                "h1_channel_lower_at_order": low_order, "h1_channel_upper_at_order": high_order,
                "h1_channel_region_at_order_actual_fill_reference": region(entry, low_order, high_order, d),
                "h1_region_changed_by_line_extrapolation_to_fill": region(entry, low, high, d) != region(entry, low_order, high_order, d),
                "h1_channel_base_line_id": base.identifier(), "h1_channel_parallel_line_id": parallel.identifier(),
                "h1_channel_direction": base.channel_direction, "h1_channel_known_at": stamp(base.known_at),
                "h1_channel_max_anchor_known_at": stamp(max(base.origin1_known_at, base.origin2_known_at, base.third_known_at)),
                "h1_channel_max_anchor_time": stamp(max(base.t1, base.t2, base.third_time)),
            })
        features.append(row)
        for line in core.lines:
            anchor_known = max(line.origin1_known_at, line.origin2_known_at, line.third_known_at)
            known_ok = line.known_at <= order_at and anchor_known <= order_at
            known_violations += not known_ok
            assert known_ok
            payload = asdict(line)
            lines_out.append({"sample_id": trade.sample_id, "cohort": cohort,
                              "direction": trade.direction, "order_at": trade.order_at,
                              "fill_msc": int(trade.fill_msc), "entry_price": entry, "risk_price": risk,
                              "line_id": line.identifier(), **payload,
                              "line_available_at": stamp(line.known_at),
                              "line_at_order": line.value(order_at), "line_at_fill": line.value(fill_at),
                              "room_r_at_fill": d * (line.value(fill_at) - entry) / risk,
                              "source_anchor_max_known_at": stamp(anchor_known),
                              "all_available_at_order": known_ok})
    audit = {
        "positions": len(features), "line_rows": len(lines_out),
        "category_counts": dict(Counter(row["h1_channel_region"] for row in features)),
        "line_or_anchor_known_after_order_violations": known_violations,
        "source_closed_or_known_after_order_violations": 0,
        "fills_later_than_order_second": sum(row["order_to_fill_seconds"] > 0 for row in features),
        "max_order_to_fill_seconds": max((row["order_to_fill_seconds"] for row in features), default=0),
        "category_changes_from_order_to_fill_line_extrapolation": sum(row["h1_region_changed_by_line_extrapolation_to_fill"] for row in features),
        "full_history_positions": sum(row["h1_has_full_256bar_history"] for row in features),
        "seconds_only_fill_positions": sum(row["fill_timestamp_precision"] == "seconds_only" for row in features),
        "geometry_replayed_across_year_boundary_without_reset": cohort == "archive_2023_2024_v180B",
    }
    return features, lines_out, audit


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    metadata = pd.read_csv(METADATA, keep_default_na=False)
    assert len(metadata) == 1127 and metadata.sample_id.is_unique
    archive = metadata.loc[metadata.cohort.isin(SOURCES)].copy()
    assert len(archive) == 1027
    archive["order_epoch"] = epoch_column(archive.order_at)
    manifest_input = json.loads(ARCHIVE_MANIFEST.read_text(encoding="utf-8"))
    protected = [METADATA, ARCHIVE_MANIFEST, CORE, ROOT / "mql/Include/Wave33Visual/HTFStructureCore.mqh", *SOURCES.values()]
    before = {path.relative_to(ROOT).as_posix(): fingerprint(path) for path in protected}
    expected_2023 = manifest_input["source"]["lower_bars"]["sha256"]
    assert fingerprint(SOURCES["archive_2023_2024_v180B"])["sha256"] == expected_2023
    features, lines, coverage = [], [], []
    replay_audit = {}
    for cohort, source in SOURCES.items():
        bars, aggregation = aggregate_h1(source)
        selected = archive.loc[archive.cohort.eq(cohort)]
        f, l, audit = replay(cohort, selected, bars)
        features.extend(f)
        lines.extend(l)
        coverage.append({"cohort": cohort, "positions": len(selected), **aggregation,
                         "channel_available_positions": sum(row["h1_channel_available"] for row in f),
                         "channel_unavailable_positions": sum(not row["h1_channel_available"] for row in f)})
        replay_audit[cohort] = {**audit, "aggregation": aggregation}
        print(json.dumps({"cohort": cohort, **audit}, sort_keys=True), flush=True)
    assert len(features) == 1027 and len({row["sample_id"] for row in features}) == 1027
    assert sum(row["cohort"] == "archive_2020_v180B" for row in features) == 353
    after = {path.relative_to(ROOT).as_posix(): fingerprint(path) for path in protected}
    assert before == after, "Read-only source changed during replay"
    write_csv(args.output / "entry_features.csv", features)
    write_csv(args.output / "entry_lines.csv", lines)
    write_csv(args.output / "coverage.csv", coverage)
    source_manifest = {
        "method": "FIXED_H1_CHANNEL_LOCATION_ARCHIVE_REPLAY", "native_terminal_started": False,
        "sources_before": before, "sources_after": after, "sources_unchanged": before == after,
        "previous_core_imported_unchanged": CORE.relative_to(ROOT).as_posix(),
        "metadata_rows": len(metadata), "archived_positions_replayed": len(features),
        "existing_2025_positions_not_replayed": int(metadata.cohort.eq("current_2025_v192").sum()),
        "fixed_parameters": {"source_tf": "PERIOD_H1", "pivot_left": 2, "pivot_right": 2,
                             "history_bars": 256, "complete_m1_per_h1": 60},
        "classification": "inside includes both boundaries; favorableoutside=LONG above/SHORT below; adverseoutside=opposite; unavailable retains denominator",
        "geometry_cutoff": "order_at; every constituent source close/known and every line/anchor known <= order_at",
        "level_and_price_reference": "Geometry extrapolated to recorded fill_msc; actual fill entry/risk are retrospective diagnosis, not order-time-known execution values",
        "source_clock": "Broker clock unverified; epoch arithmetic does not certify UTC timezone",
        "limitations": [
            "All archived fill timestamps have seconds-only precision; no subsecond sequencing claim.",
            "2020 archive uses generated ticks (0 percent real). 2023/24 native tick quality and contemporaneous EX5 identity unverified.",
            "Archive v1.80 exit differs from current v1.92; actual realized-R comparisons cannot be treated as one unchanged-exit validation.",
            "Pure core mirror uses strict complete exported M1 buckets, not native H1 candles; partial-session hours and unavailable warm-up are not imputed.",
            "No new filters, thresholds, entry exclusions, MetaTrader execution, or exit simulations are introduced.",
        ],
    }
    audit_payload = {"offline_core_checks": core_checks(), "cohorts": replay_audit,
                     "all_sources_unchanged": before == after, "positions": len(features),
                     "feature_rows_unique": True, "all_cohort_positions_retained_including_unavailable": True,
                     "native_MQL_or_tester_executed": False}
    (args.output / "source_manifest.json").write_text(json.dumps(source_manifest, indent=2) + "\n", encoding="utf-8")
    (args.output / "replay_audit.json").write_text(json.dumps(audit_payload, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
