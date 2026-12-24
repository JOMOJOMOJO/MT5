"""Find the first adverse M1 close while the original position was open."""
import csv
import hashlib
import json
import os
from pathlib import Path

import pandas as pd

root = Path(__file__).resolve().parents[2]
if os.name == 'nt':
    root = Path('\\\\?\\' + str(root))
batch = root / 'reports/optimization/wave33_nested_entry_2024h2_2025/20261127_153459_UTC_122ad8f5'
out = root / 'reports/backtest/analysis/wave33_break_failure_exit_20261128'
fmt = '%Y.%m.%d %H:%M:%S'


def hash_file(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def observe(window):
    path = batch / window
    manifest = json.loads((path / 'source_manifest.json').read_text(encoding='utf-8'))
    sources = {name: next((path / 'off/source').glob('*_' + name + '.csv')) for name in ['events', 'lower_bars']}
    for file in sources.values():
        assert hash_file(file) == manifest[file.relative_to(path).as_posix()]
    positions = pd.read_csv(path / 'off_positions.csv', usecols=['setup_id', 'direction', 'entry_msc', 'exit_msc',
                                                                 'entry_price', 'net_cash', 'net_r'])
    with sources['events'].open(encoding='utf-8-sig', newline='') as f:
        levels = {row['setup_id']: float(row['trigger_line_price']) for row in csv.DictReader(f, delimiter=';')
                  if row['event_type'] == 'SIGNAL'}
    bars = pd.read_csv(sources['lower_bars'], sep=';', usecols=['bar_time', 'known_at', 'close'])
    known = pd.to_datetime(bars.known_at, format=fmt).to_numpy(dtype='datetime64[ms]').astype('int64')
    bid = bars.close.to_numpy()
    assert (known[1:] >= known[:-1]).all()
    for p in positions.itertuples():
        level = levels[p.setup_id]
        assert level > 0
        direction = 1 if p.direction == 'LONG' else -1
        # Known_at is logged to seconds. Exclude overlaps with the known
        # second of either fill or exit.
        start = known.searchsorted(p.entry_msc, side='right')
        end = known.searchsorted(p.exit_msc - 999, side='left')
        crossed = next((i for i in range(start, end) if direction * (bid[i] - level) < 0), None)
        yield dict(window=window, setup_id=p.setup_id, direction=p.direction, trigger_price=level,
                   entry_msc=p.entry_msc, exit_msc=p.exit_msc, flagged=crossed is not None,
                   failure_known_at=bars.known_at.iloc[crossed] if crossed is not None else '',
                   failure_bid=float(bid[crossed]) if crossed is not None else None,
                   delay_min=(int(known[crossed]) - p.entry_msc) / 60000 if crossed is not None else None,
                   original_net_cash=p.net_cash, original_net_r=p.net_r)


def main():
    windows = ['year2025', 'year2024h2']
    data = pd.DataFrame(row for window in windows for row in observe(window))
    out.mkdir(exist_ok=True, parents=True)
    data.to_csv(out / 'observations.csv', index=False)
    stats = {}
    for window, g in data.groupby('window'):
        sample = g.loc[g.flagged]
        stats[window] = dict(positions=len(g), flagged=len(sample),
                             flagged_winners=int(sample.original_net_cash.gt(0).sum()),
                             flagged_losers=int(sample.original_net_cash.lt(0).sum()),
                             unflagged_winners=int(g.loc[~g.flagged, 'original_net_cash'].gt(0).sum()),
                             unflagged_losers=int(g.loc[~g.flagged, 'original_net_cash'].lt(0).sum()),
                             median_delay_minutes=sample.delay_min.median(),
                             mean_original_win_r=g.loc[g.original_net_cash.gt(0), 'original_net_r'].mean(),
                             mean_original_loss_r=g.loc[g.original_net_cash.lt(0), 'original_net_r'].mean())
    assert stats['year2025']['positions'] == 347 and stats['year2024h2']['positions'] == 188
    (out / 'summary.json').write_text(json.dumps(stats, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(stats))


if __name__ == '__main__':
    main()
