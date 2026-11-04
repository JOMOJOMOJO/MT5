"""Independent causal/geometry audit of the full-position 1R HTF study.

Only archived exports are read. No MetaTrader, tester, or EA is launched.
The centered-window pivot reconstruction deliberately does not import the
streaming feature generator. Post-entry observations are not entry filters.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'reports/backtest/analysis/wave33_htf_wave1_rr1_20261028'
PRIOR = ROOT / 'reports/backtest/analysis/wave33_winner_features_20261027'
FMT = '%Y.%m.%d %H:%M:%S'


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            value.update(block)
    return value.hexdigest()


def epochs(values):
    if len(values) == 1:
        return np.array([scalar_epoch(values.iloc[0])], dtype=np.int64)
    return pd.to_datetime(values, format=FMT).to_numpy(dtype='datetime64[ns]').astype('int64') // 10**9


@lru_cache(maxsize=100000)
def scalar_epoch(value):
    return int(datetime.strptime(str(value), FMT).replace(tzinfo=timezone.utc).timestamp())


def aggregate_raw(path, seconds):
    raw = pd.read_csv(path, sep=';', usecols=['bar_time', 'closed_at', 'known_at', 'open', 'high', 'low', 'close'])
    raw['t'] = epochs(raw.bar_time)
    raw['closed'] = epochs(raw.closed_at)
    raw['known'] = epochs(raw.known_at)
    assert raw.t.is_unique and raw.t.is_monotonic_increasing
    assert raw.t.mod(60).eq(0).all() and raw.closed.sub(raw.t).eq(60).all()
    assert raw.known.ge(raw.closed).all()
    raw['bucket'] = raw.t - raw.t.mod(seconds)
    groups = raw.groupby('bucket', sort=True)
    count = groups.t.nunique()
    bars = groups.agg(open=('open', 'first'), high=('high', 'max'), low=('low', 'min'),
                      close=('close', 'last'), known=('known', 'max'))
    bars = bars.loc[count.eq(seconds // 60)].copy()
    bars['closed'] = bars.index + seconds
    assert bars.known.ge(bars.closed).all() and bars.known.is_monotonic_increasing
    return raw, bars, {'m1_rows': len(raw), 'complete_buckets': len(bars),
                       'dropped_buckets': int(count.ne(seconds // 60).sum()),
                       'source_seconds': seconds, 'scheduled_m1_per_bucket': seconds // 60}


def value(line, at):
    return line['p1'] if line['t1'] == line['t2'] else (
        line['p1'] + (line['p2'] - line['p1']) * (at - line['t1']) / (line['t2'] - line['t1']))


def independent_snapshot(bars, cut):
    """Strict +/-2 retained-bar pivots and deterministic source A/B/C channel."""
    source = bars.loc[bars.known.le(cut) & bars.closed.le(cut)]
    if not len(source):
        return [], pd.DataFrame(), source
    high = pd.Series(True, index=source.index)
    low = high.copy()
    for offset in [-2, -1, 1, 2]:
        high &= source.high.gt(source.high.shift(offset))
        low &= source.low.lt(source.low.shift(offset))
    available = pd.concat([source.known.shift(k) for k in [-2, -1, 0, 1, 2]], axis=1).max(axis=1)
    oldest = source.index[max(0, len(source) - 256)]
    pivots = []
    for is_high, mask, column in [(True, high, 'high'), (False, low, 'low')]:
        for when in source.index[mask]:
            if when >= oldest:
                pivots.append({'time': int(when), 'known': int(available.loc[when]),
                               'price': float(source.at[when, column]), 'is_high': is_high})
    pivots.sort(key=lambda p: (p['time'], not p['is_high']))
    pairs = {}
    lines = []

    def build(kind, first, second):
        return {'kind': kind, 't1': first['time'], 't2': second['time'],
                'p1': first['price'], 'p2': second['price'],
                'known_at': max(first['known'], second['known']),
                'origin1_known_at': first['known'], 'origin2_known_at': second['known'],
                'third_time': 0, 'third_known_at': 0, 'third_price': 0.,
                'channel_width': 0., 'channel_direction': 0, 'channel_parallel': False}

    for is_high, label in [(True, 'HIGH'), (False, 'LOW')]:
        pair = [p for p in pivots if p['is_high'] == is_high][-2:]
        pairs[is_high] = pair
        if pair:
            lines.append(build('HORIZONTAL_' + label, pair[-1], pair[-1]))
        if len(pair) == 2:
            lines.append(build('TREND_' + label, *pair))
    highs, lows = pairs[True], pairs[False]
    rising = len(lows) == 2 and lows[1]['price'] > lows[0]['price']
    falling = len(highs) == 2 and highs[1]['price'] < highs[0]['price']
    selected = ((lows, 1) if rising and (not falling or lows[1]['time'] >= highs[1]['time'])
                else ((highs, -1) if falling else None))
    if selected:
        pair, direction = selected
        base = build('CHANNEL_BASE', *pair)
        candidates = [(direction * (p['price'] - value(base, p['time'])), p['time'], p)
                      for p in pivots if p['is_high'] == (direction > 0)
                      and base['t1'] <= p['time'] <= base['t2']]
        candidates = [p for p in candidates if p[0] > 0]
        if candidates:
            width, _, third = max(candidates, key=lambda p: (p[0], p[1]))
            base.update(third_time=third['time'], third_known_at=third['known'], third_price=third['price'],
                        channel_width=width, channel_direction=direction,
                        known_at=max(base['known_at'], third['known']))
            parallel = {**base, 'kind': 'CHANNEL_PARALLEL', 'channel_parallel': True,
                        'p1': base['p1'] + direction * width, 'p2': base['p2'] + direction * width}
            if min(parallel['p1'], parallel['p2']) > 0:
                lines.extend((base, parallel))
    return lines, pd.DataFrame(pivots), source


def barrier_possible(trade, bars, spread):
    """Independent vectorized first-barrier set, including entry/minute ambiguity."""
    entry = pd.Timestamp(int(trade.fill_msc), unit='ms')
    grid = pd.date_range(entry.floor('min'), (entry + pd.Timedelta(hours=24)).floor('min'), freq='min')
    b = bars.reindex(grid)
    direction = 1 if trade.direction == 'LONG' else -1
    target = float(trade.entry_price) + direction * float(trade.risk_price)
    stop = float(trade.initial_sl)
    opening = b.open.to_numpy() + spread
    high = b.high.to_numpy() + spread
    low = b.low.to_numpy() + spread
    fav, adv = (high, low) if direction == 1 else (low, high)
    tp = direction * (fav - target) >= -1e-9
    sl = direction * (adv - stop) <= 1e-9
    outcomes = set()
    if np.isnan(opening[0]):
        return 'UNKNOWN'
    if tp[0]:
        outcomes.add('TP')
    if sl[0]:
        outcomes.add('SL')
    terminal = tp | sl | np.isnan(opening)
    terminal[0], terminal[-1] = False, True
    at = int(np.flatnonzero(terminal)[0])
    if np.isnan(opening[at]):
        outcomes.add('UNKNOWN')
    elif at == len(grid) - 1:
        if tp[at]:
            outcomes.add('TP')
        if sl[at]:
            outcomes.add('SL')
        outcomes.add('TIMEOUT')
    elif direction * (opening[at] - target) >= -1e-9:
        outcomes.add('TP')
    elif direction * (opening[at] - stop) <= 1e-9:
        outcomes.add('SL')
    else:
        if tp[at]:
            outcomes.add('TP')
        if sl[at]:
            outcomes.add('SL')
    return '|'.join(sorted(outcomes))


def cross_sequence(line, raw, first, last, direction):
    """Close-based crossings after availability; moving-line crossing is tagged."""
    g = raw.loc[raw.t.ge(first) & raw.closed.le(last) & raw.known.le(last)].copy()
    sequence = []
    for bar in g.itertuples():
        prior = raw.loc[raw.t.eq(bar.t - 60)]
        if not len(prior) or int(prior.closed.iloc[0]) != bar.t:
            continue
        previous = prior.iloc[0]
        if previous.known > bar.closed or max(line['known_at'], previous.known) > bar.t:
            continue
        old, new = value(line, bar.t), value(line, bar.closed)
        side = 1 if previous.close <= old and bar.close > new else (
            -1 if previous.close >= old and bar.close < new else 0)
        if side:
            sequence.append({'at': int(bar.closed), 'direction': side,
                             'favorable': side == direction,
                             'line_move_dominated': abs(new - old) >= abs(bar.close - previous.close)})
    return sequence


def optional_bool(value):
    if str(value).strip().lower() in ['', 'nan', 'none', '<na>']:
        return None
    assert str(value).lower() in ['true', 'false', '1', '0']
    return str(value).lower() in ['true', '1']


def independent_events(line, raw, at, direction, entry, risk):
    end = at // 60 * 60
    x = raw.loc[raw.t.ge(end - 3660) & raw.t.lt(end)].copy()
    if len(x) != 61 or not np.array_equal(x.t.to_numpy(), np.arange(end - 3660, end, 60)):
        return [None] * 3
    if not x.known.le(at).all() or not x.closed.le(at).all():
        return [None] * 3
    previous, current = x.iloc[:-1], x.iloc[1:]
    if line['known_at'] > current.t.iloc[0]:
        return [None] * 3
    old = direction * (previous.close.to_numpy() - np.array([value(line, t) for t in previous.closed]))
    new = direction * (current.close.to_numpy() - np.array([value(line, t) for t in current.closed]))
    favorable = np.flatnonzero((old <= 0) & (new > 0))
    adverse = np.flatnonzero((old >= 0) & (new < 0))
    last = int(favorable[-1]) if len(favorable) else None
    held = last is not None and len(new) - last - 1 >= 3 and bool(np.all(new[last + 1:] > 0))
    false_break = bool(len(favorable) and len(adverse) and favorable[0] < adverse[-1])
    retest = False
    distance = direction * (value(line, at) - entry) / risk
    if last is not None and -.5 <= distance <= 0 and new[-1] > 0:
        for i in range(last + 1, len(current)):
            bar = current.iloc[i]
            low, high = sorted((value(line, bar.t), value(line, bar.closed)))
            if bar.low <= high and bar.high >= low and new[i] > 0:
                retest = True
                break
    return [bool(held), bool(false_break), bool(retest)]


def choose_sample(features, labels):
    """Thirty full-1R decisive cases: 15 TP/15 SL, all four years."""
    f = features.merge(labels[['sample_id', 'status']], on='sample_id', validate='one_to_one')
    f['hash'] = f.sample_id.map(lambda s: hashlib.sha256(s.encode()).hexdigest())
    chosen = []
    for year, count in [(2020, 4), (2023, 4), (2024, 4), (2025, 3)]:
        for status in ['CONFIRMED_WIN', 'CONFIRMED_LOSS']:
            g = f.loc[f.year.eq(year) & f.status.eq(status)].sort_values('hash')
            assert len(g) >= count
            chosen.append(g.head(count))
    sample = pd.concat(chosen)
    assert len(sample) == 30 and sample.sample_id.is_unique
    assert sample.status.eq('CONFIRMED_WIN').sum() == 15
    return sample


def stat_checks(features, primary):
    path = OUT / 'feature_groups.csv'
    if not path.exists():
        return {'state': 'PENDING_STATISTICAL_EXPORTS'}
    groups = pd.read_csv(path, keep_default_na=False)
    inference = pd.read_csv(OUT / 'inference.csv', keep_default_na=False)
    flags = [f'{tf}_{name}' for tf in ['h1', 'h4'] for name in [
        'obstacle_within_1r', 'obstacle_near_w1_peak', 'external_obstacle',
        'breakout_held_3', 'favorable_then_adverse', 'breakout_retest_candidate']]
    merged = features.merge(primary[['sample_id', 'status', 'possible_results']], on='sample_id', validate='one_to_one')
    for row in groups.itertuples():
        assert row.feature in flags and row.value in ['TRUE', 'FALSE', 'UNKNOWN']
        g = merged.loc[merged.year.eq(row.year)]
        values = g[row.feature].map(optional_bool)
        mask = values.isna() if row.value == 'UNKNOWN' else values.eq(row.value == 'TRUE')
        g = g.loc[mask]
        assert len(g) == row.n and g.sample_id.is_unique
        for status, field in [('CONFIRMED_WIN', 'confirmed_win'), ('CONFIRMED_LOSS', 'confirmed_loss'),
                              ('TIMEOUT', 'timeout'), ('AMBIGUOUS', 'ambiguous'), ('CENSORED', 'censored')]:
            assert g.status.eq(status).sum() == getattr(row, field)
        unknown = g.status.isin(['AMBIGUOUS', 'CENSORED']) & g.possible_results.str.contains('TP|UNKNOWN', regex=True)
        if len(g):
            lower = g.status.eq('CONFIRMED_WIN').sum() / len(g)
            upper = (g.status.eq('CONFIRMED_WIN').sum() + unknown.sum()) / len(g)
            assert abs(lower - float(row.tp_rate_lower_all)) < 1e-12
            assert abs(upper - float(row.tp_rate_upper_all)) < 1e-12
    # Recompute confirmed-only Fisher and planned Holm family without importing
    # the statistics implementation; incomplete data stay out of binary tests.
    from scipy.stats import fisher_exact
    for year in [2020, 2023, 2024, 2025]:
        test = inference.loc[inference.year.eq(year)]
        assert len(test) == 12 and test.feature.nunique() == 12
        values = []
        for row in test.itertuples():
            g = groups.loc[groups.year.eq(year) & groups.feature.eq(row.feature)].set_index('value')
            a, b = g.loc['TRUE'], g.loc['FALSE']
            if a.n and b.n:
                assert abs(float(row.difference_identification_lower) - (
                    float(a.tp_rate_lower_all) - float(b.tp_rate_upper_all))) < 1e-12
                assert abs(float(row.difference_identification_upper) - (
                    float(a.tp_rate_upper_all) - float(b.tp_rate_lower_all))) < 1e-12
            else:
                assert row.difference_identification_lower == row.difference_identification_upper == ''
            p = (float(fisher_exact([[a.confirmed_win, a.confirmed_loss],
                                    [b.confirmed_win, b.confirmed_loss]]).pvalue)
                 if a.decisive_n and b.decisive_n else np.nan)
            if np.isfinite(p):
                assert abs(p - float(row.fisher_confirmed_only_p_two_sided)) < 1e-12
                values.append((row.feature, p))
        running = 0.
        for rank, (name, p) in enumerate(sorted(values, key=lambda pair: pair[1])):
            running = max(running, min(1., (12 - rank) * p))
            actual = test.loc[test.feature.eq(name), 'fisher_holm12_p'].iloc[0]
            assert abs(running - float(actual)) < 1e-12
    selection_path = OUT / 'selection_2020.json'
    frozen = json.loads(selection_path.read_text(encoding='utf-8'))
    records = frozen['selection']['all_2020_records']
    eligible = [r for r in records if r['true_n'] >= 30 and r['false_n'] >= 30 and r['true_tp_rate_lower_all'] > .515]
    eligible.sort(key=lambda r: (-r['worst_case_ideal_mean_r_after_003'], r['feature']))
    nominee = eligible[0]['feature'] if eligible else None
    assert nominee == frozen['selection']['nominated_feature']
    validation = json.loads((OUT / 'validation.json').read_text(encoding='utf-8'))
    assert sha(selection_path) == validation['selection_sha256']
    assert validation['payoff'].startswith('FULL_FIXED1R_NO_PARTIAL_NO_TRAIL_NO_OPPOSITE_EXIT')
    for rel, expected in frozen['selection']['input_hashes'].items():
        assert sha(ROOT / rel) == expected
    return {'state': 'PASS', 'group_rows': len(groups), 'planned_test_rows': len(inference),
            'nomination_reproduced': nominee, 'frozen_selection_sha256': sha(selection_path),
            'scope': 'one unique original position per group; all unknowns retained; partial PnL not target'}


def main():
    features = pd.read_csv(OUT / 'entry_features.csv', keep_default_na=False)
    lines = pd.read_csv(OUT / 'line_features.csv', keep_default_na=False)
    anchors = pd.read_csv(OUT / 'wave1_anchors.csv', keep_default_na=False)
    meta = pd.read_csv(PRIOR / 'paths/metadata.csv', keep_default_na=False)
    labels = pd.read_csv(PRIOR / 'paths/barrier_labels.csv', keep_default_na=False)
    primary = labels.loc[labels.rr.eq(1) & labels.price_model.isin(['LONG_BID_OHLC', 'SHORT_FIXED_ENTRY_SPREAD_PROXY'])]
    assert len(features) == len(anchors) == len(primary) == len(meta) == 1127
    assert features.sample_id.is_unique and primary.sample_id.is_unique
    assert set(features.sample_id) == set(anchors.sample_id) == set(primary.sample_id) == set(meta.sample_id)
    assert features.groupby('year').size().to_dict() == {2020: 353, 2023: 301, 2024: 373, 2025: 100}
    assert not lines.duplicated(['sample_id', 'source_tf', 'line_kind']).any()
    manifest = json.loads((OUT / 'source_manifest.json').read_text(encoding='utf-8'))
    assert manifest['outcomes_read'] is False
    source_checks = []
    for rel, item in manifest['sources_before'].items():
        actual = sha(ROOT / rel)
        assert actual == item['sha256'] == manifest['sources_after'][rel]['sha256']
        source_checks.append({'path': rel, 'sha256': actual, 'unchanged': True})
    source_map = {}
    for cohort, g in features.groupby('cohort'):
        if cohort == 'current_2025_v192':
            current = json.loads((ROOT / 'reports/backtest/analysis/wave33_regime_diagnosis_20261027/source_manifest.json').read_text(encoding='utf-8'))
            for run in g.run.unique():
                source_map[run] = ROOT / current[run]['source']['lower_bars']['path']
        elif cohort == 'archive_2020_v180B':
            source_map[cohort] = ROOT / 'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/lower_bars.csv'
        else:
            source_map[cohort] = ROOT / 'reports/backtest/analysis/wave33_winner_features_20261027/inventory/frozen_v180_2023_2024/lower_bars.csv'
    sample = choose_sample(features, primary)
    original = meta.set_index('sample_id')
    selected_checks = []
    source_buckets = []
    all_geometry_checks = 0
    source_anchor_checks = 0
    barrier_checks = 0
    primary_checks = 0
    shifted_parallel_checks = 0
    for source_id, path in source_map.items():
        subset = features.loc[features.run.eq(source_id)] if source_id.startswith('native_') else features.loc[features.cohort.eq(source_id)]
        raw, h1, audit1 = aggregate_raw(path, 3600)
        _, h4, audit4 = aggregate_raw(path, 14400)
        raw = raw.set_index('t', drop=False)
        pools = {'PERIOD_H1': h1, 'PERIOD_H4': h4}
        source_buckets.extend([{'source_id': source_id, **audit1}, {'source_id': source_id, **audit4}])
        ids = set(subset.sample_id)
        glines = lines.loc[lines.sample_id.isin(ids)]
        trades = subset.set_index('sample_id')
        for row in glines.itertuples():
            t = trades.loc[row.sample_id]
            l = {'t1': int(epochs(pd.Series([row.a_at]))[0]), 't2': int(epochs(pd.Series([row.b_at]))[0]),
                 'p1': row.geometry1_price, 'p2': row.geometry2_price, 'known_at': row.line_known_epoch}
            assert max(int(epochs(pd.Series([row.a_known_at]))[0]), int(epochs(pd.Series([row.b_known_at]))[0]),
                       int(epochs(pd.Series([row.c_known_at]))[0]) if row.c_known_at else 0) == row.line_known_epoch <= t.order_epoch
            assert abs(value(l, t.order_epoch) - row.line_at_entry) < 1e-8
            d = 1 if t.direction == 'LONG' else -1
            assert abs(d * (row.line_at_entry - t.planned_entry) / t.planned_risk - row.distance_r) < 1e-8
            assert abs(value(l, t.wave1_start_epoch) - row.line_at_w1_start_projected) < 1e-8
            assert abs(value(l, t.wave1_peak_epoch) - row.line_at_w1_peak_projected) < 1e-8
            assert optional_bool(row.line_available_at_w1_start) == (row.line_known_epoch <= t.wave1_start_epoch)
            assert optional_bool(row.line_available_at_w1_peak) == (row.line_known_epoch <= t.wave1_peak_epoch)
            assert optional_bool(row.w1_projection_retrospective) is True
            bars = pools[row.source_tf]
            anchor_high = ('HIGH' in row.line_kind) if not row.line_kind.startswith('CHANNEL') else row.channel_direction < 0
            column = 'high' if anchor_high else 'low'
            assert abs(float(bars.at[l['t1'], column]) - row.a_price) < 1e-8
            assert abs(float(bars.at[l['t2'], column]) - row.b_price) < 1e-8
            source_anchor_checks += 2
            if row.c_at:
                ct = int(epochs(pd.Series([row.c_at]))[0])
                assert abs(float(bars.at[ct, 'low' if anchor_high else 'high']) - float(row.c_price)) < 1e-8
                assert l['t1'] <= ct <= l['t2']
                source_anchor_checks += 1
            if optional_bool(row.channel_parallel):
                shift = row.channel_direction * row.channel_width
                assert abs(row.geometry1_price - row.a_price - shift) < 1e-8
                assert abs(row.geometry2_price - row.b_price - shift) < 1e-8
                assert abs(value(l, ct) - float(row.c_price)) < 1e-8
                shifted_parallel_checks += 1
            all_geometry_checks += 1
        # Recompute every full1R primary barrier set, not the old partial-exit labels.
        b = raw[['open', 'high', 'low', 'close']].copy()
        b.index = pd.to_datetime(b.index, unit='s')
        for label in primary.loc[primary.sample_id.isin(ids)].itertuples():
            t = original.loc[label.sample_id]
            spread = float(t.entry_spread_price) if label.price_model == 'SHORT_FIXED_ENTRY_SPREAD_PROXY' else 0.
            assert barrier_possible(t, b, spread) == label.possible_results, label.sample_id
            barrier_checks += 1
        for t in sample.loc[sample.sample_id.isin(ids)].itertuples():
            for tf, short in [('PERIOD_H1', 'h1'), ('PERIOD_H4', 'h4')]:
                rebuilt, pivots, prefix = independent_snapshot(pools[tf], t.order_epoch)
                saved = glines.loc[glines.sample_id.eq(t.sample_id) & glines.source_tf.eq(tf)]
                assert set(saved.line_kind) == {l['kind'] for l in rebuilt}
                for l in rebuilt:
                    r = saved.loc[saved.line_kind.eq(l['kind'])].iloc[0]
                    assert l['t1'] == epochs(pd.Series([r.a_at]))[0] and l['t2'] == epochs(pd.Series([r.b_at]))[0]
                    for key, col in [('p1', 'geometry1_price'), ('p2', 'geometry2_price'), ('known_at', 'line_known_epoch'),
                                     ('channel_width', 'channel_width'), ('third_price', 'c_price')]:
                        expected = 0 if r[col] == '' else float(r[col])
                        assert abs(l[key] - expected) < 1e-8, (t.sample_id, tf, l['kind'], key)
                # Independent one-trade primary aggregation, using all source families.
                unique = saved.loc[saved.unique_geometry.astype(str).str.lower().eq('true')]
                d = 1 if t.direction == 'LONG' else -1
                ahead = unique.loc[unique.distance_r.gt(0)].sort_values('distance_r')
                nearest_ahead = ahead.iloc[0] if len(ahead) else None
                expected = [None] * 3
                if len(unique):
                    within = nearest_ahead is not None and nearest_ahead.distance_r <= 1
                    expected = [within, bool(within and abs(nearest_ahead.line_at_entry - t.wave1_peak_price) / t.planned_risk <= .25),
                                bool(any((r.distance_r > 0 and r.distance_r <= 1 and epochs(pd.Series([r.b_at]))[0] <= t.wave1_start_epoch)
                                         for r in unique.itertuples()))]
                event_expected = [None] * 3
                nearest = saved.loc[saved.is_nearest.astype(str).str.lower().eq('true')]
                if len(nearest):
                    assert len(nearest) == 1
                    r = nearest.iloc[0]
                    assert abs(abs(r.distance_r) - unique.distance_r.abs().min()) < 1e-10
                    l = next(l for l in rebuilt if l['kind'] == r.line_kind)
                    event_expected = independent_events(l, raw, t.order_epoch, d, t.planned_entry, t.planned_risk)
                names = ['obstacle_within_1r', 'obstacle_near_w1_peak', 'external_obstacle',
                         'breakout_held_3', 'favorable_then_adverse', 'breakout_retest_candidate']
                actual = [optional_bool(getattr(t, short + '_' + name)) for name in names]
                assert expected + event_expected == actual, (t.sample_id, tf, expected + event_expected, actual)
                primary_checks += len(names)
                selected_checks.append({'sample_id': t.sample_id, 'year': t.year, 'status': t.status,
                    'source_tf': tf, 'direction': t.direction, 'line_rows': len(saved),
                    'source_prefix_bars': len(prefix), 'known_pivots': len(pivots),
                    'all_6_primary_flags_recomputed': True, 'independent_geometry_pass': True})
        print(json.dumps({'source_id': source_id, 'lines_checked': len(glines), 'barriers_checked': len(subset)}), flush=True)
    assert len(selected_checks) == 60 and primary_checks == 360 and barrier_checks == 1127
    stats = stat_checks(features, primary)
    pd.DataFrame(selected_checks).to_csv(OUT / 'selected_checks.csv', index=False)
    result = {'status': 'PASS_OFFLINE_WITH_MEASUREMENT_LIMITS', 'original_unique_entries': len(features),
              'all_saved_line_geometry_rows': all_geometry_checks, 'real_source_price_checks': source_anchor_checks,
              'shifted_parallel_ABC_checks': shifted_parallel_checks, 'independent_fixed1R_barrier_sets': barrier_checks,
              'balanced_geometry_positions': 30, 'timeframe_position_checks': 60, 'primary_flag_checks': primary_checks,
              'statistical_exports': stats, 'source_buckets': source_buckets,
              'input_hashes_unchanged': source_checks, 'native_terminal_started': False, 'ea_changed': False,
              'limitations': ['partial-exit native PnL is not used as outcome',
                 'M1 OHLC barrier sets cannot resolve intraminute sequencing or native Ask quotes',
                 'fixed entry-spread proxy is not historical Ask; fees/gap fills not observed',
                 'strict complete H1/H4 buckets exclude partial sessions and do not certify native HTF equivalence',
                 'entry-known geometry projections onto earlier W1 are retrospective unless availability flags true',
                 'crossing or OHLC envelope contact is association, not evidence of order-flow causation',
                 'archived years were previously examined; temporal replication is not untouched OOS']}
    (OUT / 'audit.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    (OUT / 'independent_review.md').write_text(
        '# Independent review\n\n'
        f'- Result: `{result["status"]}`. No MT5/EA launch or strategy changes.\n'
        f'- All {all_geometry_checks:,} saved line rows: projected level, known-at cutoff, real A/B source prices, and C/source shift checked.\n'
        f'- {shifted_parallel_checks:,} parallel lines retain genuine base A/B and pass through genuine opposite C after translation.\n'
        '- Thirty original positions (15 fixed1R TP / 15 fixed1R SL across 2020/2023/2024/2025) independently reconstructed from raw M1 for both H1/H4. '
        'All 360 primary flags agree. This sample audits code, not profitability.\n'
        '- All 1,127 full-position fixed1R primary barrier sets independently agree; original partial/trailing exits are ignored. '
        'Ambiguous and censored cases remain unresolved; they are not relabeled as losses.\n'
        f'- Statistical export recount: `{stats["state"]}`.\n\n'
        'The geometry is a deterministic latest-pivot construction, not every possible discretionary line. '
        'Missing partial-session HTF bars, exported warm-up, broker-clock assumptions, entry-policy selection, fixed-spread Ask proxy, '
        'and OHLC timing prevent a native execution/profitability claim. '
        'A line formed after a Wave1 candle can be projected backward for shape comparison, but was not available at that earlier candle. '
        'Post-entry relations must not be used as entry-known predictors.\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k not in ['input_hashes_unchanged', 'source_buckets']}, indent=2), flush=True)


if __name__ == '__main__':
    main()
