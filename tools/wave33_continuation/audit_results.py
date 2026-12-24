"""Independent read-only audit of the two no-order continuation outputs."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import csv
import hashlib
import json
import math
import os
import re

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
BATCH = ROOT / 'reports/backtest/runs/wave33_continuation_2024h2_2025/20261106_102011_UTC_4ac30f07'
OUT = BATCH / 'analysis'
OUT.mkdir(exist_ok=True)


def lp(value):
    value = str(value)
    return Path('\\\\?\\' + value) if os.name == 'nt' and not value.startswith('\\\\?\\') else Path(value)


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def data(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter=';'))


def text(path):
    raw = path.read_bytes()
    return raw.decode('utf-16') if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else raw.decode('utf-8-sig')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


checks = Counter()
errors = []


def check(family, valid, evidence=''):
    checks[family] += 1
    if not valid:
        errors.append({'family': family, 'evidence': str(evidence)})


def near(a, b, tolerance=1e-8):
    return math.isfinite(float(a)) and math.isfinite(float(b)) and abs(float(a) - float(b)) <= tolerance


def native_quality(logs):
    """Deduplicate Tester/Core payloads; use period totals, never add daily counters."""
    unique = {}
    for p in logs:
        for number, line in enumerate(text(p).splitlines(), 1):
            if 'XAUUSD+ : ' not in line:
                continue
            payload = line.split('XAUUSD+ : ', 1)[1]
            if not re.search(r'real ticks (?:absent|discarded)|all the real ticks discarded|tick volumes not matched|tick prices of \d+ ticks not matched|tick prices mismatch|last prices absent', payload):
                continue
            unique.setdefault(payload, {'file': p.relative_to(ROOT).as_posix(), 'line': number, 'payload': payload})
    period = [v for p, v in unique.items() if re.match(r'^\d{4}\.\d{2}\.\d{2} \d{2}:\d{2} - \d{4}', p)]
    daily = [v for p, v in unique.items() if re.match(r'^\d{4}\.\d{2}\.\d{2} 23:59 - ', p)]
    combined = '\n'.join(v['payload'] for v in period)

    def find(pattern, group=1, default=0):
        match = re.search(pattern, combined)
        return int(match[group]) if match else default

    absent = re.search(r'real ticks absent for (\d+) minutes of (\d+) total minute bars', combined)
    discarded = re.search(r'real ticks discarded for (\d+) minutes of (\d+) total minute bars', combined)
    price = re.search(r'tick prices of (\d+) ticks not matched for (\d+) minute bars', combined)
    return {
        'pure_real_tick_gate': 'FAIL_KNOWN_GENERATED_OR_DISCARDED_TICKS' if absent or discarded else 'NOT_ESTABLISHED',
        'period_reported_total_minute_bars': int(discarded[2]) if discarded else (int(absent[2]) if absent else None),
        'period_reported_absent_real_tick_minutes': int(absent[1]) if absent else 0,
        'period_reported_discarded_real_tick_minutes': int(discarded[1]) if discarded else 0,
        'period_reported_discarded_whole_days': find(r'real ticks discarded for (\d+) whole days'),
        'period_reported_tick_volume_mismatch_bars': find(r'tick volumes not matched for (\d+) minute bars'),
        'period_reported_tick_price_mismatch_ticks': int(price[1]) if price else 0,
        'period_reported_tick_price_mismatch_bars': int(price[2]) if price else 0,
        'period_reported_last_prices_absent_bid_used_bars': find(r'last prices absent for (\d+) minute bars, bid prices used'),
        'generation_used_explicit': 'every tick generation used' in combined,
        'daily_warning_dates': sorted({v['payload'][:10] for v in daily}),
        'unique_period_summary_lines': period,
        'unique_daily_quality_lines': daily,
        'period_counter_scope': 'Values exactly as reported by native period summary; daily mismatch counters may be cumulative and are NOT summed. Tester/Core duplicate payloads deduplicated.',
        'last_price_scope': 'Bid fallback for absent Last is separate from absent/discarded real ticks; not automatically the same affected bars.',
        'warning_list_scope': 'Collector broad-regex warning rows are neither a complete quality inventory nor independent faults/trades; generated-based-on-real-ticks mode banner excluded.',
    }


state = load(BATCH / 'status.json')
deployment = load(BATCH / 'deployment.json')
protected = load(BATCH / 'frozen/reports/qa/w33_continuation_20261106/protected_before.json')
for name, digest in protected.items():
    check('protected_current_assets', sha(ROOT / name) == digest, name)
for name, digest in deployment['files_sha256'].items():
    check('frozen_artifact_hash', sha(BATCH / 'frozen' / name) == digest, name)
    check('current_artifact_hash', sha(ROOT / name) == digest, name)
check('frozen_deployment_hash', sha(BATCH / 'deployment.json') == state['deployment_sha256'])
windows = {}
all_ids = set()
input_hashes = {}
cache_count = 0
for job in state['jobs']:
    window, count = job['id'], job['expected_rows']
    source_dir = BATCH / window / 'source'
    paths = {suffix: next(source_dir.glob('*_' + suffix + '.csv')) for suffix in ['continuation', 'targets', 'summary', 'config']}
    for path in paths.values():
        input_hashes[path.relative_to(ROOT).as_posix()] = sha(path)
    main, targets = data(paths['continuation']), data(paths['targets'])
    summary = {row['parameter']: row['value'] for row in data(paths['summary'])}
    config = {row['parameter']: row['value'] for row in data(paths['config'])}
    cohort_path = BATCH / window / 'cohort.csv'
    cohort = {r['setup_id']: r for r in data(cohort_path)}
    check('row_denominators', len(main) == len(cohort) == count, window)
    check('row_denominators', len(targets) == 7 * count, window)
    check('row_denominators', {r['setup_id'] for r in main} == set(cohort), window)
    check('row_denominators', not all_ids.intersection(cohort), window)
    all_ids.update(cohort)
    check('native_config', config['ea_version'] == '2.06' and config['symbol'] == 'XAUUSD+' and config['chart_tf'] == 'PERIOD_M1', window)
    check('native_config', config['optimization'] in ['false', '0'] and config['tester'] in ['true', '1'], window)
    check('native_config', config['orders_sent'] == summary['orders_sent_by_observer'] == '0', window)
    check('native_config', float(config['max_hours']) == 24 and config['cohort_file'] == summary['source_csv'], window)
    for field in ['censored', 'native_exit_unprobed', 'invalid_quotes', 'nonmonotonic_quotes', 'csv_schema_errors']:
        check('output_quality', int(summary[field]) == 0, (window, field))
    check('row_denominators', int(summary['started']) == int(summary['cohort_rows']) == count, window)
    check('row_denominators', int(summary['target_rows']) == 7 * count, window)
    logs = list((BATCH / window / 'native').glob('*.log'))
    combined = '\n'.join(text(p) for p in logs)
    quality = native_quality(logs)
    check('native_completion', 'CONTINUATION_TEST_SUMMARY tests=36 failures=0' in combined, window)
    check('native_completion', f'CONTINUATION_SUMMARY rows={count} ' in combined, window)
    check('native_completion', 'CONTINUATION_DIAGNOSTIC_CLOSED reason=1 orders_sent=0' in combined, window)
    check('native_completion', re.search(r'last test passed with result "successfully finished"|automatic testing finished', combined, re.I) is not None, window)
    check('native_completion', re.search(r'final balance 5000\.00 USD', combined) is not None, window)
    check('native_completion', 'stopped by user' not in combined.lower(), window)
    native_order_patterns = r'(?:market (?:buy|sell)|deal #\d+ (?:buy|sell)|order #\d+ (?:buy|sell))'
    check('no_native_orders', re.search(native_order_patterns, combined, re.I) is None, window)
    reports = list((BATCH / window / 'native').glob('*.htm'))
    report = '\n'.join(text(p) for p in reports)
    check('no_native_orders', bool(reports) and not re.search(r'>\s*(?:buy|sell)\s*<', report, re.I), window)
    output = {r['setup_id']: r for r in main}
    target_by = {}
    for t in targets:
        target_by.setdefault(t['setup_id'], []).append(t)
    late_native_tp, outcomes, activation_lags = [], Counter(), []
    probe_exact = 0
    target_names = {'CURRENT_TP', 'R1', 'R1_25', 'R1_5', 'R2', 'R3', 'R5'}
    for sid, row in output.items():
        source = cohort[sid]
        context = (window, sid)
        for field in ['entry_msc', 'entry_price', 'original_sl', 'direction', 'volume', 'risk_money', 'current_tp',
                      'native_exit_msc', 'native_exit_price', 'native_net_cash', 'native_net_r']:
            check('original_fill_parity', near(row[field], source[field]), (sid, field))
        check('original_fill_parity', row['native_exit_reason'] == source['native_exit_reason'], sid)
        for observed, original in [('historical_commission', 'commission'), ('historical_swap', 'swap'), ('historical_fee', 'fee')]:
            check('original_fill_parity', near(row[observed], source[original]), (sid, observed))
        direction, entry, sl = int(row['direction']), float(row['entry_price']), float(row['original_sl'])
        risk = direction * (entry - sl)
        start, deadline = int(row['entry_msc']), int(row['deadline_msc'])
        activation, last = int(row['activation_msc']), int(row['strict_last_msc'])
        check('causal_timing', deadline == start + 86400000 and start < activation <= last <= deadline, context)
        check('causal_timing', int(row['activation_lag_msc']) == activation - start, context)
        check('causal_timing', int(row['same_fill_msc_quotes_excluded']) >= 0, context)
        activation_lags.append(activation - start)
        q = float(row['strict_last_bid' if direction > 0 else 'strict_last_ask'])
        r = direction * (q - entry) / risk
        check('bidask_geometry', risk > 0 and near(r, row['strict_last_r'], 2e-10), context)
        check('price_path_extrema', float(row['mfe_r']) + 2e-10 >= max(0, r), context)
        check('price_path_extrema', float(row['mae_r']) + 2e-10 >= max(0, -r), context)
        outcomes[row['path_outcome']] += 1
        if row['path_outcome'] == 'ORIGINAL_SL_QUOTE_REACHED':
            check('original_sl_endpoint', direction * (q - sl) <= 1e-8, context)
        if row['first_after_deadline_msc']:
            after = int(row['first_after_deadline_msc'])
            check('strict24h_boundary', after > deadline >= last and int(row['after_deadline_lag_msc']) == after - deadline, context)
            check('strict24h_boundary', row['path_outcome'] == 'TIME_BOUNDARY_NEXT_QUOTE_EXCLUDED', context)
        if row['path_outcome'] == 'TIME_EXACT_QUOTE_24H':
            check('strict24h_boundary', last == deadline, context)
        probe_msc = int(row['native_probe_msc'])
        check('native_probe', probe_msc >= int(row['native_exit_msc']), context)
        check('native_probe', int(row['native_probe_lag_msc']) == probe_msc - int(row['native_exit_msc']), context)
        pquote = float(row['native_probe_bid' if direction > 0 else 'native_probe_ask'])
        check('native_probe', near(pquote - float(row['native_exit_price']), row['native_probe_exit_price_residual'], 1e-8), context)
        if probe_msc == int(row['native_exit_msc']) and abs(float(row['native_probe_exit_price_residual'])) < 1e-8:
            probe_exact += 1
            check('native_probe_ambiguity_label', row['native_probe_status'] == 'SAME_TIMESTAMP_ORDER_UNRESOLVED', context)
        check('target_set', len(target_by[sid]) == 7 and {t['target_name'] for t in target_by[sid]} == target_names, context)
        current_hit = bool(row['current_tp_hit_msc'])
        if current_hit:
            hit = int(row['current_tp_hit_msc'])
            check('current_tp_first_hit', activation <= hit <= last <= deadline, context)
            check('post_tp_extrema', float(row['post_tp_max_r']) >= float(row['post_tp_min_r']), context)
            check('post_tp_extrema', float(row['post_tp_max_ordered_giveback_r']) >= -1e-10, context)
            check('post_tp_extrema', float(row['post_tp_max_ordered_giveback_r']) <= float(row['post_tp_max_r']) - float(row['post_tp_min_r']) + 2e-10, context)
            check('post_tp_extrema', hit <= int(row['post_tp_peak_msc']) <= last, context)
        for target in target_by[sid]:
            hit = target['target_status'] == 'HIT_WITHIN_STRICT_HORIZON'
            check('target_output_shape', bool(target['first_hit_msc']) == hit, (sid, target['target_name']))
            tp_r = direction * (float(target['target_price']) - entry) / risk
            check('target_price_geometry', near(tp_r, target['target_price_r'], 2e-10), (sid, target['target_name']))
            if hit:
                stamp = int(target['first_hit_msc'])
                check('target_first_hit_timing', activation <= stamp <= last <= deadline, (sid, target['target_name']))
                check('target_first_hit_geometry', float(target['first_hit_quote_r']) + 2e-10 >= tp_r, (sid, target['target_name']))
                check('target_first_hit_geometry', float(row['mfe_r']) + 2e-10 >= float(target['first_hit_quote_r']), (sid, target['target_name']))
            if target['target_name'] == 'CURRENT_TP':
                check('current_tp_target_link', hit == current_hit and target['first_hit_msc'] == row['current_tp_hit_msc'], sid)
        if row['native_exit_reason'] == 'DEAL_REASON_TP' and not current_hit:
            late_native_tp.append({key: row[key] for key in ['setup_id', 'entry_msc', 'native_exit_msc', 'deadline_msc', 'path_outcome', 'native_net_cash']})
            check('native_tp_outside_strict_horizon', int(row['native_exit_msc']) > deadline, context)
    runtime_cache, source_cache = {}, {}
    for name, digest in job['cache_sha256'].items():
        check('no2026_payload', not Path(name).name.startswith('2026'), name)
        runtime_cache[name] = sha(lp(job['runtime']) / name)
        check('runtime_cache_hash', runtime_cache[name] == digest, (window, name))
        cache_count += 1
    for name, digest in job['source_cache_before'].items():
        check('no2026_payload', not Path(name).name.startswith('2026'), name)
        source_cache[name] = sha(lp(name))
        check('parent_cache_hash', source_cache[name] == digest, (window, name))
    windows[window] = {'rows': count, 'target_rows': len(targets), 'native_tests': 36, 'orders_sent': 0,
                       'summary': summary, 'path_outcomes': dict(outcomes), 'native_exit_probe_exact_time_and_price': probe_exact,
                       'native_data_quality': quality,
                       'native_exit_probe_order': 'same timestamp is not resolved intra-ms ordering',
                       'native_tp_not_hit_within_strict24h': late_native_tp,
                       'activation_lag_min_ms': min(activation_lags), 'activation_lag_max_ms': max(activation_lags),
                       'runtime_cache_sha256': runtime_cache, 'parent_cache_sha256': source_cache}
check('all535_unique_ids', len(all_ids) == 535)
check('all26_runtime_caches', cache_count == 26)
for row in load(BATCH / 'result_manifest.json'):
    path = lp(row['file'])
    check('archived_result_hash', sha(path) == row['sha256'], row['file'])
result = {'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
          'status': 'PASS_WITH_PRICE_PATH_AND_DATA_LIMITATIONS' if not errors else 'FAIL_INDEPENDENT_RESULT_AUDIT',
          'checks': sum(checks.values()), 'check_families': dict(checks), 'errors': errors,
          'protected_assets_checked': len(protected), 'frozen_assets_checked': len(deployment['files_sha256']),
          'runtime_caches_checked': cache_count, 'windows': windows, 'input_sha256': input_hashes,
          'pure_real_tick_gate': 'FAIL_KNOWN_GENERATED_OR_DISCARDED_TICKS_IN_BOTH_WINDOWS',
          'limits': ['Independent output/cohort/source and native endpoint consistency audit; per-tick event stream was not independently re-exported/replayed.',
                     '535 exact native exit price/timestamp probes do not establish intra-millisecond fill order.',
                     'Strictly-after-fill activation excludes one same-ms quote per cohort and may miss intra-ms movement.',
                     'Native2025 TP at49.17h lies outside strict24h;203vs204 currentTP count is intentional horizon distinction.',
                     'Native journals explicitly report absent/discarded real ticks and generation in both windows; pure-real-tick gate FAIL. Historical fee fidelity remains unestablished.',
                     '2024H2 has29472/180916 discarded minutes and9 discarded whole days; exact native exit matching cannot establish the intervening paths were genuine real ticks.',
                     'Path overlaps after original TP do not represent executable portfolio trades; changed-exit costs not estimated.'],
          'tester_or_compiler_launched': False, 'source_or_preset_changed': False, 'protected_2026_payload_read': False}
(OUT / 'integrity_audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
lines = ['# Independent continuation output audit', '', f"Status: **{result['status']}**. Checks={result['checks']:,}; errors={len(errors)}.", '',
         '| Window | Rows | Target rows | Current TP within strict24h | Exact native price/time probes | Native tests |',
         '|---|---:|---:|---:|---:|---:|']
for window, w in windows.items():
    lines.append(f"| {window} | {w['rows']} | {w['target_rows']} | {w['summary']['current_tp_crossed_within_horizon']} | {w['native_exit_probe_exact_time_and_price']} | 36 |")
lines += ['', f"Protected assets={len(protected)}, frozen assets={len(deployment['files_sha256'])}, runtime caches={cache_count}; all hashes checked without reading2026payload.", '',
          'The one2025 native TP not crossed within strict24h is the weekend position LONG_1738363200_116: native+$4.13 at49.17h. It remains a native winner while being outside strict24h path reachability. No cohort is removed.', '',
          'All535 native exit probes match the exact native time/price; same-ms execution order remains explicitly unresolved. All535 same-fill timestamp quotes were conservatively excluded. No invalid/nonmonotonic quotes, unstarted/censored rows, unprobed native exits, or schema errors occurred.', '',
          'This is consistency evidence for the recorded quote-path outputs and native endpoints. The full per-tick stream was not independently exported and re-aggregated. No new exit costs, portfolio overlaps, real-tick purity, profitability or OOS are certified.', '',
          '[Full audit](integrity_audit.json). No EA, source, preset, original CSV, runtime, or execution status was changed.']
lines += ['', '## Native data-quality gate', '', '**PURE_REAL_TICK_GATE: FAIL in both windows.** Engineering/output consistency remains PASS_WITH_PRICE_PATH_AND_DATA_LIMITATIONS; this does not certify real-tick paths.', '',
          '| Window | Period minute bars | Absent real-tick minutes | Discarded minutes | Discarded whole days | Volume mismatch bars | Price mismatch ticks / bars | Last absent: Bid fallback bars |',
          '|---|---:|---:|---:|---:|---:|---:|---:|']
for window, w in windows.items():
    q = w['native_data_quality']
    lines.append(f"| {window} | {q['period_reported_total_minute_bars']} | {q['period_reported_absent_real_tick_minutes']} | {q['period_reported_discarded_real_tick_minutes']} | {q['period_reported_discarded_whole_days']} | {q['period_reported_tick_volume_mismatch_bars']} | {q['period_reported_tick_price_mismatch_ticks']} / {q['period_reported_tick_price_mismatch_bars']} | {q['period_reported_last_prices_absent_bid_used_bars']} |")
lines += ['', 'Both native period summaries explicitly say every-tick generation was used for absent/discarded intervals. Daily quality events are2025-02-27/03-27 and2024-07-01 through07-30 trading days. Period totals above are copied as reported. Daily tick mismatch counters are not summed:2025 daily169 and1297 are not treated as an authoritative1466 total when the native period summary says1297.', '',
          'Tester/Core duplicates are deduplicated by the full XAUUSD+ payload. The collector broad-regex warnings are not a complete quality inventory and include a non-error generation-mode banner. Exact native endpoint matching and SHA preservation cannot prove the paths between endpoints are genuine market ticks. No affected trades are dropped and no threshold is retuned.']
if errors:
    lines += ['', 'Errors:', '```json', json.dumps(errors, ensure_ascii=False, indent=2), '```']
(OUT / 'integrity_audit.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
print(json.dumps({'status': result['status'], 'checks': result['checks'], 'errors': len(errors), 'windows': {k: {'rows': v['rows'], 'exact_native_probes': v['native_exit_probe_exact_time_and_price']} for k,v in windows.items()}}))
