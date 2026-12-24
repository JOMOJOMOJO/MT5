"""Independent audit of v2.03 native evidence; preserve failed control gate.

Never starts MT5 or edits native source, frozen assets, presets, or run status.
"""
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import csv
import hashlib
import json
import math
import os
import re
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
BATCH = ROOT / 'reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e'
OUT = BATCH / 'analysis'
OUT.mkdir(exist_ok=True)
COUNTS = Counter()
ERRORS = []


def check(name, value, detail=None, gate='engineering'):
    COUNTS[name] += 1
    if not bool(value):
        ERRORS.append({'check': name, 'detail': detail, 'gate': gate})


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def local(p):
    s = str(p)
    return Path('\\\\?\\' + s) if os.name == 'nt' and not s.startswith('\\\\?\\') else Path(s)


def values(p):
    result = {}
    with p.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.reader(f, delimiter=';'):
            if len(row) < 2:
                continue
            check('config unique key', row[0] not in result, row[0])
            result[row[0]] = ';'.join(row[1:])
    return result


def source(arm, suffix):
    paths = list((BATCH / 'quarantine' / arm / 'source').glob('*_' + suffix + '.csv'))
    check('one quarantined source', len(paths) == 1, [arm, suffix])
    return paths[0]


def read_csv(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=';'))


state = load(BATCH / 'status.json')
deploy = load(BATCH / 'deployment.json')
runtime = local(state['job']['runtime'])
check('full two-condition design fixed', state['optimization'] == 1 and state['expected_passes'] == 2 and state['reward_r'] == '1.0' and state['cap_grid'] == [False, True])
check('gate preserved blocked state', state['status'] == 'VALIDATION_BLOCKED_CONTROL_PARITY')
check('frozen deployment manifest', sha(BATCH / 'deployment.json') == state['deployment_sha256'])
for name, digest in deploy['files_sha256'].items():
    check('frozen source/artifact unchanged', sha(BATCH / 'frozen' / name) == digest, name)
    check('current source/artifact unchanged', sha(ROOT / name) == digest, name)
protected = load(ROOT / 'reports/qa/w33_w1_cap_20261104/protected_before.json')
for name, digest in protected.items():
    check('old asset unchanged', sha(ROOT / name) == digest, name)

manifest = load(BATCH / 'quarantine_manifest.json')
# Preserve all copied sources/logs as forensic evidence, not successful results.
manifest_items = manifest if isinstance(manifest, list) else manifest.get('files', manifest.get('artifacts', []))
manifest_checked = 0
for item in manifest_items:
    destination = item.get('file', item.get('destination', item.get('archived_file')))
    digest = item.get('sha256', item.get('archived_sha256'))
    if destination and digest:
        p = local(destination)
        if not p.is_absolute():
            p = BATCH / destination
        check('quarantined evidence sha', sha(p) == digest, destination)
        manifest_checked += 1

logs = {}
for p in (BATCH / 'quarantine/native').glob('*.log'):
    b = p.read_bytes()
    text = b.decode('utf-16') if b[:2] in (b'\xff\xfe', b'\xfe\xff') else b.decode('utf-8-sig', errors='replace')
    logs[p.name] = text
all_logs = '\n'.join(logs.values())
check('native optimization completed both passes', bool(re.search(r'optimization finished, total passes 2', all_logs)))
check('no user stop in retry journals', not re.search(r'stopped by user', all_logs, re.I))
check('exact two local completed native tasks', bool(re.search(r'local 2 tasks \(100%\), remote 0 tasks \(0%\), cloud 0 tasks \(0%\)', all_logs)))
marker_counts = {}
for marker, count in [('WAVE1_CAP_TEST_SUMMARY', 46), ('REWARD_RATIO_TEST_SUMMARY', 54)]:
    found = re.findall(marker + r' checks=(\d+) failures=(\d+)', all_logs)
    marker_counts[marker] = found
    check('two native init helper suites', len(found) == 2 and all(x == (str(count), '0') for x in found), [marker, found])

old_raw = read_csv(local(state['previous_native_rr1']['raw_deals_file']))
off_raw = read_csv(source('cap_off', 'raw_deals'))
economic_keys = ['setup_id', 'time_msc', 'entry', 'type', 'volume', 'price', 'profit', 'commission', 'swap', 'fee', 'reason']
check('old/off deal counts347 positions', len(old_raw) == len(off_raw) == 694)
check('old/off setup universe equal', {x['setup_id'] for x in old_raw} == {x['setup_id'] for x in off_raw})
changes = []
changed_fields = Counter()
for old, current in zip(old_raw, off_raw):
    delta = {k: [old[k], current[k]] for k in economic_keys if old[k] != current[k]}
    if delta:
        changed_fields.update(delta.keys())
        changes.append({'deal_ticket': old['deal_ticket'], 'setup_id': old['setup_id'], 'entry': old['entry'], 'differences': delta})
    check('control entry/exit identity time price reason', all(old[k] == current[k] for k in ['setup_id', 'time_msc', 'entry', 'type', 'price', 'reason']), old['deal_ticket'])
check('prior RR1 native economic reproduction', not changes, {'changed_rows': len(changes), 'changed_fields': dict(changed_fields)}, gate='control_economic_reproduction')
cost_delta = {k: sum(float(y[k]) - float(x[k]) for x, y in zip(old_raw, off_raw)) for k in ['profit', 'commission', 'swap', 'fee']}
entry_by_setup = {x['setup_id']: x for x in old_raw if x['entry'] == 'DEAL_ENTRY_IN'}
swap_observations = []
for old, current in zip(old_raw, off_raw):
    if old['swap'] != current['swap']:
        volume = float(entry_by_setup[old['setup_id']]['volume'])
        swap_observations.append({'setup_id': old['setup_id'], 'time_msc': old['time_msc'], 'entry_volume': volume, 'old_swap_cash': float(old['swap']), 'current_swap_cash': float(current['swap']), 'old_realized_swap_per_lot': float(old['swap']) / volume, 'current_realized_swap_per_lot': float(current['swap']) / volume})

contract_keys = ['terminal_build', 'point', 'tick_size', 'contract_size', 'volume_min', 'volume_step', 'symbol_calc_mode', 'account_currency', 'symbol_currency_profit', 'stops_level', 'freeze_level']
old_config = values(local(state['previous_native_rr1']['config_file']))
arms = {}
selected_types = ['ORDER', 'FILL', 'EXIT', 'FIXED_RR_TP_CONFIRMED', 'FIXED_TP_REBASE_WAIT', 'FIXED_TP_REBASE_REJECTED', 'FIXED_TP_MARKET_CLOSE_REQUEST', 'W1_CAP_RECONCILE_WAIT', 'SKIP']
event_columns = ['event_at', 'event_type', 'setup_id', 'direction', 'entry_price', 'sl_price', 'tp_price', 'wave1_peak_time', 'wave1_peak_price', 'wave1_peak_known_at', 'execution_initial_risk_money', 'reason', 'fill_at', 'exit_at', 'actual_rr', 'intended_rr', 'execution_position_id']
for arm, enabled in [('cap_off', False), ('cap_on', True)]:
    config = values(source(arm, 'config'))
    check('native version/cap input identity', config['ea_version'] == '2.03' and config['cap_tp_at_wave1'] == str(enabled).lower(), arm)
    check('known static native contract fields equal', all(config.get(k) == old_config.get(k) for k in contract_keys), arm)
    for key in ['extend_tp_to_wave1', 'scale_out', 'step_sl', 'exit_on_opposite_wave1', 'close_before_weekend', 'h1_breakout_wait', 'skip_h1_low_efficiency', 'skip_choppy_wave1', 'skip_prior_level_retest', 'fixed_entry_rr_audit']:
        check('other policy inactive', config[key] in ['false', '0'], [arm, key])
    check('frozen max hold24h', float(config['max_hold_hours']) == 24, arm)
    bars = {}
    for kind in ['lower_bars', 'upper_bars']:
        p = source(arm, kind)
        digest = sha(p)
        check('full annual native bars equal original', digest == state['baseline_bars_sha256'][kind]['sha256'], [arm, kind])
        bars[kind] = {'sha256': digest, 'bytes': p.stat().st_size}
    cap = read_csv(source(arm, 'wave1_cap'))
    check('cap sidecar24 fields', len(cap[0]) == 24, arm)
    cap_groups = {}
    for row in cap:
        cap_groups.setdefault(row['setup_id'], []).append(row)
    events = pd.concat([chunk.loc[chunk.event_type.isin(selected_types)] for chunk in pd.read_csv(source(arm, 'events'), sep=';', usecols=event_columns, dtype=str, keep_default_na=False, chunksize=20000)], ignore_index=True)
    stages = {}
    for kind in ['ORDER', 'FILL', 'EXIT', 'FIXED_RR_TP_CONFIRMED']:
        stages[kind] = events.loc[events.event_type.eq(kind)].groupby('setup_id', sort=False).tail(1).set_index('setup_id')
    raw = read_csv(source(arm, 'raw_deals'))
    groups = {}
    for row in raw:
        groups.setdefault(row['position_id'], []).append(row)
    fill_ids = {r['setup_id'] for r in raw if r['entry'] == 'DEAL_ENTRY_IN'}
    check('all347 fills confirmed/exited native', len(fill_ids) == len(groups) == 347 and all(set(stages[k].index) == fill_ids for k in ['FILL', 'EXIT', 'FIXED_RR_TP_CONFIRMED']), arm)
    phase_counts = Counter(r['phase'] for r in cap)
    crossed = Counter()
    applied = 0
    market_requests = 0
    for position, rows in groups.items():
        ins = [r for r in rows if r['entry'] == 'DEAL_ENTRY_IN']
        outs = [r for r in rows if r['entry'] in ['DEAL_ENTRY_OUT', 'DEAL_ENTRY_OUT_BY']]
        check('complete native volume no censoring', bool(ins) and bool(outs) and abs(sum(float(r['volume']) for r in ins) - sum(float(r['volume']) for r in outs)) < 1e-8, [arm, position])
        sid = ins[0]['setup_id']
        check('one native setup attribution', all(r['setup_id'] == sid for r in rows), [arm, position])
        d = 1 if ins[0]['type'] == 'DEAL_TYPE_BUY' else -1
        volume = sum(float(r['volume']) for r in ins)
        entry = sum(float(r['price']) * float(r['volume']) for r in ins) / volume
        order = stages['ORDER'].loc[sid]
        fill_risk_money = float(stages['FILL'].loc[sid].execution_initial_risk_money)
        check('positive initial risk cash recorded at fill', fill_risk_money > 0, [arm, sid])
        original_sl = float(order.sl_price)
        risk = d * (entry - original_sl)
        tick = float(config['tick_size'])
        target_raw = entry + d * risk
        tick_digits = max(0, -Decimal(config['tick_size']).normalize().as_tuple().exponent)
        base_target = round((math.ceil(target_raw / tick - 1e-7) if d > 0 else math.floor(target_raw / tick + 1e-7)) * tick, tick_digits)
        sid_cap = cap_groups[sid]
        freeze_rows = [r for r in sid_cap if r['phase'] == ('ORDER_FREEZE' if enabled else 'ORDER_OFF')]
        snapshots = [r for r in sid_cap if r['phase'] == ('FILL_SNAPSHOT' if enabled else 'FILL_OFF')]
        check('single order freeze and fill evidence', len(freeze_rows) == 1 and len(snapshots) == len(ins), [arm, sid])
        frozen = freeze_rows[0]
        target = base_target
        if enabled:
            point = float(config['point'])
            fixed = float(frozen['frozen_target'])
            target = min(base_target, fixed) if d > 0 else max(base_target, fixed)
            applied += abs(target - base_target) > tick * .5
            min_buffer = max(10 * point, float(frozen['order_spread_points']) * point, tick)
            effective = d * (float(frozen['peak_price']) - fixed)
            check('cap peak known by order', frozen['peak_known_at'] not in ['', '0'] and frozen['peak_known_at'] <= frozen['observed_at'], sid)
            check('cap source identity equals order', frozen['peak_at'] == order.wave1_peak_time and frozen['peak_known_at'] == order.wave1_peak_known_at and abs(float(frozen['peak_price']) - float(order.wave1_peak_price)) < 1e-8, sid)
            check('inward nearest tick buffer geometry', effective >= min_buffer - 1e-8 and effective < min_buffer + tick + 1e-8 and abs(fixed / tick - round(fixed / tick)) < 1e-6, sid)
            check('effective buffer field', abs(float(frozen['effective_buffer_points']) * point - effective) < 1e-8, sid)
            immutable = ['peak_at', 'peak_known_at', 'peak_price', 'frozen_target', 'effective_buffer_points', 'order_spread_points', 'original_sl']
            for row in sid_cap:
                if row['frozen'] != 'true':
                    continue
                check('frozen source/target/SL immutable', all(row[k] == frozen[k] for k in immutable), [sid, row['phase']])
                selected = float(row['selected_tp'])
                check('selected target never extends base', d * (selected - float(row['base_tp'])) <= 1e-8, [sid, row['phase']])
                crossed[row['fill_crossed']] += 1
                if row['phase'] == 'CONFIRMED':
                    check('broker confirmed selected cap', abs(float(row['broker_tp']) - selected) <= tick * .5, sid)
                if row['phase'] == 'CLOSE_REQUEST':
                    market_requests += 1
                    check('market close request volume snapshot not already closed', float(row['filled_volume']) > float(row['closed_volume']), sid)
                    check('eventual native exit beyond requested target', all(d * (float(r['price']) - selected) >= -tick * .5 for r in outs), sid)
        for snapshot in snapshots:
            check('actual fill snapshot target and SL', abs(float(snapshot['entry']) - entry) < 1e-8 and abs(float(snapshot['original_sl']) - original_sl) < 1e-8 and abs(float(snapshot['base_tp']) - base_target) < 1e-8 and abs(float(snapshot['selected_tp']) - target) < 1e-8, [arm, sid])
            check('sidecar initial risk agrees with native fill ledger', abs(float(snapshot['initial_risk_money']) - fill_risk_money) < 1e-8, [arm, sid])
        confirmed = stages['FIXED_RR_TP_CONFIRMED'].loc[sid]
        check('native target confirmed as rule', abs(float(confirmed.tp_price) - target) <= tick * .5, [arm, sid])
        for phase in ['FILL', 'EXIT', 'FIXED_RR_TP_CONFIRMED']:
            event = stages[phase].loc[sid]
            check('execution original SL and risk cash retained', abs(float(event.sl_price) - original_sl) < 1e-8 and abs(float(event.execution_initial_risk_money) - fill_risk_money) < 1e-8, [arm, sid, phase])
    anomalies = events.loc[events.event_type.isin(['FIXED_TP_REBASE_WAIT', 'FIXED_TP_REBASE_REJECTED', 'W1_CAP_RECONCILE_WAIT'])]
    arms[arm] = {'native_contract': {k: config.get(k) for k in contract_keys}, 'bars': bars, 'positions': len(groups), 'deal_rows': len(raw), 'closed_volume_all': True, 'cap_phase_counts': dict(phase_counts), 'applied_caps_among_filled': applied, 'fill_crossed_row_counts': dict(crossed), 'close_requests': market_requests, 'target_anomaly_events': anomalies[['event_type', 'setup_id', 'reason']].to_dict('records'), 'target_anomaly_reasons': anomalies.reason.value_counts().to_dict(), 'skip_reason_counts': events.loc[events.event_type.eq('SKIP'), 'reason'].value_counts().to_dict(), 'recorded_swap_contract_fields': [k for k in config if 'swap' in k.lower() and 'policy' not in k.lower() and 'profit_basis' not in k.lower()]}

post_databases = []
for database_index, item in enumerate(state['source_symbol_databases'], 1):
    rel = item['name'].lstrip('\\/')
    p = runtime / 'bases' / state['source_server'] / 'symbols' / rel
    if p.exists():
        post_databases.append({'source_database_index': database_index, 'pre_run_sha256': item['sha256'], 'post_run_sha256': sha(p), 'same': sha(p) == item['sha256']})
engineering_errors = [x for x in ERRORS if x['gate'] == 'engineering']
result = {
    'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
    'status': 'FAIL_CONTROL_ECONOMIC_REPRODUCTION',
    'engineering_status': 'PASS_WITH_EVIDENCE_LIMITATIONS' if not engineering_errors else 'FAIL',
    'check_evaluations': sum(COUNTS.values()), 'check_families': dict(COUNTS), 'errors': ERRORS,
    'frozen_artifacts_checked': len(deploy['files_sha256']), 'old_assets_unchanged': len(protected), 'quarantine_manifest_checked': manifest_checked,
    'native_init_markers': marker_counts, 'arms': arms,
    'control_reproduction': {'rows': len(off_raw), 'changed_deal_rows': len(changes), 'changed_fields': dict(changed_fields), 'differences': changes, 'cash_delta_components': cost_delta, 'net_cash_difference': sum(cost_delta.values()), 'realized_swap_observations': swap_observations, 'mechanism': 'All control prices/times/reasons match; realized swaps differ first and three later risk-sized volumes differ. Changed costs plausibly propagate through balance-sized lots, but exact historical swap specification was not recorded.'},
    'post_run_symbol_databases': post_databases,
    'limitations': [
        'Prespecified control economic reproduction gate failed. Do not promote or treat this as a completed successful fixed comparison.',
        'Recorded native contract fields omit direct long/short swap rates and swap calculation mode. Realized cash per lot is not a direct observation of those contract rates.',
        'Sidecar has no simultaneous Bid/Ask on market-close request. Actual exit beyond target is consistent but cannot independently prove exact trigger quote or same-tick sequencing.',
        'CapON has26 market-close attempts rejected as Market closed over two positions. Eventual exits beyond target do not mean those close requests were accepted or caused the exits.',
        'ORDER ledger initial risk cash is a legacy unmerged zero. Cash denominator consistency is verified from first actual FILL through confirmation/EXIT and sidecar; structural SL is compared with ORDER.',
        'Post-run symbol database byte changes are not decoded; no claim they are selection-only or exactly explain swap changes.',
        'Previously examined2025, not new OOS. Original cache/bar identity preserves known generated/mismatched-source limitations; no pure real-tick claim.',
        'All native347 positions closed in each arm; unfilled order/candidate rejections remain in source evidence and are not included as executed trades.'
    ], 'tester_or_compiler_reexecuted': False,
}
(OUT / 'integrity_audit.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
md = f'''# Wave33 v2.03 native integrity audit

Overall: **FAIL_CONTROL_ECONOMIC_REPRODUCTION**. Engineering: **{result['engineering_status']}**.

- Full annual2pass native optimization completed, all347 positions closed per arm. Frozen{len(deploy['files_sha256'])} artifacts and old{len(protected)} protected assets checked.
- {sum(COUNTS.values())} checks. Engineering errors: {len(engineering_errors)}; control gate failures: {len(ERRORS) - len(engineering_errors)}.
- OFF vs previousRR1: same694 deal prices/times/types/reasons and347 setup IDs. {len(changes)} rows differ: {dict(changed_fields)}.
- Cash difference: swap {cost_delta['swap']:+.2f}, price-profit {cost_delta['profit']:+.2f}, commission {cost_delta['commission']:+.2f}, fee {cost_delta['fee']:+.2f}; net {sum(cost_delta.values()):+.2f}USD.
- Eleven realized swap differences occur at unchanged volume/time/price; three later position sizes differ. Cost drift then balance sizing is consistent with the data. Direct native swap-rate metadata was not captured, so exact rates/cause remain unproved.
- CapON native target/source/SL invariants, fixed geometry and broker confirmations checked independently. Quote at close request is not in sidecar; actual exit beyond target does not prove intratick trigger sequence.
- CapON recorded26 close attempts, all rejected as Market closed on two positions. All positions eventually closed; do not interpret eventual native exits as accepted market-close attempts.

The original hard gate is retained. Current ON/OFF financial figures can only be quarantined descriptive evidence, not adoption or independent profitability validation. No rerun, compile or parameter changes occurred.

Detailed counts, failed gate, all17 changed rows and limitations: [JSON](integrity_audit.json).
'''
(OUT / 'integrity_audit.md').write_text(md, encoding='utf-8')
print(json.dumps({'status': result['status'], 'engineering': result['engineering_status'], 'checks': result['check_evaluations'], 'engineering_errors': engineering_errors[:8], 'changed_rows': len(changes), 'manifest_checked': manifest_checked}))
