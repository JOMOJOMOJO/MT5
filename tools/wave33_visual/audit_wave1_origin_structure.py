"""Independent raw-prefix reconstruction of the six W1-origin features.

Reads archived and current CSVs only. No imports from the feature builder.
"""
from pathlib import Path
from collections import Counter
import json

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'reports/backtest/analysis/wave33_wave1_origin_20261030'
RUN = ROOT / 'reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf'
OLD = ROOT / 'reports/backtest/analysis/wave33_winner_features_20261027'
FMT = '%Y.%m.%d %H:%M:%S'
FLAGS = ['retest_prior_outer', 'breaks_prior_outer', 'prior_mature', 'w1_twice_prior_leg',
         'origin_inside_prior_range', 'w1_ge4h']


def time(value):
    return pd.to_datetime(value, format=FMT, errors='coerce')


def raw(path, ids):
    columns = ['event_type', 'setup_id', 'event_at', 'direction', 'wave1_start_time',
               'wave1_start_price', 'wave1_start_known_at', 'wave1_peak_time',
               'wave1_peak_price', 'wave1_peak_known_at', 'wave1_revision',
               'observed_pivot_time', 'observed_pivot_known_at', 'observed_pivot_price',
               'observed_pivot_tf', 'observed_pivot_label']
    pieces = []
    offset = 0
    for block in pd.read_csv(path, sep=';', dtype=str, keep_default_na=False,
                             usecols=columns, chunksize=50000):
        block['rawrow'] = np.arange(offset, offset + len(block))
        offset += len(block)
        keep = ((block.event_type.eq('PIVOT_CONFIRMED') & block.observed_pivot_tf.eq('PERIOD_M5')) |
                (block.setup_id.isin(ids) & block.event_type.isin(['ORDER', 'WAVE1_BREAK'])))
        pieces.append(block.loc[keep])
    data = pd.concat(pieces, ignore_index=True)
    points = data.loc[data.event_type.eq('PIVOT_CONFIRMED')].copy()
    points['pt'] = time(points.observed_pivot_time)
    points['pk'] = time(points.observed_pivot_known_at)
    points['observed'] = time(points.event_at)
    points['price'] = pd.to_numeric(points.observed_pivot_price)
    points['high'] = points.observed_pivot_label.isin(['H', 'HH', 'LH'])
    points = points.sort_values(['pt', 'rawrow'])
    return data, points


def normalize(points, start, first_at, first_row):
    prior = points.loc[points.pt.lt(start) & points.pk.le(first_at) &
                       points.observed.le(first_at) & points.rawrow.lt(first_row)]
    ambiguous = set(prior.loc[prior.pt.duplicated(keep=False), 'pt'])
    result = []
    for p in prior.itertuples(index=False):
        if p.pt in ambiguous:
            result = []
            continue
        v = dict(high=bool(p.high), price=float(p.price), time=p.observed_pivot_time,
                 known=p.observed_pivot_known_at, observed=p.event_at, row=int(p.rawrow))
        if result and result[-1]['high'] == v['high']:
            if (v['high'] and v['price'] > result[-1]['price']) or (not v['high'] and v['price'] < result[-1]['price']):
                result[-1] = v
        else:
            result.append(v)
    return result[-8:]


def main():
    feature_path = OUT / 'structure/features.csv'
    features = pd.read_csv(feature_path)
    differences = []
    counts = Counter()
    sources = [
        (features.loc[features.dataset.eq('native_v198_2025')], RUN / 'off/source/w33h1wait_20261029_050414_UTC_c2978fbf_off_events.csv'),
        (features.loc[features.dataset.eq('archive_v180') & features.year.eq(2020)], ROOT / 'reports/backtest/runs/wave33_v180_2020/20261023_164915_831ff154/v180_b_both/events.csv'),
        (features.loc[features.dataset.eq('archive_v180') & features.year.isin([2023, 2024])], OLD / 'inventory/frozen_v180_2023_2024/events.csv'),
    ]

    def check(row, name, actual, expected):
        counts[name] += 1
        if isinstance(expected, list):
            ok = actual == expected
        elif pd.isna(expected):
            ok = pd.isna(actual)
        elif isinstance(expected, (bool, np.bool_)):
            ok = str(actual).lower() in (['true', '1', '1.0'] if expected else ['false', '0', '0.0'])
        elif isinstance(expected, (float, int, np.number)):
            ok = abs(float(actual) - float(expected)) <= 1e-8
        else:
            ok = actual == expected
        if not ok:
            differences.append({'sample_id': row.sample_id, 'field': name,
                                'actual': str(actual), 'expected': str(expected)})

    for cohort, path in sources:
        data, points = raw(path, set(cohort.setup_id))
        point_map = {int(v.rawrow): dict(high=bool(v.high), price=float(v.price),
                     time=v.observed_pivot_time, known=v.observed_pivot_known_at,
                     observed=v.event_at, row=int(v.rawrow)) for v in points.itertuples(index=False)}
        stride = max(1, len(cohort) // 12)
        for ordinal, row in enumerate(cohort.itertuples(index=False)):
            own = data.loc[data.setup_id.eq(row.setup_id)]
            first = own.loc[own.event_type.eq('WAVE1_BREAK')].iloc[0]
            order = own.loc[own.event_type.eq('ORDER')].iloc[0]
            first_at = time(first.event_at)
            start = time(order.wave1_start_time)
            order_at = time(order.event_at)
            logged = json.loads(row.pre_history_json)
            # Every stored point is independently matched to its original row;
            # a fixed regularly spaced subset also reconstructs the full forward
            # prefix, independently of the builder's optimized reverse traversal.
            for v in logged:
                check(row, 'prehistory_raw_point_identity', [v], [point_map[v['row']]])
                check(row, 'prehistory_point_causal',
                      v['row'] < int(first.rawrow) and time(v['time']) < start and
                      time(v['known']) <= first_at and time(v['observed']) <= first_at, True)
            if ordinal % stride == 0 or ordinal == len(cohort) - 1:
                pre = normalize(points, start, first_at, int(first.rawrow))
                check(row, 'sampled_forward_exact_last8', logged, pre)
            else:
                pre = logged
            check(row, 'first_candidate_row', row.first_candidate_row, int(first.rawrow))
            check(row, 'order_row', row.order_row, int(order.rawrow))
            check(row, 'start_at', row.start_at, order.wave1_start_time)
            check(row, 'peak_at', row.peak_at, order.wave1_peak_time)
            for field in ['wave1_start_known_at', 'wave1_peak_known_at']:
                check(row, field + '_causal', time(order[field]) <= order_at, True)
            side = 1 if order.direction == 'LONG' else -1
            start_price = float(order.wave1_start_price)
            peak_price = float(order.wave1_peak_price)
            span = side * (peak_price - start_price)
            minutes = (time(order.wave1_peak_time) - start).total_seconds() / 60
            check(row, 'w1_span', row.w1_span, span)
            check(row, 'w1_minutes', row.w1_minutes, minutes)
            check(row, 'w1_ge4h', row.w1_ge4h, minutes >= 240)
            check(row, 'revision', row.revision, int(order.wave1_revision))
            if len(pre) < 8:
                for name in FLAGS[:-1]:
                    check(row, name, getattr(row, name), np.nan)
                continue
            highs = [v for v in pre if v['high']]
            lows = [v for v in pre if not v['high']]
            same = max(highs, key=lambda p: (p['price'], p['time'])) if side > 0 else min(lows, key=lambda p: (p['price'], -time(p['time']).value))
            opposite = min(lows, key=lambda p: (p['price'], -time(p['time']).value)) if side > 0 else max(highs, key=lambda p: (p['price'], p['time']))
            gap = side * (peak_price - same['price'])
            outer_fraction = gap / span
            location = side * (start_price - opposite['price']) / (side * (same['price'] - opposite['price']))
            mature = all(side * (a[-j]['price'] - a[-j-1]['price']) > 0 for a in [highs, lows] for j in [1, 2])
            legs = [side * (b['price'] - a['price']) for a, b in zip(pre, pre[1:])
                    if a['high'] == (side < 0) and b['high'] == (side > 0)]
            # Latest same-phase leg must be positive; otherwise this one ratio is unavailable.
            leg = legs[-1] if legs and legs[-1] > 0 else np.nan
            expectations = {'prior_same_price': same['price'], 'prior_same_time': same['time'],
                            'prior_same_known': same['known'], 'prior_opposite_price': opposite['price'],
                            'origin_location': location, 'peak_outer_fraction': outer_fraction,
                            'peak_prior_gap_price': gap, 'peak_prior_gap_r': gap / row.risk_price,
                            'retest_prior_outer': abs(outer_fraction) <= .10,
                            'breaks_prior_outer': outer_fraction > .10, 'prior_mature': mature,
                            'prior_leg_span': leg, 'w1_to_prior_leg': span / leg if pd.notna(leg) else np.nan,
                            'w1_twice_prior_leg': span >= 2 * leg if pd.notna(leg) else np.nan,
                            'origin_inside_prior_range': .25 < location < 1}
            for name, expected in expectations.items():
                check(row, name, getattr(row, name), expected)
    assert len(features) == 1383 and features.loc[features.dataset.eq('native_v198_2025')].shape[0] == 356
    result = {'status': 'PASS_INDEPENDENT_RAW_STRUCTURAL_RECONSTRUCTION' if not differences else 'FAIL',
              'positions': len(features), 'current_native_positions': 356, 'archive_positions': 1027,
              'field_checks': dict(counts), 'total_field_checks': sum(counts.values()),
              'differences': differences, 'native_or_tester_started': False,
              'scope': 'All stored point identities/cutoffs, anchors and six fixed feature values; deterministic forward-prefix reconstruction subset; no outcome-driven threshold selection',
              'limitations': ['Archive exits/proxy uncertainty remain separate from current fixed1R native outcomes',
                              'No native rerun, alternative entry opportunity or counterfactual equity curve',
                              'Previously examined years are not fresh OOS']}
    (OUT / 'independent_structural_audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    cells = pd.read_csv(OUT / 'structure/fixed_cells.csv')
    contrasts = pd.read_csv(OUT / 'structure/fixed_contrasts.csv')
    summary_errors = []
    for (dataset, year), cohort in features.groupby(['dataset', 'year']):
        for flag in FLAGS:
            selected = cells.loc[cells.dataset.eq(dataset) & cells.year.eq(year) &
                                 cells.feature.eq(flag) & cells.scope.eq('ALL')]
            if selected.n.sum() != len(cohort) or abs(selected.net_r.sum() - cohort.net_r.sum()) > 1e-8:
                summary_errors.append([dataset, int(year), flag, 'denominator_or_R_sum'])
            for cell in selected.itertuples():
                subset = cohort.loc[cohort[flag].isna()] if cell.state == 'MISSING' else cohort.loc[cohort[flag].astype(str).eq(cell.state)]
                if len(subset) != cell.n or abs(subset.net_r.sum() - cell.net_r) > 1e-8:
                    summary_errors.append([dataset, int(year), flag, cell.state, 'cell_recalculation'])
    summary = {'status': 'PASS_INDEPENDENT_SUMMARY_CHECKS' if not summary_errors else 'FAIL',
               'checks': {'all24_fixed_feature_denominators': not summary_errors,
                          'contrasts24': len(contrasts) == 24},
               'inference_observations': {
                   'CI95_containing_zero': int(((contrasts.week_cluster_95_low <= 0) & (contrasts.week_cluster_95_high >= 0)).sum()),
                   'family_reference_intervals_containing_zero': int(((contrasts.six_feature_reference_99_167_low <= 0) & (contrasts.six_feature_reference_99_167_high >= 0)).sum())},
               'differences': summary_errors, 'native_started': False,
               'note': 'Intervals including zero do not establish an effect; they do not prove effects are exactly zero.'}
    (OUT / 'independent_summary_audit.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    posthoc_path = OUT / 'structure/posthoc_target_geometry.csv'
    if posthoc_path.exists():
        native = features.loc[features.dataset.eq('native_v198_2025')].copy()
        positions = pd.read_csv(RUN / 'analysis/positions.csv').query("arm=='off'")
        native = native.merge(positions[['setup_id', 'request_tp']], on='setup_id', validate='one_to_one')
        sign = native.direction.map({'LONG': 1, 'SHORT': -1})
        saved = pd.read_csv(posthoc_path).query("dataset=='native_v198_2025'")
        geometry = []
        geometry_errors = []
        for definition, level in [('TP_W1_ENDPOINT', native.peak_price), ('TP_PRE_W1_OUTER_LEVEL', native.prior_same_price)]:
            no_farther = sign * (native.request_tp - level) <= 1e-8
            states = {'TARGET_NO_FARTHER_THAN_LEVEL': level.notna() & no_farther,
                      'TARGET_BEYOND_LEVEL': level.notna() & ~no_farther,
                      'MISSING': level.isna()}
            for state, mask in states.items():
                subset = native.loc[mask]
                record = dict(definition=definition, state=state, n=len(subset),
                              wins=int((subset.net_r > 0).sum()), net_r=float(subset.net_r.sum()))
                geometry.append(record)
                cell = saved.loc[saved.definition.eq(definition) & saved.state.eq(state)].iloc[0]
                if cell.n != record['n'] or cell.wins != record['wins'] or abs(cell.net_r - record['net_r']) > 1e-8:
                    geometry_errors.append(record)
        target_audit = {'status': 'PASS_NATIVE_REQUEST_TP_PRICE_CHECK' if not geometry_errors else 'FAIL',
                        'rows': geometry, 'differences': geometry_errors, 'native_started': False,
                        'note': 'Native request TP vs actual ORDER W1 peak and fixed prior outer price, inclusive of same-price boundary. Posthoc mechanism, not filter evidence.'}
        (OUT / 'independent_native_target_geometry.json').write_text(json.dumps(target_audit, indent=2) + '\n', encoding='utf-8')
        assert not geometry_errors, geometry_errors
    print(json.dumps({k: result[k] for k in ['status', 'positions', 'total_field_checks']}, indent=2))
    assert not differences, differences[:5]
    assert not summary_errors, summary_errors[:5]


if __name__ == '__main__':
    main()
