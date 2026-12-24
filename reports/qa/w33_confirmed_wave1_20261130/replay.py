"""Replay the wave-1 detector on archived M5 bars. No orders or P&L are simulated."""
import csv
import hashlib
import json
import os
from collections import Counter, namedtuple
from pathlib import Path

import pandas as pd


HERE = Path(__file__).resolve().parent
REPORTS = HERE.parents[1]
BATCH = REPORTS / "optimization/wave33_nested_entry_2024h2_2025/20261127_153459_UTC_122ad8f5"
WINDOWS = ("year2024h2", "year2025")
Pivot = namedtuple("Pivot", "index price")
Break = namedtuple("Break", "bar side level origin")


def source(period, kind):
    folder = BATCH / period
    if os.name == "nt":
        folder = Path("\\\\?\\" + str(folder))
    path, = (folder / "off/source").glob(f"*_{kind}.csv")
    manifest = json.loads((folder / "source_manifest.json").read_text(encoding="utf-8"))
    with path.open("rb") as handle:
        assert hashlib.file_digest(handle, "sha256").hexdigest() == manifest[path.relative_to(folder).as_posix()]
    return path


def confirmed_pivots(bars):
    """Compute strict 2-left/2-right fractals and their *actual* observation times."""
    pivots = []
    for end in range(4, len(bars)):
        i = end - 2
        for is_high in (True, False):
            prices = [bar.high if is_high else -bar.low for bar in bars[i - 2:end + 1]]
            if prices[2] > max(prices[:2] + prices[3:]):
                price = bars[i].high if is_high else bars[i].low
                pivots.append((bars[end].known_at, is_high, Pivot(i, price)))
    return pivots


def countertrend(highs, lows):
    if min(len(highs), len(lows)) < 2:
        return None
    a, b = highs[-2:]
    c, d = lows[-2:]
    if not (a.index < c.index < b.index < d.index or c.index < a.index < d.index < b.index):
        return None
    if a.price > b.price and c.price > d.price:
        return 1
    if a.price < b.price and c.price < d.price:
        return -1
    return None


def replay(bars, pivots, side):
    """Independently model each direction and keep the old detector as a positive control."""
    next_pivot = 0
    highs, lows = [], []
    current = None
    last_origin = earliest_origin = last_old_line = last_new_line = -1
    old, new = [], []
    for i in range(1, len(bars)):
        bar = bars[i]
        while next_pivot < len(pivots) and pivots[next_pivot][0] <= bar.bar_time:
            _, is_high, pivot = pivots[next_pivot]
            (highs if is_high else lows).append(pivot)
            next_pivot += 1
        previous_close = bars[i-1].close
        def crosses(level):
            return side * (previous_close - level.price) <= 0 < side * (bar.close - level.price)

        if countertrend(highs, lows) == side:
            resistance, extremes = (highs, lows) if side == 1 else (lows, highs)
            recent, origin = resistance[-1], extremes[-1]
            if recent.index != last_old_line and crosses(recent):
                last_old_line = recent.index
                old.append(Break(i, side, recent, origin))
            if origin.index > last_origin and origin.index >= earliest_origin:
                last_origin = origin.index
                level = recent if recent.index < origin.index else resistance[-2]
                if side * (level.price - origin.price) > 0 and (current is None or
                        side * (origin.price - current[1].price) < 0):
                    current = (level, origin)
                    for t in range(i-1, origin.index-1, -1):
                        bad_close = side * (bars[t].close - level.price) > 0
                        extreme = bars[t].low if side == 1 else bars[t].high
                        if bad_close or side * (extreme - origin.price) < 0:
                            current = None
                            earliest_origin = t + int(bad_close)
                            break
        if current is None:
            continue
        level, origin = current
        extreme = bar.low if side == 1 else bar.high
        if side * (extreme - origin.price) < 0:
            current = None
            earliest_origin = i
        elif crosses(level):
            current = None
            earliest_origin = i + 1
            if last_new_line != level.index:
                last_new_line = level.index
                new.append(Break(i, side, level, origin))
    return old, new


def key(x, bars):
    return (bars[x.bar].bar_time, "LONG" if x.side == 1 else "SHORT",
            bars[x.level.index].bar_time, x.level.price, bars[x.origin.index].bar_time, x.origin.price)


def window_report(period):
    bars = list(pd.read_csv(source(period, "upper_bars"), sep=";").itertuples(index=False))
    assert all(a.bar_time < b.bar_time and a.known_at <= b.known_at for a, b in zip(bars, bars[1:]))
    assert all(b.closed_at <= b.known_at for b in bars)
    pivots = confirmed_pivots(bars)
    old, new = [], []
    for side in (1, -1):
        a, b = replay(bars, pivots, side)
        old.extend(a)
        new.extend(b)

    # Compare every historical candidate, including later exclusions. Use serial-independent keys.
    cols = ["event_type", "upper_break_bar_time", "direction", "upper_break_level_time", "upper_break_level",
            "wave1_start_time", "wave1_start_price", "observed_pivot_tf", "observed_pivot_time",
            "observed_pivot_known_at", "observed_pivot_label", "observed_pivot_price"]
    ledger, observed = [], []
    for chunk in pd.read_csv(source(period, "events"), sep=";", usecols=cols, chunksize=50000):
        candidates = chunk.loc[chunk.event_type == "WAVE1_BREAK", cols[1:7]]
        ledger.extend(candidates.itertuples(index=False, name=None))
        observed_rows = chunk.loc[(chunk.event_type == "PIVOT_CONFIRMED") &
                                  (chunk.observed_pivot_tf == "PERIOD_M5"), cols[8:]]
        for t, known, label, price in observed_rows.itertuples(index=False, name=None):
            observed.append((t, known, label in ("H", "HH", "LH"), price))
    assert observed == [(bars[p.index].bar_time, known, high, p.price) for known, high, p in pivots]
    assert Counter(ledger) == Counter(key(x, bars) for x in old)

    for x in new:
        assert x.level.index < x.origin.index < x.bar
        assert bars[x.level.index + 2].known_at <= bars[x.bar].bar_time
        assert bars[x.origin.index + 2].known_at <= bars[x.bar].bar_time
        assert all(x.side * (b.close - x.level.price) <= 0 for b in bars[x.origin.index:x.bar])
        assert all(x.side * ((b.low if x.side == 1 else b.high) - x.origin.price) >= 0
                   for b in bars[x.origin.index:x.bar + 1])
    result = {"bars": len(bars), "ledger_matched_pivots": len(observed), "sides": {}}
    for s, name in ((1, "LONG"), (-1, "SHORT")):
        old_side = {key(x, bars) for x in old if x.side == s}
        new_side = {key(x, bars) for x in new if x.side == s}
        old_bar = {x[0] for x in old_side}
        new_bar = {x[0] for x in new_side}
        result["sides"][name] = {"ledger_matched_legacy_breaks": len(old_side),
                                 "protected_breaks": len(new_side),
                                 "same_bar_both": len(old_bar & new_bar),
                                 "same_bar_level_and_origin": len(old_side & new_side),
                                 "legacy_only_bars": len(old_bar - new_bar),
                                 "protected_only_bars": len(new_bar - old_bar)}
    # Example from the January audit. A new candidate on another bar cannot be assigned the old trade's P&L.
    if period == "year2025":
        origin_time = "2025.01.02 15:20:00"
        sample = lambda candidates: [key(x, bars) for x in candidates
                                     if x.side == 1 and bars[x.origin.index].bar_time == origin_time]
        result["example_legacy"] = sample(old)
        result["example_protected"] = sample(new)
    return result


if __name__ == "__main__":
    result = {period: window_report(period) for period in WINDOWS}
    with (REPORTS / "backtest/analysis/wave33_expectancy_20261128/entry_positions.csv").open(
            encoding="utf-8", newline="") as f:
        result["prior_filled_cohort_m1_recognition"] = dict(Counter(row["lower_recognition"] for row in csv.DictReader(f)))
    print(json.dumps(result, indent=2))
