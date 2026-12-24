"""Six fixed, entry-known descriptive families; no threshold optimization."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
BATCH = ROOT / 'reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e'
SRC = BATCH / 'quarantine/cap_on/source'
OUT = ROOT / 'reports/backtest/analysis/wave33_cap_followup_20261105'
FMT = '%Y.%m.%d %H:%M:%S'
OUT.mkdir(exist_ok=True, parents=True)


def source(suffix):
    paths = list(SRC.glob('*_' + suffix + '.csv'))
    assert len(paths) == 1, suffix
    return paths[0]


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


p = pd.read_csv(BATCH / 'analysis/positions_cap_on.csv')
assert len(p) == 347 and p.setup_id.is_unique
cols = ['event_type', 'event_at', 'setup_id', 'entry_price', 'sl_price', 'tp_price', 'spread_points',
        'risk_points', 'wave1_start_time', 'wave1_peak_time', 'wave1_start_known_at', 'wave1_peak_known_at']
orders = []
for chunk in pd.read_csv(source('events'), sep=';', usecols=cols, dtype=str, keep_default_na=False, chunksize=15000):
    orders.append(chunk.loc[chunk.event_type.eq('ORDER') & chunk.setup_id.isin(p.setup_id)])
o = pd.concat(orders, ignore_index=True)
assert len(o) == 347 and o.setup_id.is_unique
for col in ['entry_price', 'sl_price', 'tp_price', 'spread_points', 'risk_points']:
    o[col] = pd.to_numeric(o[col], errors='raise')
for col in ['event_at', 'wave1_start_time', 'wave1_peak_time', 'wave1_start_known_at', 'wave1_peak_known_at']:
    o[col] = pd.to_datetime(o[col], format=FMT)
assert (o.wave1_start_known_at <= o.event_at).all() and (o.wave1_peak_known_at <= o.event_at).all()
f = p[['setup_id', 'candidate_key', 'direction', 'net_cash', 'net_r', 'risk_money', 'volume', 'entry_msc']].merge(o, on='setup_id', validate='one_to_one')
d = np.where(f.direction.eq('LONG'), 1, -1)
f['request_risk_price'] = d * (f.entry_price - f.sl_price)
assert (f.request_risk_price > 0).all() and (f.risk_points > 0).all()
f['request_tp_r'] = d * (f.tp_price - f.entry_price) / f.request_risk_price
f['spread_over_risk'] = f.spread_points / f.risk_points
f['wave1_duration_minutes'] = (f.wave1_peak_time - f.wave1_start_time).dt.total_seconds() / 60
assert (f.wave1_duration_minutes > 0).all()
f['half'] = np.where(f.event_at < pd.Timestamp('2025-07-01'), 'H1', 'H2')

cap = pd.read_csv(source('wave1_cap'), sep=';')
cap = cap.loc[cap.phase.eq('ORDER_FREEZE') & cap.setup_id.isin(f.setup_id), ['setup_id', 'applied']]
assert len(cap) == 347 and cap.setup_id.is_unique
cap['cap_applied'] = cap.applied.astype(str).str.lower().isin(['true', '1'])
f = f.merge(cap[['setup_id', 'cap_applied']], on='setup_id', validate='one_to_one')

chop = pd.read_csv(source('chop'), sep=';', dtype=str, keep_default_na=False)
chop = chop.loc[chop.source_event.eq('ORDER') & chop.setup_id.isin(f.setup_id)]
assert len(chop) == 347 and chop.setup_id.is_unique
checks = 0
chop_rows = []
for row in chop.itertuples():
    at = pd.to_datetime(row.evaluation_at, format=FMT)
    paths = [pd.to_datetime(x, format=FMT) for x in row.path_known_at.split('|') if x]
    assert all(x <= at for x in paths)
    checks += len(paths)
    ratio = float(row.backtrack_ratio) if row.status in ('CLEAN', 'CHOPPY') else np.nan
    chop_rows.append({'setup_id': row.setup_id, 'chop_at': at, 'chop_ratio': ratio, 'chop_status': row.status})
f = f.merge(pd.DataFrame(chop_rows), on='setup_id', validate='one_to_one')
assert (f.chop_at == f.event_at).all()

# ATR here is explicitly SMA14 of true range, not a fitted or future-normalized statistic.
bars = pd.read_csv(source('upper_bars'), sep=';')
for col in ['bar_time', 'closed_at', 'known_at']:
    bars[col] = pd.to_datetime(bars[col], format=FMT)
assert bars.bar_time.is_monotonic_increasing and bars.known_at.is_monotonic_increasing
assert (bars.closed_at <= bars.known_at).all()
prev = bars.close.shift()
tr = pd.concat([bars.high - bars.low, (bars.high - prev).abs(), (bars.low - prev).abs()], axis=1).max(axis=1)
bars['atr14_sma'] = tr.rolling(14, min_periods=14).mean()
gaps = bars.bar_time.diff().dt.total_seconds().div(60).ne(5)
gaps.iloc[0] = False
bars['atr_window_gap_count'] = gaps.rolling(14, min_periods=14).sum()
available = bars[['known_at', 'closed_at', 'atr14_sma', 'atr_window_gap_count']].rename(columns={'known_at': 'atr_known_at', 'closed_at': 'atr_last_closed_at'})
f = pd.merge_asof(f.sort_values('event_at'), available.sort_values('atr_known_at'),
                  left_on='event_at', right_on='atr_known_at', direction='backward', allow_exact_matches=False)
valid_atr = f.atr14_sma.gt(0)
assert (f.loc[valid_atr, 'atr_known_at'] < f.loc[valid_atr, 'event_at']).all()
assert (f.loc[valid_atr, 'atr_last_closed_at'] < f.loc[valid_atr, 'event_at']).all()
f['sl_over_m5_atr14'] = f.request_risk_price / f.atr14_sma

f['side_cap'] = f.direction + np.where(f.cap_applied, '_SHORTENED', '_BASE1R')
f['request_tp_bin'] = pd.cut(f.request_tp_r, [-np.inf, .5, .75, 1-1e-8, np.inf], right=False,
                              labels=['BELOW_0.5R', '0.5_TO_0.75R', '0.75_TO_1R', 'AT_LEAST_1R']).astype(str)
f['chop_bin'] = np.where(f.chop_ratio.isna(), 'UNAVAILABLE', np.where(f.chop_ratio.ge(.5), 'AT_LEAST_0.5', 'BELOW_0.5'))
quantiles = {}
families = [('side_cap', 'side_cap'), ('request_tp_r', 'request_tp_bin'), ('wave1_chop', 'chop_bin')]
for name in ['spread_over_risk', 'sl_over_m5_atr14', 'wave1_duration_minutes']:
    vals = f[name].dropna()
    cuts = vals.quantile([.25, .5, .75]).to_numpy()
    assert np.all(np.diff(cuts) > 0), (name, cuts)
    quantiles[name] = cuts.tolist()
    out = pd.Series('UNAVAILABLE', index=f.index)
    valid = f[name].notna()
    out.loc[valid] = pd.cut(f.loc[valid, name], [-np.inf, *cuts, np.inf], labels=['Q1', 'Q2', 'Q3', 'Q4'], include_lowest=True).astype(str)
    f[name + '_bin'] = out
    families.append((name, name + '_bin'))


def stats(frame):
    n = len(frame)
    wins = int(frame.net_cash.gt(0).sum())
    losses = int(frame.net_cash.lt(0).sum())
    return {'n': n, 'wins': wins, 'losses': losses, 'win_rate': wins/n if n else None,
            'cash': float(frame.net_cash.sum()), 'r': float(frame.net_r.sum()),
            'mean_r': float(frame.net_r.mean()) if n else None}


rows = []
for family, column in families:
    for group, selected in f.groupby(column, dropna=False):
        base = {'family': family, 'group': group, **stats(selected)}
        for half in ['H1', 'H2']:
            hs = stats(selected.loc[selected.half.eq(half)])
            base.update({half + '_' + k: v for k, v in hs.items()})
        retained = f.loc[~f.index.isin(selected.index)]
        base.update({'hypothetical_skip_lost_winners': int(selected.net_cash.gt(0).sum()),
                     'hypothetical_skip_removed_losers': int(selected.net_cash.lt(0).sum()),
                     'retained_n': len(retained), 'retained_cash_fixed_recorded_sizes': float(retained.net_cash.sum()),
                     'retained_win_rate': float(retained.net_cash.gt(0).mean()) if len(retained) else None,
                     'retained_r': float(retained.net_r.sum()), 'small_cell': len(selected) < 30})
        rows.append(base)
table = pd.DataFrame(rows)
f.to_csv(OUT / 'entry_features.csv', index=False)
table.to_csv(OUT / 'feature_groups.csv', index=False)
distribution = []
for name in ['request_tp_r', 'spread_over_risk', 'sl_over_m5_atr14', 'wave1_duration_minutes', 'chop_ratio']:
    for outcome, selected in [('win', f[f.net_cash.gt(0)]), ('loss', f[f.net_cash.lt(0)])]:
        v = selected[name].dropna()
        distribution.append({'feature': name, 'outcome': outcome, 'available': len(v),
                             'q25': float(v.quantile(.25)), 'median': float(v.median()), 'q75': float(v.quantile(.75))})
pd.DataFrame(distribution).to_csv(OUT / 'outcome_distributions.csv', index=False)
inputs = [BATCH / 'analysis/positions_cap_on.csv'] + [source(x) for x in ['events', 'wave1_cap', 'chop', 'upper_bars']]
record = {'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
          'status': 'DESCRIPTIVE_VIEWED_YEAR_QUARANTINED_NOT_FILTER_VALIDATION',
          'rows': len(f), 'wins': int(f.net_cash.gt(0).sum()), 'losses': int(f.net_cash.lt(0).sum()),
          'families': 6, 'feature_group_rows': len(table), 'label_blind_quartiles': quantiles,
          'order_anchors_known': 347, 'chop_path_known_checks': checks,
          'atr_available': int(valid_atr.sum()), 'atr_definition': 'SMA14(TR), latest known_at strictly before ORDER timestamp',
          'atr_windows_with_non5min_gaps': int(f.atr_window_gap_count.gt(0).sum()),
          'unavailable_chop': int(f.chop_ratio.isna().sum()),
          'split': '2025H1/H2 descriptive; already-viewed year, not OOS or independent validation',
          'hypothetical_skip_scope': 'Bookkeeping only; original volume/cost/positions retained, no downstream entry or sizing recomputation',
          'source_sha256': {p.relative_to(ROOT).as_posix(): sha(p) for p in inputs},
          'native_or_tester_launched': False, 'ea_or_presets_changed': False}
(OUT / 'feature_audit.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: record[k] for k in ['status', 'rows', 'wins', 'losses', 'families', 'feature_group_rows', 'atr_available', 'unavailable_chop']}))
print(table[['family', 'group', 'n', 'wins', 'losses', 'r', 'cash', 'H1_r', 'H2_r']].round(4).to_string(index=False))
