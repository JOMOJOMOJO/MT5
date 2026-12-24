"""Independent descriptive continuation arithmetic; never executes an EA."""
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
BATCH = ROOT / 'reports/backtest/runs/wave33_continuation_2024h2_2025/20261106_102011_UTC_4ac30f07'
OUT = BATCH / 'analysis'
OUT.mkdir(exist_ok=True)
state = json.loads((BATCH / 'status.json').read_text(encoding='utf-8-sig'))
CHECKS = []
HASHES = {}
WINDOWS = {}
TARGETS = ['CURRENT_TP', 'R1', 'R1_25', 'R1_5', 'R2', 'R3', 'R5']


def check(name, condition):
    CHECKS.append({'check': name, 'passed': bool(condition)})
    assert condition, name


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    HASHES[str(path).removeprefix('\\\\?\\')] = digest(path)
    return pd.read_csv(path, sep=';')


def quantiles(series):
    values = pd.Series(series).dropna().astype(float)
    if values.empty:
        return {'n': 0}
    return {'n': len(values), **{name: float(values.quantile(q)) for name, q in
            [('p10', .1), ('p25', .25), ('p50', .5), ('p75', .75), ('p90', .9), ('p95', .95), ('max', 1)]}}


def count(series):
    return int(pd.Series(series).sum())


all_frames = []
for job in state['jobs']:
    window = job['id']
    archived = BATCH / window / 'source'
    source_dir = archived if (archived / (job['tag'] + '_continuation.csv')).is_file() else Path(state['common_files'])
    main = read(source_dir / (job['tag'] + '_continuation.csv')).sort_values('entry_msc').reset_index(drop=True)
    target = read(source_dir / (job['tag'] + '_targets.csv'))
    cohort = read(BATCH / window / 'cohort.csv').set_index('setup_id').loc[main.setup_id].reset_index()
    n = job['expected_rows']
    check(window + ': complete unique original denominator', len(main) == n and main.setup_id.is_unique and set(main.setup_id) == set(cohort.setup_id))
    check(window + ': seven targets each', len(target) == n * 7 and target.groupby('setup_id').target_name.apply(lambda a: list(sorted(a)) == sorted(TARGETS)).all())
    for col in ['entry_msc', 'entry_price', 'original_sl', 'direction', 'volume', 'risk_money', 'current_tp',
                'native_exit_msc', 'native_exit_price', 'native_net_cash', 'native_net_r']:
        check(window + ': original field ' + col, np.allclose(main[col], cohort[col], rtol=0, atol=1e-7))
    check(window + ': activation strictly later', (main.activation_msc > main.entry_msc).all())
    check(window + ': all535 source costs still reference only', main.scope.eq('QUOTE_PATH_ONLY_NO_ORDERS_NO_CHANGED_EXIT_COST_FORECAST').all())
    seen = main.valid_quotes_within_horizon.gt(0)
    check(window + ': strict quote endpoints within deadline', (main.loc[seen, 'strict_last_msc'] <= main.loc[seen, 'deadline_msc']).all())
    hit = target.target_status.eq('HIT_WITHIN_STRICT_HORIZON')
    joined = target.loc[hit].merge(main[['setup_id', 'entry_msc', 'deadline_msc']], on='setup_id', validate='many_to_one')
    check(window + ': every hit strictly after entry and within24h', ((joined.first_hit_msc > joined.entry_msc) & (joined.first_hit_msc <= joined.deadline_msc)).all())
    check(window + ': native risk cash identity', np.allclose(main.native_net_cash / main.risk_money, main.native_net_r, rtol=0, atol=1e-9))
    main['current_tp_price_r'] = main.direction * (main.current_tp - main.entry_price) / (main.direction * (main.entry_price - main.original_sl))
    native_win = main.native_net_cash.gt(0)
    current_hit = main.current_tp_hit_msc.notna()
    maps = {label: target.loc[target.target_name.eq(label)].set_index('setup_id').loc[main.setup_id].reset_index() for label in TARGETS}
    check(window + ': current hit field agrees target rows', (maps['CURRENT_TP'].target_status.eq('HIT_WITHIN_STRICT_HORIZON') == current_hit).all())
    previous_hits = pd.Series(True, index=main.index)
    ladder = []
    for label in TARGETS:
        frame = maps[label]
        reached = frame.target_status.eq('HIT_WITHIN_STRICT_HORIZON')
        check(window + ': nested hits ' + label, (~reached | previous_hits).all())
        previous_hits = reached
        missed_native_win = native_win & ~reached
        ladder.append({
            'target': label, 'total_hits': count(reached), 'all_cohort_denominator': n, 'fraction_all': float(reached.mean()),
            'current_tp_crossers_denominator': count(current_hit), 'hits_among_current_tp_crossers': count(reached & current_hit),
            'fraction_of_current_tp_crossers': count(reached & current_hit) / count(current_hit),
            'native_winners_denominator': count(native_win), 'native_winners_reaching_target': count(reached & native_win),
            'native_winners_not_reaching_target': count(missed_native_win),
            'native_losses_reaching_target': count(reached & ~native_win),
            'nonreaching_native_winners_sl_endpoint': count(missed_native_win & main.path_outcome.eq('ORIGINAL_SL_QUOTE_REACHED')),
            'nonreaching_native_winners_positive_last_strict_quote': count(missed_native_win & main.strict_last_r.gt(0)),
            'nonreaching_native_winners_nonpositive_last_strict_quote': count(missed_native_win & main.strict_last_r.le(0)),
            'time_after_current_tp_minutes_among_reachers': quantiles(frame.loc[reached & current_hit, 'current_tp_to_hit_msc'] / 60000),
            'ordered_giveback_before_target_r_among_reachers': quantiles(frame.loc[reached & current_hit, 'post_tp_ordered_giveback_through_hit_r']),
            'interpretation': 'Reachability only. Not reaching a target does not always mean a losing executable exit; strict endpoint may still be positive and is not a guaranteed deadline fill.',
        })
    missing = main.loc[native_win & ~current_hit, ['setup_id', 'entry_msc', 'native_exit_msc', 'native_exit_reason',
                      'native_net_cash', 'path_outcome', 'strict_last_r', 'first_after_deadline_msc']].copy()
    missing['native_hold_hours'] = (missing.native_exit_msc - missing.entry_msc) / 3600000
    current = main.loc[current_hit]
    info = {
        'cohort_rows': n, 'native_winners': count(native_win), 'native_losses': count(~native_win),
        'native_win_rate_reference': float(native_win.mean()), 'current_tp_crossed_within_strict_horizon': count(current_hit),
        'native_losses_crossing_current_tp': count(~native_win & current_hit),
        'native_winners_without_strict_tp_crossing': json.loads(missing.to_json(orient='records')),
        'censored_rows': int(main.path_outcome.str.contains('CENSORED').sum()), 'no_in_horizon_quotes': count(~seen),
        'activation_lag_seconds': quantiles(main.activation_lag_msc / 1000),
        'same_fill_msc_excluded_quotes': int(main.same_fill_msc_quotes_excluded.sum()),
        'native_probe_status_counts': {str(k): int(v) for k, v in main.native_probe_status.value_counts().items()},
        'native_probe_price_residual_ticks': quantiles(main.native_probe_exit_tick_residual.abs()),
        'native_probe_lag_milliseconds': quantiles(main.native_probe_lag_msc),
        'invalid_quote_counts': int(main.invalid_quotes_since_activation.sum()),
        'nonmonotonic_quote_counts': int(main.nonmonotonic_quotes_since_activation.sum()),
        'path_outcome_counts': {str(k): int(v) for k, v in main.path_outcome.value_counts().items()},
        'ladder': ladder,
        'all_cohort_max_favorable_r': quantiles(main.mfe_r),
        'current_tp_crossers_max_absolute_r': quantiles(current.post_tp_max_r),
        'current_tp_crossers_extra_above_current_tp_price_r': quantiles(current.post_tp_max_r - current.current_tp_price_r),
        'current_tp_crossers_ordered_peak_to_later_quote_giveback_r': quantiles(current.post_tp_max_ordered_giveback_r),
        'current_tp_crossers_minutes_to_max_peak': quantiles((current.post_tp_peak_msc - current.current_tp_hit_msc) / 60000),
        'current_tp_crossers_later_original_sl': count(current.path_outcome.eq('ORIGINAL_SL_QUOTE_REACHED')),
        'current_tp_crossers_later_at_or_below_entry': count(current.post_tp_min_r.le(0)),
        'current_tp_crossers_later_original_sl_fraction': float(current.path_outcome.eq('ORIGINAL_SL_QUOTE_REACHED').mean()),
        'current_tp_crossers_later_at_or_below_entry_fraction': float(current.post_tp_min_r.le(0).mean()),
        'strict_deadline_survivors_last_quote_r': quantiles(main.loc[main.path_outcome.str.startswith('TIME_'), 'strict_last_r']),
        'first_after_deadline_lag_hours_separate_annotation': quantiles(main.after_deadline_lag_msc / 3600000),
        'max_observed_within_path_interval_minutes': quantiles(main.max_observed_interval_within_horizon_msc / 60000),
    }
    WINDOWS[window] = info
    all_frames.append(main.assign(window=window))

all_rows = pd.concat(all_frames, ignore_index=True)
check('original total535', len(all_rows) == 535)
check('original native winner total312', all_rows.native_net_cash.gt(0).sum() == 312)
for name, value in HASHES.items():
    path = Path(name)
    if os.name == 'nt' and not str(path).startswith('\\\\?\\'):
        path = Path('\\\\?\\' + str(path))
    check('unchanged analysis input:' + name, digest(path) == value)
result = {
    'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
    'status': 'DESCRIPTIVE_FIXED535_PRICE_PATH_ANALYSIS_COMPLETE',
    'errors': [], 'check_count': len(CHECKS), 'checks': CHECKS,
    'windows': WINDOWS, 'source_sha256': HASHES,
    'conclusion': 'Both periods show substantial continuation headroom, but most current-TP crossers later revisit entry or original SL if held unmanaged. This supports considering one fixed profit-protection comparison, not blanket TP extension or a selected best ladder level.',
    'limitations': [
        'Quote reachability is not changed-exit native cash or execution; no swap/commission/fee forecast.',
        'R means liquidation-side price change divided by original entry-SL price risk; differs from net monetary R.',
        'All535 entries are fixed even when hypothetical holding overlaps later original trades; no implementable portfolio/compounding claim.',
        'Strictly later-than-fill activation discards all equal-millisecond quotes; native same-ms ordering remains unresolved.',
        'Strict24h measurements exclude later quotes; the Jan31 native TP after49.17h is intentionally absent from strict TP hits.',
        'A not-reached extended target does not automatically mean a loss; last strict quote may remain positive or be nonexecutable at deadline.',
        'Previously viewed windows and inherited generated/mismatched tick limitations; no untouched OOS or pure-real-tick certification.',
        'Reachability ladder was fixed before replay; this report does not rank/select an optimized exit or estimate a trail from extrema alone.',
    ],
    'ea_or_preset_changed': False, 'native_reexecuted': False,
}
(OUT / 'independent_analysis.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
lines = ['# Independent continuation analysis', '',
         'Status: **DESCRIPTIVE_FIXED535_PRICE_PATH_ANALYSIS_COMPLETE**. Quote reachability only; no native exit-profit or adoption claim.', '',
         '| Window | All entries | Native winners | Strict current TP | 1R | 1.25R | 1.5R | 2R | 3R | 5R |',
         '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for window, info in WINDOWS.items():
    by_target = {r['target']: r for r in info['ladder']}
    vals = [window, str(info['cohort_rows']), str(info['native_winners'])] + [str(by_target[t]['total_hits']) for t in TARGETS]
    lines.append('| ' + ' | '.join(vals) + ' |')
lines += ['', '| Window | Current TP crossers | Median max absolute R | Max R | Later back to entry | Later original SL |',
          '|---|---:|---:|---:|---:|---:|']
for window, info in WINDOWS.items():
    q = info['current_tp_crossers_max_absolute_r']
    lines.append(f"| {window} | {info['current_tp_crossed_within_strict_horizon']} | {q['p50']:.3f} | {q['max']:.3f} | {info['current_tp_crossers_later_at_or_below_entry']} | {info['current_tp_crossers_later_original_sl']} |")
lines += ['', 'All535 entries and312 native winners remain the original denominators. Strict current-TP crossers are311, '
          'because one Jan31 native winner exited at TP only after49.17hours; the strict24h replay correctly excludes that later win. '
          'There are no newly observed current-TP hits among native losers. No rows were censored or unstarted.', '',
          'Fixed-level hits show material geometric headroom. However, about79% of current-TP crossers eventually reach the original SL '
          'before the strict horizon, and roughly91% revisit entry or worse. This is not a claim that those declines happen immediately; '
          'the metric follows each path until original SL or24hours.', '',
          'A larger fixed target reduces reachability and can sacrifice current wins. Unreached targets are separated into original-SL '
          'endpoints and positive/nonpositive last strict quotes in the JSON; an unreached target is not automatically a realized loss.', '',
          'The two periods support investigating one fixed profit-protection policy rather than unconditional TP extension. '
          'These extrema and ladder timestamps cannot independently reconstruct an arbitrary trailing-stop path or its native fee-inclusive result.', '',
          f"Checks: {len(CHECKS)} passed. [Detailed independent JSON](independent_analysis.json) contains all original/crossover denominators, "
          'native quote residuals, activation/censoring/gap qualifications and input SHA fingerprints. No EA, preset or original source data was changed.']
(OUT / 'independent_analysis.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
print(json.dumps({'status': result['status'], 'checks': len(CHECKS), 'windows': {w: {'n': a['cohort_rows'], 'strict_tp': a['current_tp_crossed_within_strict_horizon'], 'native_winners': a['native_winners']} for w, a in WINDOWS.items()}}))
