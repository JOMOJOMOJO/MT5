"""Compare the EA's breakout line with the last M5 swing leading to the W1 origin."""
import csv
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

import pandas as pd


out = Path(__file__).resolve().parent
batch = out.parents[2] / 'optimization/wave33_nested_entry_2024h2_2025/20261127_153459_UTC_122ad8f5'
if os.name == 'nt':
    batch = Path('\\\\?\\' + str(batch))


def audit(period):
    folder = batch / period
    positions = pd.read_csv(folder / 'off_positions.csv').set_index('setup_id')
    manifest = json.loads((folder / 'source_manifest.json').read_text(encoding='utf-8'))

    def source(kind):
        path = next((folder / 'off/source').glob(f'*_{kind}.csv'))
        with path.open('rb') as f:
            assert hashlib.file_digest(f, 'sha256').hexdigest() == manifest[path.relative_to(folder).as_posix()]
        return path

    bars = pd.read_csv(source('upper_bars'), sep=';', usecols=['bar_time','known_at','high','low','close']).set_index('bar_time')
    assert bars.index.is_unique and bars.index.is_monotonic_increasing
    high, low = [], []
    matched = set()
    with source('events').open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f, delimiter=';'):
            if row['event_type'] == 'PIVOT_CONFIRMED' and row['observed_pivot_tf'] == 'PERIOD_M5':
                dest = high if row['observed_pivot_label'] in ('HH','LH','H') else low
                dest.append((row['observed_pivot_time'],row['observed_pivot_known_at'],float(row['observed_pivot_price'])))
                continue
            sid = row['setup_id']
            if row['event_type'] != 'WAVE1_BREAK' or sid not in positions.index:
                continue
            assert sid not in matched
            matched.add(sid)
            buy = row['direction'] == 'LONG'
            bar = row['upper_break_bar_time']
            origin = row['wave1_start_time']
            level = row['upper_break_level_time']
            known = (v for v in reversed(high if buy else low) if v[1] <= bar)
            chosen = next(known)
            assert chosen[0] == level and chosen[2] == float(row['upper_break_level'])
            assert origin == positions.loc[sid,'wave1_start_at'] and origin != level
            prior = chosen if level < origin else next(v for v in known if v[0] < origin)
            close = bars.at[bar, 'close']
            d = 1 if buy else -1
            assert d*(close-chosen[2]) > 0 and prior[1] <= bar
            post = bars.loc[origin:bar].iloc[1:]
            extreme = post.high.max() if buy else post.low.min()
            signal = positions.at[sid,'signal_known_at']
            by_signal = bars.loc[origin:signal].iloc[1:]
            by_signal = by_signal.loc[by_signal.known_at <= signal]
            assert bar in by_signal.index
            yield dict(period=period,setup_id=sid,direction=row['direction'],break_bar=bar,origin_time=origin,
                       origin_price=row['wave1_start_price'],ea_level_time=level,ea_level=chosen[2],
                       preceding_level_time=prior[0],preceding_level=prior[2],break_close=close,
                       level_after_origin=level>origin,close_past_preceding=d*(close-prior[2])>0,
                       high_low_past_preceding_since_origin=d*(extreme-prior[2])>0,
                       closed_past_at_least_once_by_signal=(d*(by_signal.close-prior[2])>0).any())
    assert len(matched) == len(positions)


if __name__ == '__main__':
    rows = [r for period in ['year2024h2','year2025'] for r in audit(period)]
    with (out / 'positions.csv').open('w', encoding='utf-8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(Counter((r['period'],r['level_after_origin'],r['close_past_preceding']) for r in rows))
    print(next(r for r in rows if r['direction']=='LONG' and r['period']=='year2025'
               and not r['high_low_past_preceding_since_origin']))
