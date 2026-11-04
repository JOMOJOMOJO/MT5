"""Independent, offline reference checks for the v1.99 observation-only lines.

This does not execute MQL, MetaTrader, orders, or the strategy tester. Archived
native H1/H4 candles are assessed at fixed historical cutoffs; archived closed_at
is only an availability proxy, not the new observer's actual known_at log.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = REPO / "reports/backtest/analysis/wave33_htf_wave1_rr1_20261028/native_reference"
DEFAULT_OUT = REPO / "reports/qa/w33_htf_human_lines_20261029"
CAPTURES = ("2025.01.20 19:30:00", "2025.03.12 10:08:00")
STAMP = "%Y.%m.%d %H:%M:%S"


def stamp(value: datetime | None) -> str:
    return value.strftime(STAMP) if value else ""


@dataclass(frozen=True)
class Bar:
    time: datetime
    closed_at: datetime
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class Pivot:
    index: int
    time: datetime
    known_at: datetime
    price: float
    high: bool


def load_bars(path: Path) -> list[Bar]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [Bar(datetime.strptime(r["bar_time"], STAMP),
                    datetime.strptime(r["closed_at"], STAMP),
                    *(float(r[k]) for k in ("open", "high", "low", "close")))
                for r in csv.DictReader(stream)]


def native_pivots(bars: list[Bar]) -> list[Pivot]:
    out = []
    for i in range(2, len(bars) - 2):
        others = bars[i - 2:i] + bars[i + 1:i + 3]
        known = max(b.closed_at for b in bars[i - 2:i + 3])
        if all(bars[i].high > b.high for b in others):
            out.append(Pivot(i, bars[i].time, known, bars[i].high, True))
        if all(bars[i].low < b.low for b in others):
            out.append(Pivot(i, bars[i].time, known, bars[i].low, False))
    return out


def interpolate(a: Pivot, b: Pivot, at: datetime) -> float:
    return a.price + (b.price - a.price) * ((at - a.time) / (b.time - a.time))


def atr14_sma(bars: list[Bar]) -> float:
    assert len(bars) >= 15
    return sum(max(bars[i].high - bars[i].low,
                   abs(bars[i].high - bars[i - 1].close),
                   abs(bars[i].low - bars[i - 1].close))
               for i in range(len(bars) - 14, len(bars))) / 14


def assess(bars_all: list[Bar], capture: datetime, tick: float = .01) -> dict:
    bars = [b for b in bars_all if b.closed_at <= capture][-256:]
    interval = (bars[-1].closed_at - bars[-1].time).total_seconds() if bars else 0
    age = (capture - bars[-1].closed_at).total_seconds() if bars else None
    if len(bars) < 15 or age is None or interval <= 0 or not 0 <= age <= interval:
        return {"capture": stamp(capture), "availability": "UNAVAILABLE_SOURCE_COVERAGE",
                "source_last_closed": stamp(bars[-1].closed_at if bars else None),
                "latest_close_age_seconds": age, "candidates": [], "selected": []}
    atr = atr14_sma(bars)
    tolerance = max(tick, .05 * atr)
    pivots = native_pivots(bars)
    candidates = []
    for direction in (1, -1):
        same = [p for p in pivots if p.high == (direction < 0)][-12:]
        for a, b in itertools.combinations(same, 2):
            if b.index - a.index < 5 or direction * (b.price - a.price) <= 0:
                continue
            opposing = [p for p in pivots if p.high != a.high and a.time < p.time < b.time]
            if not opposing:
                continue
            # Both physical endpoints are checked: the candle open against the
            # line at bar.time, and its close against the line at closed_at.
            clean = all(direction * (bars[i].open - interpolate(a, b, bars[i].time)) >= -tolerance - 1e-10
                        and direction * (bars[i].close - interpolate(a, b, bars[i].closed_at)) >= -tolerance - 1e-10
                        for i in range(a.index, b.index + 1))
            if not clean:
                continue
            first_break = next((bar for bar in bars[b.index + 1:]
                                if direction * (bar.close - interpolate(a, b, bar.closed_at)) < -tolerance), None)
            broken_at = max(b.known_at, first_break.closed_at) if first_break else None
            touches = []
            last_touch_index = b.index
            for p in pivots:
                if p.high != a.high:
                    continue
                if p.index <= b.index or p.index - last_touch_index < 5:
                    continue
                if first_break and (p.time >= first_break.time or p.known_at >= broken_at):
                    continue
                if abs(p.price - interpolate(a, b, p.time)) <= tolerance + 1e-10:
                    touches.append(p)
                    last_touch_index = p.index
            outside = [(direction * (p.price - interpolate(a, b, p.time)), p) for p in opposing]
            outside = [(width, p) for width, p in outside if width > 0]
            c = max(outside, key=lambda pair: (pair[0], pair[1].time)) if outside else None
            row = {
                "direction": direction, "side": "RISING_LOW" if direction == 1 else "FALLING_HIGH",
                "a_time": stamp(a.time), "a_price": a.price, "a_known_at": stamp(a.known_at),
                "b_time": stamp(b.time), "b_price": b.price, "b_known_at": stamp(b.known_at),
                "span_bars": b.index - a.index, "touches": 2 + len(touches),
                "confirmed": bool(touches), "broken": first_break is not None,
                "break_source_time": stamp(first_break.time if first_break else None),
                "broken_at": stamp(broken_at), "assessed_at": stamp(capture),
                "third_contact_time": stamp(touches[0].time if touches else None),
                "third_contact_known_at": stamp(touches[0].known_at if touches else None),
                "base_at_capture": interpolate(a, b, capture),
                "c_time": stamp(c[1].time if c else None), "c_price": c[1].price if c else None,
                "c_known_at": stamp(c[1].known_at if c else None), "channel_width": c[0] if c else None,
                "parallel_at_capture": interpolate(a, b, capture) + direction * c[0] if c else None,
                "quality_scope": "BASE", "tolerance": tolerance, "atr14_sma_tr": atr,
            }
            candidates.append(row)
    # Each side has one display winner. No price-distance rescue or fitting to
    # a later trade outcome is allowed in this reference ranking.
    rank = lambda r: (not r["broken"], r["confirmed"], r["touches"], r["span_bars"], r["b_time"], r["a_time"])
    selected = [max((r for r in candidates if r["direction"] == d), key=rank)
                for d in (1, -1) if any(r["direction"] == d for r in candidates)]
    return {"capture": stamp(capture), "availability": "AVAILABLE_ARCHIVED_SOURCE",
            "source_last_closed": stamp(bars[-1].closed_at), "latest_close_age_seconds": age,
            "bars": len(bars), "atr14_sma_tr": atr,
            "tolerance": tolerance, "pivot_count": len(pivots),
            "candidate_count": len(candidates), "candidates": candidates, "selected": selected}


def fingerprint(snapshot: dict) -> list[tuple]:
    return [(r["direction"], r["a_time"], r["b_time"], r["touches"], r["broken"], r["c_time"])
            for r in snapshot["selected"]]


def ea_function(source: str, name: str) -> str:
    functions = list(re.finditer(r"^(?:void|bool|int|string|double|datetime|ulong) ([A-Za-z_]+)\(",
                                 source, flags=re.MULTILINE))
    for i, found in enumerate(functions):
        if found[1] == name:
            end = functions[i + 1].start() if i + 1 < len(functions) else len(source)
            return source[found.start():end].strip()
    raise ValueError(f"Missing function: {name}")


def static_contracts() -> tuple[list[dict], dict]:
    old_path = REPO / "mql/Experts/Wave33H1BreakoutWaitVerifier.mq5"
    new_path = REPO / "mql/Experts/Wave33HTFHumanLinesVerifier.mq5"
    observer_path = REPO / "mql/Include/Wave33Visual/HTFHumanObserver.mqh"
    display_path = REPO / "mql/Include/Wave33Visual/HTFHumanDisplay.mqh"
    old, new, observer, display = (p.read_text(encoding="utf-8-sig")
                                   for p in (old_path, new_path, observer_path, display_path))
    checks = []
    for function in ("TesterExecutionContext", "PriceRound", "OwnedPosition", "AcceptedDeal",
                     "ArmOppositeExit", "ManageOppositeExits", "Obstacle", "Plan", "PositionBusy",
                     "HandleSignal", "SubmitFixedOrder", "Drain", "FeedClosed", "OnTick",
                     "OnChartEvent", "OnTradeTransaction"):
        checks.append({"name": f"static_v198_off_order_path_same_{function}",
                       "pass": ea_function(old, function) == ea_function(new, function)})
    checks.extend([
        {"name": "static_w2_capture_and_disabled_wait_guard",
         "pass": "if(InpHTFCaptureMoment!=W33_HTF_W2_REVERSAL_CONFIRMED || InpH1BreakoutWait)" in new},
        {"name": "static_observer_captures_signal_only",
         "pass": 'bool capture=event.event_type=="SIGNAL" && W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event);' in observer},
        {"name": "static_observer_has_no_order_or_engine_mutation_calls",
         "pass": not any(s in observer for s in ("OrderSend(", "PositionClose(", "MarkOrderSubmitted(", "g_engine."))},
        {"name": "static_line_display_has_no_dynamic_move_or_layout_calls",
         "pass": not any(s in display for s in ("ObjectMove(", ".Layout(", "OnTick(", "OnTimer("))},
    ])
    return checks, {str(p.relative_to(REPO)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (old_path, new_path, observer_path, display_path)}


def run(source: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    checks = []
    snapshots = []
    rows = []
    source_hashes = {}
    for tf in ("H1", "H4"):
        path = source / f"current_2025_v192_PERIOD_{tf}.csv"
        source_hashes[str(path.relative_to(REPO))] = hashlib.sha256(path.read_bytes()).hexdigest()
        bars = load_bars(path)
        for capture_text in CAPTURES:
            capture = datetime.strptime(capture_text, STAMP)
            snapshot = assess(bars, capture)
            snapshot["timeframe"] = tf
            snapshots.append(snapshot)
            checks.append({"name": f"{tf}_{capture_text}_source_coverage",
                           "pass": snapshot["availability"] == "AVAILABLE_ARCHIVED_SOURCE"})
            for r in snapshot["selected"]:
                rows.append({"timeframe": tf, "capture": capture_text, **r})
            prefix = [b for b in bars if b.closed_at <= capture]
            checks.append({"name": f"{tf}_{capture_text}_future_prefix_invariance",
                           "pass": snapshot["selected"] == assess(prefix, capture)["selected"]})
            shifted = [Bar(b.time, b.closed_at, b.open + 100, b.high + 100, b.low + 100, b.close + 100) for b in bars]
            checks.append({"name": f"{tf}_{capture_text}_translation_invariance",
                           "pass": fingerprint(snapshot) == fingerprint(assess(shifted, capture))})
            reflected = [Bar(b.time, b.closed_at, 20000 - b.open, 20000 - b.low,
                             20000 - b.high, 20000 - b.close) for b in bars]
            mirror = assess(reflected, capture)
            original_keys = {(-r["direction"], r["a_time"], r["b_time"], r["touches"], r["broken"], r["c_time"])
                             for r in snapshot["selected"]}
            checks.append({"name": f"{tf}_{capture_text}_long_short_mirror_invariance",
                           "pass": original_keys == set(fingerprint(mirror))})
            checks.append({"name": f"{tf}_{capture_text}_selected_source_availability",
                           "pass": all(datetime.strptime(r[k], STAMP) <= capture
                                       for r in snapshot["selected"]
                                       for k in ("a_known_at", "b_known_at", "c_known_at", "third_contact_known_at") if r[k])})
        stale = assess(bars, datetime.strptime("2025.04.29 09:08:00", STAMP))
        checks.append({"name": f"{tf}_out_of_coverage_is_unavailable_not_extrapolated",
                       "pass": stale["availability"] == "UNAVAILABLE_SOURCE_COVERAGE" and not stale["selected"]})
    contracts, source_code_hashes = static_contracts()
    checks.extend(contracts)
    result = {
        "status": "PASS_OFFLINE_REFERENCE_ONLY" if all(c["pass"] for c in checks) else "FAIL_OFFLINE_REFERENCE",
        "native_execution": "NOT_RUN", "mql_runtime_verification": "NOT_RUN",
        "checks": checks, "source_hashes": source_hashes, "source_code_hashes": source_code_hashes,
        "snapshots": snapshots,
        "limitations": ["Archived native bars; not actual v1.99 observer output.",
                        "Broker-clock timestamps; UTC mapping not independently verified.",
                        "Availability is closed_at plus two right bars; actual feed known_at is not replayed.",
                        "Fixed heuristics are a reproducible convention, not the unique discretionary trendline.",
                        "Historical contact counts are reassessed using the current capture tolerance.",
                        "Reference reconstructs current-tolerance geometry; it does not replay MQL's irreversible per-Feed broken-state registry.",
                        "No strategy-tester, chart-rendering, profitability, or order-parity claim."],
    }
    (out / "independent_reference.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    if rows:
        with (out / "independent_reference_selected.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return {"status": result["status"], "checks": len(checks),
            "failed": [c["name"] for c in checks if not c["pass"]],
            "snapshots": len(snapshots), "selected_rows": len(rows), "out": str(out)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    summary = run(args.source, args.out)
    print(json.dumps(summary, ensure_ascii=False))
    raise SystemExit(bool(summary["failed"]))
