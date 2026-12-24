"""Replay the fixed entry geometry on archived Wave33 bars, without trade outcomes."""
import csv
from bisect import bisect_left
from collections import Counter
from pathlib import Path
import json
import os

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt':
    ROOT = Path('\\\\?\\' + str(ROOT))
ARCHIVE = ROOT / 'reports/optimization/wave33_protected_runner_2024h2_2025/20261106_162903_UTC_a62f58f7'
OUT = ROOT / 'reports/backtest/analysis/wave33_nested_entry_20261128'
TIME_FORMAT = '%Y.%m.%d %H:%M:%S'
FIELDS = ['bar_time', 'known_at', 'open', 'high', 'low', 'close']


def read_bars(path):
    bars = pd.read_csv(path, sep=';', usecols=FIELDS)
    for name in ['bar_time', 'known_at']:
        bars[name] = pd.to_datetime(bars[name], format=TIME_FORMAT)
    assert bars.bar_time.is_monotonic_increasing and bars.bar_time.is_unique
    assert bars.known_at.is_monotonic_increasing
    return bars


def pivots(high, low):
    top = np.zeros(len(high), dtype=bool)
    bottom = np.zeros(len(low), dtype=bool)
    for i in range(2, len(high) - 2):
        neighbors = [i - 2, i - 1, i + 1, i + 2]
        top[i] = all(high[i] > high[j] for j in neighbors)
        bottom[i] = all(low[i] < low[j] for j in neighbors)
    ambiguous = top & bottom
    return top & ~ambiguous, bottom & ~ambiguous


def replay(signal, bars, upper, swing_high, swing_low):
    t, known, _, raw_high, raw_low, raw_close = (bars[field].to_numpy() for field in FIELDS)
    ref = pd.Timestamp(signal['trigger_bar_time']).to_datetime64()
    w2_time = pd.Timestamp(signal['wave2_extreme_time']).to_datetime64()
    ref_known = pd.Timestamp(signal['signal_known_at']).to_datetime64()
    direction = 1 if signal['direction'] == 'LONG' else -1
    high, low = (raw_high, raw_low) if direction == 1 else (-raw_low, -raw_high)
    close = raw_close if direction == 1 else -raw_close
    tops, bottoms = (swing_high, swing_low) if direction == 1 else (swing_low, swing_high)
    w2 = direction * float(signal['wave2_extreme_price'])
    w1 = direction * float(signal['wave1_peak_price'])
    fib = direction * float(signal['fib_618_price'])
    i0, ia = bisect_left(t, w2_time), bisect_left(t, ref)
    assert i0 < ia < len(t) and t[i0] == w2_time and t[ia] == ref and known[ia] == ref_known, signal['setup_id']
    assert w2_time < ref and pd.Timestamp(signal['wave2_extreme_known_at']).to_datetime64() <= ref_known
    assert np.min(low[i0:ia + 1]) >= w2
    u_time, u_known, u_close = upper
    start = bisect_left(u_time, pd.Timestamp(signal['upper_break_bar_time']).to_datetime64())
    upper_i = bisect_left(u_time, ref + np.timedelta64(1, 'm') - np.timedelta64(5, 'm'))
    assert start < upper_i
    high_i = low_i = None
    for i in range(ia, len(t)):
        status = None
        while upper_i < len(u_time) and u_time[upper_i] + np.timedelta64(5, 'm') <= t[i] + np.timedelta64(1, 'm') and u_known[upper_i] <= known[i]:
            if i > ia and u_close[upper_i] * direction < fib - abs(w1 - w2) * 1e-12:
                status = 'FIB_CLOSE_TOO_DEEP'
            if i > ia and upper_i - start >= 96:
                status = 'CANDIDATE_TIMEOUT'
            upper_i += 1
        if not status and low[i] < w2:
            status = 'W2_BROKEN'
        if not status and close[i] > w1:
            status = 'W1_REACHED_FIRST'

        # At bar open only pivots whose second right-hand bar was known then
        # qualify. Native collects all other ordinary lifecycle gates as well.
        last_available = min(i - 1, bisect_left(known, t[i] + np.timedelta64(1, 'ns')) - 1)
        for k in range(i0 + 1 if high_i is None else high_i + 1, last_available - 1):
            if high_i is None and tops[k]:
                high_i = k
            elif high_i is not None and low_i is None and k > high_i and bottoms[k] and low[k] > w2:
                low_i = k
                break
            if low_i is not None:
                break
        if not status and low_i is not None and close[i - 1] <= high[high_i] < close[i]:
            status = 'SAME_BAR' if i == ia else 'LATER_BAR'
        if status:
            break
    else:
        status = 'ARCHIVE_END'
    if status in {'SAME_BAR', 'LATER_BAR'}:
        assert i0 < high_i < low_i < i and known[low_i + 2] <= t[i]
        assert low[low_i] > w2 and close[i - 1] <= high[high_i] < close[i] <= w1
    return dict(setup_id=signal['setup_id'], direction=signal['direction'], outcome=status,
                wave2_bar=t[i0], wave2_price=direction * w2, wave1_price=direction * w1,
                baseline_close_known=ref_known, baseline_close=raw_close[ia],
                decision_bar=t[i], decision_known=known[i], decision_close=raw_close[i],
                rebound_at=t[high_i] if high_i is not None else None,
                rebound_price=direction * high[high_i] if high_i is not None else None,
                pullback_at=t[low_i] if low_i is not None else None,
                pullback_price=direction * low[low_i] if low_i is not None else None,
                pullback_known=known[low_i + 2] if low_i is not None else None,
                minutes_after_baseline=(known[i] - known[ia]) / np.timedelta64(1, 'm'),
                _indices=(i0, ia, i, high_i, low_i))


def render(bars, rows, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(len(rows), 1, figsize=(11, 2.6 * len(rows)), squeeze=False, layout='constrained')
    for ax, row in zip(axes[:, 0], rows):
        w2, baseline, decision, rebound, pullback = row['_indices']
        begin = max(0, w2 - 4)
        part = bars.iloc[begin:decision + 1]
        rising = part.close >= part.open
        color = np.where(rising, '#147f71', '#ac4a47')
        ax.vlines(part.index, part.low, part.high, color=color, linewidth=.8)
        ax.vlines(part.index, part.open, part.close, color=color, linewidth=3)
        ax.axvline(baseline, color='#325f9d', linestyle='--', label='Baseline signal')
        ax.axvline(decision, color='#253142', linestyle=':', label='Decision')
        ax.scatter(w2, row['wave2_price'], color='#a16521', marker='D', s=24, label='M5 W2 extreme', zorder=3)
        ax.axhline(row['wave1_price'], color='#777777', linestyle=':', linewidth=.8, label='M5 W1 end')
        if rebound is not None:
            ax.hlines(row['rebound_price'], rebound, decision, color='#8055a2', label='M1 rebound')
        if pullback is not None:
            ax.scatter(pullback, row['pullback_price'], color='#147f71', s=30, label='M1 pullback', zorder=3)
        ticks = np.unique(np.linspace(begin, decision, 7, dtype=int))
        ax.set_xticks(ticks, bars.bar_time.iloc[ticks].dt.strftime('%H:%M'))
        ax.set_xlim(begin - .6, decision + .6)
        ax.set_title(f"{part.bar_time.iloc[-1]:%Y-%m-%d} | {row['direction']} | {row['outcome']}", loc='left')
        ax.yaxis.get_major_formatter().set_useOffset(False)
        ax.grid(axis='y', alpha=.16)
        ax.legend(loc='best', fontsize=8, ncol=3)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    output = []
    summary = {}
    for window in ['year2025', 'year2024h2']:
        source = ARCHIVE / window / 'off/source'
        lower = read_bars(next(source.glob('*_lower_bars.csv')))
        upper = read_bars(next(source.glob('*_upper_bars.csv')))
        upper = tuple(upper[field].to_numpy() for field in ['bar_time', 'known_at', 'close'])
        high, low = pivots(lower.high.to_numpy(), lower.low.to_numpy())
        with next(source.glob('*_events.csv')).open(encoding='utf-8-sig', newline='') as handle:
            rows = [replay(row, lower, upper, high, low) for row in csv.DictReader(handle, delimiter=';')
                    if row['event_type'] == 'SIGNAL']
        assert len(rows) == (472 if window == 'year2025' else 253)
        examples = []
        for outcome, direction in [('LATER_BAR', 'LONG'), ('LATER_BAR', 'SHORT'), ('SAME_BAR', None),
                                   ('W2_BROKEN', None), ('W1_REACHED_FIRST', None)]:
            selected = next((row for row in rows if row['outcome'] == outcome and
                             (direction is None or direction == row['direction'])), None)
            if selected:
                examples.append(selected)
        render(lower, examples, OUT / f'{window}_cases.png')
        summary[window] = dict(signals=len(rows), counts=dict(Counter(row['outcome'] for row in rows)),
                               plot_examples=[row['setup_id'] for row in examples])
        for row in rows:
            row.pop('_indices')
            output.append(dict(window=window, **row))
    pd.DataFrame(output).to_csv(OUT / 'geometry.csv', index=False)
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
