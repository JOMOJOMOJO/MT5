"""Independent source/causality accounting for the W1-origin observation study.

Only reads the frozen 2025 OFF run. Does not start MT5 or change EA inputs.
"""
from pathlib import Path
import hashlib
import json

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / 'reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf'
OUT = ROOT / 'reports/backtest/analysis/wave33_wave1_origin_20261030'
PREFIX = 'w33h1wait_20261029_050414_UTC_c2978fbf_off_'
FMT = '%Y.%m.%d %H:%M:%S'


def source(kind):
    return BATCH / 'off/source' / (PREFIX + kind + '.csv')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    p = pd.read_csv(BATCH / 'analysis/positions.csv')
    p = p.loc[p.arm.eq('off')].copy()
    need = ['event_at', 'event_type', 'setup_id', 'upper_tf', 'lower_tf', 'direction',
            'wave1_start_time', 'wave1_start_known_at', 'wave1_peak_time',
            'wave1_peak_known_at', 'wave1_revision', 'observed_pivot_time',
            'observed_pivot_known_at', 'observed_pivot_tf', 'observed_pivot_label']
    e = pd.read_csv(source('events'), sep=';', usecols=need, dtype=str, keep_default_na=False)
    orders = e.loc[e.event_type.eq('ORDER')]
    pivots = e.loc[e.event_type.eq('PIVOT_CONFIRMED')]
    upper = pd.read_csv(source('upper_bars'), sep=';')
    lower = pd.read_csv(source('lower_bars'), sep=';')
    columns = ['setup_id', 'source_event', 'evaluation_at', 'wave1_near_band', 'blocked',
               'source_time', 'source_known_at', 'source_tf', 'source_price', 'start_time',
               'start_known_at', 'peak_time', 'peak_known_at', 'peak_price', 'directional_span',
               'band_halfwidth', 'latest_close_closed_at', 'latest_close_known_at',
               'candidate_count', 'near_candidate_count', 'status', 'entry_filter_enabled',
               'tp_beyond_band', 'room_to_source_r']
    context = pd.read_csv(source('context'), sep=';', usecols=columns, dtype=str, keep_default_na=False)
    context = context.loc[context.source_event.eq('ORDER')]
    chop = pd.read_csv(source('chop'), sep=';', usecols=['setup_id', 'source_event', 'status'], dtype=str)
    chop = chop.loc[chop.source_event.eq('ORDER')]
    inventory = {
        'positions': len(p), 'position_ids_unique': bool(p.position_id.is_unique),
        'setup_ids_unique': bool(p.setup_id.is_unique), 'orders': len(orders),
        'orders_matching_positions': int(orders.setup_id.isin(p.setup_id).sum()),
        'pivots': len(pivots), 'pivot_tf_counts': pivots.observed_pivot_tf.value_counts().to_dict(),
        'event_tf': e.upper_tf.value_counts().to_dict(),
        'upper_bars': {'n': len(upper), 'first': upper.iloc[0].bar_time,
                       'last': upper.iloc[-1].bar_time, 'first_known': upper.iloc[0].known_at},
        'lower_bars': {'n': len(lower), 'first': lower.iloc[0].bar_time,
                       'last': lower.iloc[-1].bar_time, 'first_known': lower.iloc[0].known_at},
        'prior_order_rows': len(context), 'prior_position_rows': int(context.setup_id.isin(p.setup_id).sum()),
        'prior_status': context.status.value_counts().to_dict(),
        'prior_tf': context.source_tf.value_counts().to_dict(), 'chop_order_rows': len(chop),
        'chop_position_rows': int(chop.setup_id.isin(p.setup_id).sum()),
        'chop_status': chop.status.value_counts().to_dict(),
    }
    (OUT / 'independent_source_inventory.json').write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8')
    f = p.merge(context, on='setup_id', validate='one_to_one')
    for col in ['evaluation_at', 'source_time', 'source_known_at', 'start_time',
                'start_known_at', 'peak_time', 'peak_known_at', 'latest_close_closed_at', 'latest_close_known_at']:
        f[col + '_dt'] = pd.to_datetime(f[col], format=FMT, errors='coerce')
    checks = {
        'all356': len(f) == 356,
        'source_before_start': bool((f.source_time_dt < f.start_time_dt).all()),
        'source_known_before_order': bool((f.source_known_at_dt <= f.evaluation_at_dt).all()),
        'anchors_known_by_order': bool(((f.start_known_at_dt <= f.evaluation_at_dt) &
                                       (f.peak_known_at_dt <= f.evaluation_at_dt)).all()),
        'last_source_close_available': bool(((f.latest_close_closed_at_dt <= f.evaluation_at_dt) &
                                            (f.latest_close_known_at_dt <= f.evaluation_at_dt)).all()),
        'entry_filter_all_off': bool(f.entry_filter_enabled.eq('0').all()),
        'native_R_reconciles': abs(float(f.net_r.sum()) + 15.530945257151682) < 1e-9,
    }
    rows = []
    for feature in ['blocked', 'wave1_near_band']:
        for flag, g in f.groupby(feature):
            rr = g.net_r
            rows.append(dict(feature=feature, flag=int(flag), n=len(g), wins=int((rr > 0).sum()),
                             losses=int((rr < 0).sum()), net_r=float(rr.sum()),
                             mean_r=float(rr.mean()), winrate=float((rr > 0).mean())))
    pd.DataFrame(rows).to_csv(OUT / 'independent_native_prior_cells.csv', index=False)
    # One fixed pre-existing native flag is descriptive, not a filter search.
    week = pd.to_datetime(f.entry_at, format=FMT).dt.to_period('W').astype(str)
    f['week'] = week
    f['blocked_flag'] = f.blocked.eq('1')
    grouped = f.groupby(['week', 'blocked_flag']).net_r.agg(['sum', 'size']).unstack(fill_value=0)
    rng = np.random.default_rng(10302026)
    selections = rng.integers(0, len(grouped), (10000, len(grouped)))
    parts = {}
    for flag in [False, True]:
        values = grouped[('sum', flag)].to_numpy()
        counts = grouped[('size', flag)].to_numpy()
        parts[flag] = values[selections].sum(axis=1) / counts[selections].sum(axis=1)
    delta = parts[True] - parts[False]
    ci = np.quantile(delta[np.isfinite(delta)], [.025, .975]).tolist()
    paths = [source(k) for k in ['events', 'context', 'chop', 'upper_bars', 'lower_bars']]
    hashes = {p.relative_to(ROOT).as_posix(): sha(p) for p in paths}
    manifest = json.loads((BATCH / 'result_manifest.json').read_text(encoding='utf-8-sig'))
    expected = {str(Path(item['file']).resolve()): item['sha256'] for item in manifest}
    checks['frozen_sources_match_manifest'] = all(hashes[p.relative_to(ROOT).as_posix()] == expected[str(p.resolve())]
                                                  for p in paths)
    lifecycle_path = OUT / 'lifecycle/features.csv'
    if lifecycle_path.exists():
        life = pd.read_csv(lifecycle_path)
        fullcols = ['event_type', 'setup_id', 'event_at', 'wave1_start_time', 'wave1_start_price',
                    'wave1_start_known_at', 'wave1_peak_time', 'wave1_peak_price', 'wave1_peak_known_at',
                    'wave1_revision', 'upper_break_level', 'wave2_extreme_price']
        raw = pd.read_csv(source('events'), sep=';', usecols=fullcols, dtype=str, keep_default_na=False)
        raw['sequence'] = np.arange(len(raw))
        selected = raw.loc[raw.event_type.eq('ORDER') & raw.setup_id.isin(p.setup_id)].set_index('setup_id')
        checks['lifecycle_same356'] = len(life) == 356 and set(life.setup_id) == set(p.setup_id)
        differences = []
        for row in life.itertuples():
            old = selected.loc[row.setup_id]
            base = raw.loc[raw.setup_id.eq(row.setup_id) & raw.event_type.eq('WAVE1_BREAK')].iloc[0]
            peaks = raw.loc[raw.setup_id.eq(row.setup_id) & raw.event_type.isin(['WAVE1_PEAK_CONFIRMED', 'WAVE1_EXTENDED_CONFIRMED']) & raw.sequence.le(old.sequence)]
            first = peaks.iloc[0]
            side = 1 if row.direction == 'LONG' else -1
            width = side * (float(old.wave1_peak_price) - float(old.wave1_start_price))
            first_width = side * (float(first.wave1_peak_price) - float(first.wave1_start_price))
            expected_row = {'order_sequence': int(old.sequence), 'initial_break_sequence': int(base.sequence),
                            'first_peak_sequence': int(first.sequence), 'revision': int(old.wave1_revision),
                            'width_multiple': width / first_width}
            for col, value in expected_row.items():
                if abs(float(getattr(row, col)) - value) > 1e-9:
                    differences.append({'setup_id': row.setup_id, 'field': col})
            cutoff = pd.to_datetime(old.event_at, format=FMT)
            for field in ['wave1_start_known_at', 'wave1_peak_known_at']:
                if pd.to_datetime(old[field], format=FMT) > cutoff:
                    differences.append({'setup_id': row.setup_id, 'field': field + '_future'})
        checks['lifecycle_independent_events_and_width_match'] = not differences
        audit_life = {'status': 'PASS_INDEPENDENT_LIFECYCLE' if not differences else 'FAIL',
                      'positions': len(life), 'checked_each': ['order sequence', 'first candidate sequence',
                      'first fixed peak sequence', 'revision', 'first-to-final width multiple', 'anchor known cutoff'],
                      'differences': differences, 'source': str(lifecycle_path.relative_to(ROOT)),
                      'native_or_tester_started': False}
        (OUT / 'independent_lifecycle_audit.json').write_text(json.dumps(audit_life, indent=2) + '\n', encoding='utf-8')
    audit = {'status': 'PASS_NATIVE_PRIOR_PREFIX' if all(checks.values()) else 'FAIL',
             'checks': checks, 'scope': 'current2025 fixed1R OFF356',
             'only_native_logged_flags': True, 'new_rule_tested': False,
             'native_or_tester_started': False, 'source_hashes': hashes,
             'blocked_minus_clear_meanR_week_cluster_95': ci,
             'bootstrap_weeks': len(grouped), 'bootstrap_reps': 10000, 'seed': 10302026,
             'note': 'BLOCKED is observation, not an entry veto; M15/H1 not M5. Existing 2025 is not fresh OOS.'}
    (OUT / 'independent_native_prior_audit.json').write_text(json.dumps(audit, indent=2) + '\n', encoding='utf-8')
    assert all(checks.values()), checks
    print(json.dumps({'status': audit['status'], 'positions': len(f), 'checks': len(checks),
                      'blocked_minus_clear_95': ci, 'native_started': False}, indent=2))


if __name__ == '__main__':
    main()
