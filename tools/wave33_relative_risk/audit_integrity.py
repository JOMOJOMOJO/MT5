"""Independent post-collection audit of the fixed v2.04 native experiment.

Does not execute MT5, compile, alter source/presets/status, or retune thresholds.
Only writes the two new integrity_audit artifacts in this batch's analysis/.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import csv
import hashlib
import json
import math
import os
import re

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
BATCH = ROOT / 'reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6'
COUNTS = Counter()
ERRORS = []
BOUNDARIES = []


def check(name, condition, detail=None):
    COUNTS[name] += 1
    if not bool(condition):
        ERRORS.append({'check': name, 'detail': detail})


def lp(value):
    value = str(value)
    return Path('\\\\?\\' + value) if os.name == 'nt' and not value.startswith('\\\\?\\') else Path(value)


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter=';'))


def config(path):
    result = {}
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.reader(stream, delimiter=';'):
            if len(row) >= 2:
                check('config keys unique', row[0] not in result, row[0])
                result[row[0]] = ';'.join(row[1:])
    return result


def source(window, mode, suffix):
    found = list((BATCH / window / mode / 'source').glob('*_' + suffix + '.csv'))
    check('single archived source', len(found) == 1, [window, mode, suffix])
    return found[0]


def groups(items, key):
    result = defaultdict(list)
    for item in items:
        result[item[key]].append(item)
    return result


def close(a, b, tolerance=1e-8):
    return abs(float(a) - float(b)) <= tolerance


def function_text(text, name):
    start = re.search(r'^\w+\s+' + re.escape(name) + r'\s*\(', text, re.M).start()
    first = text.index('{', start)
    depth = 1
    end = first + 1
    while depth:
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[start:end]


state = load(BATCH / 'status.json')
deploy = load(BATCH / 'deployment.json')
check('four-pass collected design', state['status'] == 'RESULTS_COLLECTED' and state['expected_passes'] == 4 and len(state['jobs']) == 2)
check('fixed single policy switch', state['single_changed_parameter'] == 'InpReduceHighRelativeCostRisk' and state['threshold'] == .0305 and state['multiplier'] == .5)
check('historical cost limitation explicit', state['historical_cost_fidelity'] == 'NOT_ESTABLISHED' and 'NOT_OLD_FINANCIAL_GATE' in state['control_policy'])
check('deployment sha fixed', sha(BATCH / 'deployment.json') == state['deployment_sha256'])
for name, digest in deploy['files_sha256'].items():
    check('frozen76 source artifact unchanged', sha(BATCH / 'frozen' / name) == digest, name)
    check('current76 source artifact unchanged', sha(ROOT / name) == digest, name)
protected = load(ROOT / 'reports/qa/w33_relative_risk_20261105/protected_before.json')
for name, digest in protected.items():
    check('old221 protected asset unchanged', sha(ROOT / name) == digest, name)
old_gate = load(ROOT / 'reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/status.json')
check('parent old failure preserved', old_gate['status'] == 'VALIDATION_BLOCKED_CONTROL_PARITY')
manifest = load(BATCH / 'result_manifest.json')
for item in manifest:
    check('archive manifest SHA', sha(lp(item['file'])) == item['sha256'], item['file'])

ea = (ROOT / 'mql/Experts/Wave33RelativeCostRiskVerifier.mq5').read_text(encoding='utf-8-sig')
old_ea = (ROOT / 'mql/Experts/Wave33Wave1CapVerifier.mq5').read_text(encoding='utf-8-sig')
for name in ['Plan', 'FeedClosed', 'OnTick']:
    check('v203 strategy function unchanged', function_text(ea, name) == function_text(old_ea, name), name)
helper = (ROOT / 'mql/Include/Wave33Visual/RelativeCostRisk.mqh').read_text(encoding='utf-8-sig')
check('strict greater threshold implementation', 'bool above=r.ratio>threshold;' in helper)
check('budget scaled before native lot floor', ea.index('double budget=riskPlan.effective_budget;') < ea.index('W33RelativeCostRiskVolume(budget,-loss') and 'MathFloor(capped/step+1e-9)' in helper)
check('min lot rejected no risk up', 'if(volume<minimum || volume<=0)' in helper and 'RISK_SIZE_BELOW_MIN_LOT' in helper)
check('request-time causal input only', 'W33RelativeCostRiskPlan(InpReduceHighRelativeCostRisk,s.direction,s.entry_price,g_records[n].initial_sl_price,_Point,s.spread_points,baseBudget,InpRelativeCostThreshold,InpHighRelativeCostMultiplier)' in ea and 'double baseBudget=AccountInfoDouble(ACCOUNT_EQUITY)*InpRiskPercent/100.0;' in ea)
contract_source = (ROOT / 'mql/Include/Wave33Visual/RelativeCostRiskContract.mqh').read_text(encoding='utf-8-sig')
check('exclusive common-file guard lock implementation', 'FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8' in contract_source and 'checked_payload==g_cost_initial' in contract_source and 'saved==g_cost_initial' in contract_source)
check('sticky cost drift blocks new submissions', 'if(!ok || current!=g_cost_initial)g_cost_drift=true;' in contract_source and 'if(!W33CostObserve("PRE_ORDER",s.setup_id))' in ea)

EVENT_COLUMNS = ['event_at', 'event_type', 'setup_id', 'direction', 'entry_price', 'sl_price', 'tp_price', 'wave1_peak_time', 'wave1_peak_price', 'wave1_peak_known_at', 'execution_initial_risk_money', 'reason', 'fill_at', 'exit_at', 'actual_rr', 'intended_rr', 'execution_position_id']
EVENT_TYPES = ['ORDER', 'FILL', 'EXIT', 'FIXED_RR_TP_CONFIRMED', 'FIXED_TP_REBASE_WAIT', 'FIXED_TP_REBASE_REJECTED', 'FIXED_TP_MARKET_CLOSE_REQUEST', 'W1_CAP_RECONCILE_WAIT', 'SKIP', 'ORDER_REJECTED']
ARMS = {}
COMPARISONS = {}
NATIVE = {}
ALL_PAYLOADS = set()
for job in state['jobs']:
    window = job['id']
    expected = 347 if window == 'year2025' else 188
    cache_proof = []
    for name, digest in job['cache_sha256'].items():
        current_digest = sha(lp(job['runtime']) / name)
        check('private native cache unchanged since launch', current_digest == digest, [window, name])
        cache_proof.append({'file': name, 'sha256': current_digest, 'same_as_prelaunch': current_digest == digest})
    native_ini = lp(job['ini']).read_text(encoding='utf-8-sig')
    deposit_match = re.search(r'^Deposit=(\d+(?:\.\d+)?)\s*$', native_ini, re.M)
    check('frozen native initial deposit explicit', deposit_match is not None and close(deposit_match.group(1), 5000), window)
    logs = '\n'.join(p.read_text(encoding='utf-8-sig', errors='replace') for p in (BATCH / window / 'native').glob('*.log'))
    check('native optimization finished all two passes', bool(re.search(r'optimization finished, total passes 2', logs)), window)
    check('native local tasks completed no remote', bool(re.search(r'local 2 tasks \(100%\), remote 0 tasks \(0%\), cloud 0 tasks \(0%\)', logs)), window)
    check('no native init fatal or user cancellation', not re.search(r'stopped by user|INIT_\w*(?:FAILED|MISMATCH)|RELATIVE_COST_CONTRACT_INVALID|TEST_SUMMARY checks=\d+ failures=[1-9]|critical runtime error|initialization failed|OnInit returned non-zero|array out of range|zero divide|access violation|not enough memory', logs, re.I), window)
    markers = {}
    for name, n in [('RELATIVE_COST_RISK', 48), ('WAVE1_CAP', 46), ('REWARD_RATIO', 54), ('FIXED_ENTRY_RR', 46), ('OPPOSITE_CONFLICT', 76), ('H1_WAIT', 63), ('HTF_BREAKOUT', 43)]:
        matches = re.findall(name + r'_TEST_SUMMARY checks=(\d+) failures=(\d+)', logs)
        markers[name] = matches
        check('native two complete helper suites', len(matches) == 2 and all(x == (str(n), '0') for x in matches), [window, name, matches])
    sync = re.findall(r'history ticks synchronized from (\d{4}\.\d{2}\.\d{2}) to (\d{4}\.\d{2}\.\d{2})', logs)
    check('native full-window tick sync', len(sync) == 2 and all(x[1] == ('2025.12.31' if window == 'year2025' else '2024.12.31') and x[0] <= ('2025.01.02' if window == 'year2025' else '2024.07.01') for x in sync), [window, sync])
    warnings = [line for line in logs.splitlines() if re.search(r'tick prices mismatch|no real ticks|generation used|real ticks absent|ticks discarded', line, re.I)]
    NATIVE[window] = {'helper_markers': markers, 'tick_sync': sync, 'warning_lines_observed': warnings, 'no_warning_does_not_prove_pure_real_ticks': True, 'private_cache_sha256': cache_proof}
    switch_rows = []
    for mode in ['off', 'on']:
        label = window + '/' + mode
        enabled = mode == 'on'
        c = config(source(window, mode, 'config'))
        check('native v204 fixed policy', c['ea_version'] == '2.04' and c['reduce_high_relative_cost_risk'] == str(enabled).lower() and close(c['relative_cost_threshold'], .0305) and close(c['high_relative_cost_multiplier'], .5) and c['cap_tp_at_wave1'] == 'true' and close(c['reward_r'], 1), label)
        for key in ['extend_tp_to_wave1', 'scale_out', 'step_sl', 'exit_on_opposite_wave1', 'close_before_weekend', 'h1_breakout_wait', 'skip_h1_low_efficiency', 'skip_choppy_wave1', 'skip_prior_level_retest', 'fixed_entry_rr_audit']:
            check('other optional policies inactive', c[key] in ['false', '0'], [label, key])
        check('24 hour nominal holding cap', close(c['max_hold_hours'], 24), label)
        check('USD native accounting', c['account_currency'] == 'USD', label)
        switch_rows.append(c['cost_contract_shared_status'])
        check('correct window shared guard filename', c['cost_contract_shared_file'] == job['shared_guard_name'], label)
        guard = lp(state['common_files']) / job['shared_guard_name']
        guard_lines = guard.read_text(encoding='utf-8-sig').splitlines()
        check('actual shared guard matches config payload', guard_lines == [c['cost_contract_initial_fingerprint'], c['cost_contract_initial_payload']], label)
        cost = rows(source(window, mode, 'cost_contract'))
        ALL_PAYLOADS.update(r['payload'] for r in cost)
        phase_counts = Counter(r['phase'] for r in cost)
        check('cost INIT and final END one each', phase_counts['INIT'] == phase_counts['END'] == 1 and cost[0]['phase'] == 'INIT' and cost[-1]['phase'] == 'END', label)
        check('native observed full end date', cost[-1]['observed_at'].startswith('2025.12.31' if window == 'year2025' else '2024.12.31'), label)
        for i, row in enumerate(cost, 1):
            check('no observed cost contract drift at every phase', row['sequence'] == str(i) and row['status'] == 'MATCH' and row['sticky_drift'] == 'false' and row['payload'] == c['cost_contract_initial_payload'] and row['fingerprint'] == row['initial_fingerprint'] == c['cost_contract_initial_fingerprint'], [label, i, row['phase']])
        risk = rows(source(window, mode, 'relative_cost_risk'))
        rgroup = groups(risk, 'setup_id')
        risk_counts = Counter(r['phase'] for r in risk)
        check('risk sidecar25 columns', len(risk[0]) == 25, label)
        effective_reduced = high = 0
        for row in risk:
            sid = row['setup_id']
            ratio = float(row['ratio'])
            threshold = float(row['threshold'])
            if abs(ratio - threshold) < 1e-12:
                BOUNDARIES.append({'window': window, 'mode': mode, 'setup_id': sid, 'phase': row['phase'], 'ratio': ratio, 'threshold': threshold})
            scale = .5 if enabled and ratio > .0305 else 1
            check('risk strict threshold scale', row['enabled'] == str(enabled).lower() and close(threshold, .0305) and close(row['scale'], scale), [label, sid, row['phase']])
            check('budget halved before floor only above strict threshold', close(row['effective_budget'], float(row['base_budget']) * scale), [label, sid])
            check('ratio is observed spread divided request risk', close(ratio, float(row['request_spread_points']) / float(row['request_risk_points']), 1e-12), [label, sid])
            raw = float(row['effective_budget']) / float(row['one_lot_loss'])
            lots = round(math.floor(min(raw, float(row['volume_max'])) / float(row['volume_step']) + 1e-9) * float(row['volume_step']), 8)
            check('lot floor recomputed native no minimum clamp', close(row['raw_lots'], raw, 1e-9) and close(row['volume'], lots) and float(row['volume']) >= float(row['volume_min']) and float(row['volume']) * float(row['one_lot_loss']) <= float(row['effective_budget']) + 1e-8, [label, sid])
            if row['phase'] == 'SIZE_READY':
                high += ratio > .0305
                effective_reduced += scale < 1
        check('no risk min-lot rejection this sample', risk_counts['SIZE_REJECT'] == 0, label)
        cap = rows(source(window, mode, 'wave1_cap'))
        cap_groups = groups(cap, 'setup_id')
        check('cap sidecar24 columns', len(cap[0]) == 24, label)
        events = pd.concat([chunk.loc[chunk.event_type.isin(EVENT_TYPES)] for chunk in pd.read_csv(source(window, mode, 'events'), sep=';', usecols=EVENT_COLUMNS, dtype=str, keep_default_na=False, chunksize=20000)], ignore_index=True)
        stages = {kind: events.loc[events.event_type.eq(kind)].groupby('setup_id', sort=False).tail(1).set_index('setup_id') for kind in ['ORDER', 'FILL', 'EXIT', 'FIXED_RR_TP_CONFIRMED']}
        raw = rows(source(window, mode, 'raw_deals'))
        # Single-symbol PositionBusy gate means no floating position remains at
        # entry. Reconstruct pre-entry equity from prior actual deal cash, before
        # charging this entry's commission, rather than using outcome labels.
        account_equity = float(deposit_match.group(1))
        for row in raw:
            if row['entry'] == 'DEAL_ENTRY_IN':
                size = next(x for x in rgroup[row['setup_id']] if x['phase'] == 'SIZE_READY')
                check('causal equity budget equals prior native cash', close(size['base_budget'], account_equity * float(c['risk_percent']) / 100), [label, row['setup_id']])
            account_equity += sum(float(row[k]) for k in ['profit', 'commission', 'swap', 'fee'])
        positions = groups(raw, 'position_id')
        fill_ids = {r['setup_id'] for r in raw if r['entry'] == 'DEAL_ENTRY_IN'}
        check('full expected native closed positions', len(positions) == len(fill_ids) == expected and len(raw) == 2 * expected, label)
        check('all fill exit and brokerTP event attribution complete', all(set(stages[k].index) == fill_ids for k in ['FILL', 'EXIT', 'FIXED_RR_TP_CONFIRMED']), label)
        check('cost record every actual native deal', phase_counts['DEAL'] == len(raw) and Counter(x['setup_id'] for x in cost if x['phase'] == 'DEAL') == Counter(x['setup_id'] for x in raw), label)
        check('cost before every order sizing request', phase_counts['PRE_ORDER'] == risk_counts['SIZE_READY'] and Counter(x['setup_id'] for x in cost if x['phase'] == 'PRE_ORDER') == Counter(x['setup_id'] for x in risk if x['phase'] == 'SIZE_READY'), label)
        reduced_filled = capped_count = 0
        matched = {}
        for position, deals in positions.items():
            ins = [r for r in deals if r['entry'] == 'DEAL_ENTRY_IN']
            outs = [r for r in deals if r['entry'] in ['DEAL_ENTRY_OUT', 'DEAL_ENTRY_OUT_BY']]
            check('one fill one full exit no partial or censoring', len(ins) == len(outs) == 1 and close(sum(float(r['volume']) for r in ins), sum(float(r['volume']) for r in outs)), [label, position])
            sid = ins[0]['setup_id']
            check('one setup attribution per native position', all(r['setup_id'] == sid for r in deals), [label, position])
            d = 1 if ins[0]['type'] == 'DEAL_TYPE_BUY' else -1
            entry = float(ins[0]['price'])
            order = stages['ORDER'].loc[sid]
            original_sl = float(order.sl_price)
            tick = float(c['tick_size'])
            point = float(c['point'])
            risk_money = float(stages['FILL'].loc[sid].execution_initial_risk_money)
            check('positive actual structural initial risk', d * (entry - original_sl) > 0 and risk_money > 0, [label, sid])
            rr = entry + d * d * (entry - original_sl)
            digits = max(0, -Decimal(c['tick_size']).normalize().as_tuple().exponent)
            base_tp = round((math.ceil(rr / tick - 1e-7) if d > 0 else math.floor(rr / tick + 1e-7)) * tick, digits)
            caps = cap_groups[sid]
            frozen_rows = [x for x in caps if x['phase'] == 'ORDER_FREEZE']
            snapshots = [x for x in caps if x['phase'] == 'FILL_SNAPSHOT']
            check('one cap order freeze and actual fill snapshot', len(frozen_rows) == len(snapshots) == 1, [label, sid])
            frozen = frozen_rows[0]
            fixed = float(frozen['frozen_target'])
            target = min(base_tp, fixed) if d > 0 else max(base_tp, fixed)
            capped_count += abs(target - base_tp) > tick * .5
            check('known wave1 source frozen before order', frozen['peak_known_at'] <= frozen['observed_at'] and frozen['peak_at'] == order.wave1_peak_time and frozen['peak_known_at'] == order.wave1_peak_known_at and close(frozen['peak_price'], order.wave1_peak_price), [label, sid])
            minimum_buffer = max(10 * point, float(frozen['order_spread_points']) * point, tick)
            buffer = d * (float(frozen['peak_price']) - fixed)
            check('inward nearest tick cap buffer', buffer >= minimum_buffer - 1e-8 and buffer < minimum_buffer + tick + 1e-8 and abs(fixed / tick - round(fixed / tick)) < 1e-6, [label, sid])
            immutable = ['peak_at', 'peak_known_at', 'peak_price', 'frozen_target', 'effective_buffer_points', 'order_spread_points', 'original_sl']
            for row in caps:
                if row['frozen'] == 'true':
                    check('cap originalSL source target never drift', all(row[k] == frozen[k] for k in immutable) and d * (float(row['selected_tp']) - float(row['base_tp'])) <= 1e-8, [label, sid, row['phase']])
                if row['phase'] == 'CONFIRMED':
                    check('broker TP native confirmed as selected cap', close(row['broker_tp'], row['selected_tp'], tick * .5), [label, sid])
            snap = snapshots[0]
            check('actual fill cap geometry unchanged', close(snap['entry'], entry) and close(snap['original_sl'], original_sl) and close(snap['base_tp'], base_tp) and close(snap['selected_tp'], target) and close(snap['initial_risk_money'], risk_money), [label, sid])
            check('native fixed target matches actual fill cap rule', close(stages['FIXED_RR_TP_CONFIRMED'].loc[sid].tp_price, target, tick * .5), [label, sid])
            for phase in ['FILL', 'EXIT', 'FIXED_RR_TP_CONFIRMED']:
                event = stages[phase].loc[sid]
                check('originalSL and actual initial risk immutable after fill', close(event.sl_price, original_sl) and close(event.execution_initial_risk_money, risk_money), [label, sid, phase])
            phases = {x['phase']: x for x in rgroup[sid]}
            check('per-position risk sizing phases complete', all(x in phases for x in ['SIZE_READY', 'ORDER_SEND', 'ORDER_SEND_RESULT', 'FILL', 'EXIT']), [label, sid])
            sized = phases['SIZE_READY']
            reduced_filled += float(sized['scale']) < 1
            check('sizing request risk matches causal ORDER geometry', sized['observed_at'] <= order.event_at and close(sized['entry_now'], order.entry_price) and close(sized['original_sl'], original_sl) and close(sized['request_risk_points'], d * (float(order.entry_price) - original_sl) / point, 1e-7) and close(sized['request_spread_points'], frozen['order_spread_points'], 1e-7), [label, sid])
            fields = ['enabled', 'original_sl', 'request_spread_points', 'request_risk_points', 'ratio', 'threshold', 'scale', 'base_budget', 'effective_budget', 'raw_lots', 'volume', 'volume_min', 'volume_step', 'volume_max', 'one_lot_loss']
            for row in rgroup[sid]:
                check('sizing inputs frozen through actual exit no future relabel', all(row[k] == sized[k] for k in fields), [label, sid, row['phase']])
                if row['phase'] in ['FILL', 'EXIT']:
                    check('risk sidecar actual volume and cash attribution', close(row['filled_volume'], ins[0]['volume']) and close(row['initial_risk_money'], risk_money) and row['position_id'] == position, [label, sid, row['phase']])
            check('actual filled volume equals floored request', close(sized['volume'], ins[0]['volume']) and close(phases['EXIT']['closed_volume'], outs[0]['volume']), [label, sid])
            for row in deals:
                expected_commission = -6 * float(row['volume']) if row['entry'] == 'DEAL_ENTRY_IN' else 0
                check('actual flat6entry0exit fee zero cent rounding', close(row['commission'], expected_commission, .00500001) and close(row['fee'], 0, .00500001), [label, sid, row['deal_ticket']])
            matched[sid] = {'entry': {k: ins[0][k] for k in ['time_msc', 'type', 'price', 'reason']}, 'exit': {k: outs[0][k] for k in ['time_msc', 'type', 'price', 'reason']}, 'order_geometry': {k: order[k] for k in ['entry_price', 'sl_price', 'tp_price', 'wave1_peak_time', 'wave1_peak_price', 'wave1_peak_known_at']}, 'confirmed_tp': str(stages['FIXED_RR_TP_CONFIRMED'].loc[sid].tp_price)}
        bars = {}
        for suffix in ['lower_bars', 'upper_bars']:
            path = source(window, mode, suffix)
            digest = sha(path)
            timestamps = pd.read_csv(path, sep=';', usecols=['bar_time', 'known_at'], dtype=str)
            bars[suffix] = {'sha256': digest, 'rows': len(timestamps), 'first_bar': timestamps.bar_time.iloc[0], 'last_bar': timestamps.bar_time.iloc[-1], 'first_known_at': timestamps.known_at.iloc[0], 'last_known_at': timestamps.known_at.iloc[-1]}
            check('bars persist through final trading day', bars[suffix]['last_bar'].startswith('2025.12.31' if window == 'year2025' else '2024.12.31'), [label, suffix])
            if window == 'year2025':
                check('2025 bars exactly previous known limited source', digest == state['previous2025_bars'][suffix]['sha256'], [label, suffix])
        anomalies = events.loc[events.event_type.isin(['FIXED_TP_REBASE_WAIT', 'FIXED_TP_REBASE_REJECTED', 'W1_CAP_RECONCILE_WAIT', 'ORDER_REJECTED'])]
        ARMS[label] = {'positions': len(positions), 'deal_rows': len(raw), 'native_fully_closed': True, 'net_cash': round(sum(float(r[k]) for r in raw for k in ['profit', 'commission', 'swap', 'fee']), 2), 'cost_phase_counts': dict(phase_counts), 'shared_guard_status': c['cost_contract_shared_status'], 'fingerprint': c['cost_contract_initial_fingerprint'], 'risk_phase_counts': dict(risk_counts), 'high_cost_size_ready': high, 'effective_reduced_size_ready': effective_reduced, 'effective_reduced_filled': reduced_filled, 'cap_applied_filled': capped_count, 'cap_phase_counts': dict(Counter(r['phase'] for r in cap)), 'anomaly_reasons': anomalies.reason.value_counts().to_dict(), 'anomaly_events': anomalies[['event_type', 'setup_id', 'reason']].to_dict('records'), 'bars': bars, 'unfilled_order_setup_ids': sorted(set(stages['ORDER'].index) - fill_ids), 'matched': matched}
    check('one first writer and one matching reader per window', sorted(switch_rows) == ['CREATED', 'MATCH'], [window, switch_rows])
    off = ARMS[window + '/off']
    on = ARMS[window + '/on']
    check('paired setup universe unchanged', off['matched'].keys() == on['matched'].keys(), window)
    diff = []
    for sid in off['matched'].keys() & on['matched'].keys():
        same = off['matched'][sid] == on['matched'][sid]
        check('paired actual entry exit and SLTP unchanged', same, [window, sid])
        if not same:
            diff.append({'setup_id': sid, 'off': off['matched'][sid], 'on': on['matched'][sid]})
    check('paired upper lower bars identical', all(off['bars'][k]['sha256'] == on['bars'][k]['sha256'] for k in off['bars']), window)
    COMPARISONS[window] = {'paired_positions': len(off['matched'].keys() & on['matched'].keys()), 'new_positions': len(on['matched'].keys() - off['matched'].keys()), 'removed_positions': len(off['matched'].keys() - on['matched'].keys()), 'entry_exit_sl_tp_differences': diff}
    del off['matched'], on['matched']
check('all four arms same observed cost payload', len(ALL_PAYLOADS) == 1, len(ALL_PAYLOADS))
check('no threshold display precision boundary in native sample', not BOUNDARIES, BOUNDARIES)

LIMITATIONS = [
    'This is a new prospective paired OBSERVED native cost contract, not a historical swap override or historical fee fidelity proof. The parent v2.03 control-economic-reproduction failure remains blocked.',
    'Both periods were previously examined. Neither is untouched OOS. No 2026 protected-data evaluation occurred.',
    'Annual2025 bars match the earlier known data-limited run exactly. That source recorded6 generated minutes and14 inconsistent minute bars /1466 tick prices. Optimization journals omit these warnings; an empty warning list does not prove pure real ticks. See .company/qa/2026-10-31-wave33-opposite-conflict-results.md.',
    '2024H2 native synchronization and final-day bars/END show the requested window ran. Cache existence, native sync and no warning text do not certify every source tick or historical broker cost.',
    'Threshold classification is strict double >0.0305.16decimal CSV serialization can lose boundary bits. Rows within1e-12 are surfaced rather than treated as independently exact; this sample has none.',
    'Costs are checked from actual deals as flat6USD per entry lot and0exit, fee0 within halfcent rounding. This experiment does not validate tiered, nonlinear or other-broker commission schedules.',
    'Sidecars lack simultaneous Bid/Ask at cap market-close requests. Rejected Market closed requests and eventual native exits must not be equated with accepted close requests or exact intratick causal proof.',
    'ORDER ledger initial risk cash is legacy unmerged zero. Positive cash-risk invariants are checked from first actual FILL through confirmed TP and EXIT, with originalSL checked against ORDER.',
    'Risk reduction changes quantity, not SLTP. With other account sizes, minimum-lot rules can skip entries; same trade count or win rate is not a general guarantee.',
    'No MT5/compiler execution, source/preset/status edits or parameter searches were performed by this independent audit.'
]
result = {'recorded_at_utc': datetime.now(timezone.utc).isoformat(), 'status': 'PASS_WITH_DATA_AND_EXECUTION_LIMITATIONS' if not ERRORS else 'FAIL_INTEGRITY', 'check_evaluations': sum(COUNTS.values()), 'check_families': dict(COUNTS), 'errors': ERRORS, 'frozen_assets_checked': len(deploy['files_sha256']), 'old_assets_checked': len(protected), 'archived_manifest_checked': len(manifest), 'native_windows': NATIVE, 'arms': ARMS, 'paired_comparisons': COMPARISONS, 'common_payload_count': len(ALL_PAYLOADS), 'threshold_boundary_rows': BOUNDARIES, 'limitations': LIMITATIONS, 'tester_or_compiler_reexecuted': False}
out = BATCH / 'analysis'
out.mkdir(exist_ok=True)
(out / 'integrity_audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
lines = ['# Wave33 v2.04 native independent integrity audit', '', '**' + result['status'] + '**. ' + str(result['check_evaluations']) + ' checks; ' + str(len(ERRORS)) + ' errors.', '', '- Four native passes completed the requested2025 and2024H2 windows; all native helper suites passed. No compiler/tester was rerun.', '- Frozen76/current76 and old221 protected assets, archived manifest hashes, and the prior blocked control gate were checked.', '- One CREATED and one MATCH shared guard per window. Every INIT/PRE_ORDER/DEAL/END payload and fingerprint matches globally with no sticky drift.', '- Every request obeyed strict ratio>0.0305 scaling(.5 onlyON), before lotfloor; no minimumlot riskup. Actual deals match the fixed flat6entry/0exit/fee0cent profile.', '- All paired native positions have identical actual entry/exit time, price, reason, originalSL and confirmedTP. Both periods have no removed/new trades or censored positions.', '', '|Window/mode|Closed positions|High-cost filled reduced|NetUSD|', '|---|---:|---:|---:|']
for label, a in ARMS.items():
    lines.append(f"|{label}|{a['positions']}|{a['effective_reduced_filled']}|{a['net_cash']:+.2f}|")
lines += ['', '## Limits', ''] + ['- ' + x for x in LIMITATIONS] + ['', 'Detailed check counts, native suites, anomalies, coverage and comparisons: [JSON](integrity_audit.json).', '']
(out / 'integrity_audit.md').write_text('\n'.join(lines), encoding='utf-8')
print(json.dumps({'status': result['status'], 'checks': result['check_evaluations'], 'errors': ERRORS[:12], 'error_count': len(ERRORS), 'manifest': len(manifest), 'positions': {k: v['positions'] for k, v in ARMS.items()}, 'reduced_filled': {k: v['effective_reduced_filled'] for k, v in ARMS.items()}}))
