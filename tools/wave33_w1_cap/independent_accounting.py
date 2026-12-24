"""Independent native-deal accounting, quarantined when historical control drifts.

No MT5 launch and no alteration of source CSVs, frozen assets, or run state.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
import csv
import hashlib
import json
import os

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
BATCH = ROOT / 'reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e'
OUT = BATCH / 'analysis'
OUT.mkdir(exist_ok=True)
checks = []
inputs = {}


def check(name, ok):
    checks.append({'name': name, 'passed': bool(ok)})


def source(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    inputs[str(path)] = h.hexdigest()
    return path


def rows(path):
    with source(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=';'))


def dec(row, key):
    return D(row[key])


def one(directory, suffix):
    paths = list(directory.glob('*' + suffix))
    assert len(paths) == 1, (directory, suffix, len(paths))
    return paths[0]


def repaired_daytrade(path):
    """Only reason may contain unescaped delimiters; type-check fixed suffix."""
    repaired = 0
    result = []
    with source(path).open(encoding='utf-8-sig', newline='') as f:
        reader = csv.reader(f, delimiter=';')
        header = next(reader)
        assert len(header) == 24 and header[:5] == ['at', 'time_msc', 'setup_id', 'event', 'reason']
        for cells in reader:
            if len(cells) > len(header):
                # Four prefix fields, one free-text reason, nineteen typed fields.
                cells = cells[:4] + [';'.join(cells[4:-19])] + cells[-19:]
                repaired += 1
            assert len(cells) == len(header)
            r = dict(zip(header, cells))
            assert r['direction'] in ('1', '-1') and int(r['position_id']) > 0
            assert D(r['initial_risk_money']) > 0 and D(r['remaining_volume']) >= 0
            result.append(r)
    return result, repaired


def stats(trades):
    ordered = sorted(trades, key=lambda p: (p['exit_msc'], p['setup_id']))
    positive = [p for p in trades if p['net_cash'] > 0]
    negative = [p for p in trades if p['net_cash'] < 0]
    cash = sum((p['net_cash'] for p in trades), D(0))
    rsum = sum((p['net_r'] for p in trades), D(0))
    current_loss = max_loss = current_win = max_win = 0
    csum = cpeak = cdd = rtotal = rpeak = rdd = D(0)
    cdd_pct = D(0)
    for p in ordered:
        current_loss = current_loss + 1 if p['net_cash'] < 0 else 0
        current_win = current_win + 1 if p['net_cash'] > 0 else 0
        max_loss = max(max_loss, current_loss)
        max_win = max(max_win, current_win)
        csum += p['net_cash']; cpeak = max(cpeak, csum)
        cdd = max(cdd, cpeak - csum)
        cdd_pct = max(cdd_pct, (cpeak - csum) / (D(5000) + cpeak))
        rtotal += p['net_r']; rpeak = max(rpeak, rtotal); rdd = max(rdd, rpeak - rtotal)
    gain = sum((p['net_cash'] for p in positive), D(0))
    loss = -sum((p['net_cash'] for p in negative), D(0))
    return {
        'n': len(trades), 'wins': len(positive), 'losses': len(negative),
        'flat': len(trades) - len(positive) - len(negative),
        'win_rate': len(positive) / len(trades), 'net_cash': float(cash), 'net_r': float(rsum),
        'profit': float(sum((p['profit'] for p in trades), D(0))),
        'commission': float(sum((p['commission'] for p in trades), D(0))),
        'swap': float(sum((p['swap'] for p in trades), D(0))),
        'fee': float(sum((p['fee'] for p in trades), D(0))),
        'gross_positive_cash': float(gain), 'gross_negative_cash_magnitude': float(loss),
        'pf_net_cash': float(gain / loss) if loss else None,
        'mean_win_r': float(sum((p['net_r'] for p in positive), D(0)) / len(positive)),
        'mean_loss_r_magnitude': float(-sum((p['net_r'] for p in negative), D(0)) / len(negative)),
        'mean_r': float(rsum / len(trades)), 'mean_cash': float(cash / len(trades)),
        'mean_initial_risk_money': float(sum((p['initial_risk_money'] for p in trades), D(0)) / len(trades)),
        'cash_from_sum_of_r_times_own_initial_risk': float(sum((p['net_r'] * p['initial_risk_money'] for p in trades), D(0))),
        'cash_weighting_identity_residual': float(cash - sum((p['net_r'] * p['initial_risk_money'] for p in trades), D(0))),
        'maximum_loss_streak_exit_order': max_loss, 'maximum_win_streak_exit_order': max_win,
        'closed_trade_cash_drawdown': float(cdd), 'closed_trade_cash_drawdown_fraction': float(cdd_pct),
        'closed_trade_r_drawdown': float(rdd),
        'drawdown_scope': 'Closed original-position net totals ordered by final exit; not native intratrade equity DD.',
        'exit_reason_counts': dict(Counter(p['exit_reason'] for p in trades)),
    }


def reconstruct(directory, label):
    raw_path = one(directory, '_raw_deals.csv')
    raw = rows(raw_path)
    config = {r['parameter']: r['value'] for r in rows(one(directory, '_config.csv'))}
    groups = defaultdict(list)
    for r in raw:
        groups[r['position_id']].append(r)
    exits = {}
    orders = defaultdict(list)
    event_path = one(directory, '_events.csv')
    with source(event_path).open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f, delimiter=';'):
            if r['event_type'] == 'EXIT':
                key = str(int(D(r['execution_position_id'])))
                check(label + ' unique EXIT ' + key, key not in exits)
                exits[key] = r
            elif r['event_type'] == 'ORDER':
                orders[r['setup_id']].append(r)
    day, repair_count = repaired_daytrade(one(directory, '_daytrade.csv'))
    frozen = {r['position_id']: r for r in day if r['event'] == 'DAYTRADE_RISK_FROZEN'}
    closed = {r['position_id']: r for r in day if r['event'] == 'DAYTRADE_POSITION_CLOSED'}
    check(label + ' all groups represented by final EXIT', set(groups) == set(exits))
    check(label + ' all groups represented by frozen/closed sidecar', set(groups) == set(frozen) == set(closed))
    result = []
    for pid, deals in groups.items():
        ins = [r for r in deals if r['entry'] == 'DEAL_ENTRY_IN']
        outs = [r for r in deals if r['entry'] in ('DEAL_ENTRY_OUT', 'DEAL_ENTRY_OUT_BY')]
        check(label + ' supported deal entries ' + pid, len(ins) + len(outs) == len(deals))
        check(label + ' full entry exit present ' + pid, bool(ins and outs))
        ivol = sum((dec(r, 'volume') for r in ins), D(0))
        ovol = sum((dec(r, 'volume') for r in outs), D(0))
        check(label + ' volume balanced ' + pid, ivol == ovol)
        ids = {r['setup_id'] for r in deals}
        check(label + ' unique setup ' + pid, len(ids) == 1)
        setup = next(iter(ids)); event = exits[pid]
        risk = D(event['execution_initial_risk_money'])
        check(label + ' positive immutable money risk ' + pid, risk > 0)
        parts = {k: sum((dec(r, k) for r in deals), D(0)) for k in ('profit', 'commission', 'swap', 'fee')}
        net = sum(parts.values(), D(0)); nr = net / risk
        check(label + ' deal net equals EXIT cash ' + pid, net == D(event['execution_net_cash']))
        check(label + ' deal R equals EXIT R ' + pid, abs(nr - D(event['realized_r'])) < D('0.00000001'))
        check(label + ' frozen sidecar risk matches EXIT ' + pid, risk == D(frozen[pid]['initial_risk_money']))
        check(label + ' closed sidecar net matches deals ' + pid, net == D(closed[pid]['net_cash']))
        check(label + ' complete all quantity one exit ' + pid, len(ins) == len(outs) == 1)
        result.append({
            'arm': label, 'position_id': pid, 'setup_id': setup,
            'entry_msc': min(int(r['time_msc']) for r in ins), 'exit_msc': max(int(r['time_msc']) for r in outs),
            'entry_price': sum((dec(r, 'volume') * dec(r, 'price') for r in ins), D(0)) / ivol,
            'exit_price': sum((dec(r, 'volume') * dec(r, 'price') for r in outs), D(0)) / ovol,
            'direction': 1 if ins[0]['type'] == 'DEAL_TYPE_BUY' else -1,
            'volume': ivol, 'initial_risk_money': risk, 'original_sl': D(frozen[pid]['original_sl']),
            'net_cash': net, 'net_r': nr, **parts, 'exit_reason': outs[-1]['reason'],
            'hold_hours': D(max(int(r['time_msc']) for r in outs) - min(int(r['time_msc']) for r in ins)) / D(3600000),
            'order_reason': orders[setup][-1]['reason'] if orders[setup] else '',
        })
    return result, raw, config, repair_count


state = json.loads((BATCH / 'status.json').read_text(encoding='utf-8-sig'))
arms = {}
raws = {}
configs = {}
repair = {}
for label in ('cap_off', 'cap_on'):
    arms[label], raws[label], configs[label], repair[label] = reconstruct(BATCH / 'quarantine' / label / 'source', label)
    for key in ('scale_out', 'step_sl', 'extend_tp_to_wave1', 'exit_on_opposite_wave1', 'close_before_weekend'):
        check(label + ' forbidden policy OFF ' + key, configs[label][key] in ('false', '0'))

# Historical OFF comparison is deliberately not a pass/fail accounting assertion:
# it is a separately reported failed experiment control gate.
old_path = Path(state['previous_native_rr1']['raw_deals_file'])
old_raw = rows(old_path)
identity = lambda r: (r['setup_id'], r['time_msc'], r['entry'], r['type'])
old_by = {identity(r): r for r in old_raw}
new_by = {identity(r): r for r in raws['cap_off']}
historical_changes = []
if old_by.keys() == new_by.keys():
    for key, r in old_by.items():
        changes = {k: {'old': r[k], 'new': new_by[key][k]} for k in r if r[k] != new_by[key][k]}
        if changes:
            historical_changes.append({'identity': list(key), 'changes': changes})
components = ('profit', 'commission', 'swap', 'fee')
old_parts = {k: sum((D(r[k]) for r in old_raw), D(0)) for k in components}
new_parts = {k: sum((D(r[k]) for r in raws['cap_off']), D(0)) for k in components}
old_to_new = {k: float(new_parts[k] - old_parts[k]) for k in components}
old_to_new['net_cash'] = float(sum(new_parts.values()) - sum(old_parts.values()))
fields_changed = Counter(k for row in historical_changes for k in row['changes'])
historical = {
    'historical_raw_deals': len(old_raw), 'current_off_raw_deals': len(raws['cap_off']),
    'exact_economic_parity': not historical_changes and old_by.keys() == new_by.keys(),
    'same_694_deal_identities': old_by.keys() == new_by.keys(),
    'same_all_execution_times_prices_reasons': old_by.keys() == new_by.keys() and all(
        r['price'] == new_by[k]['price'] and r['reason'] == new_by[k]['reason'] for k, r in old_by.items()),
    'differing_deals': len(historical_changes), 'fields_changed_counts': dict(fields_changed),
    'component_cash_drift': old_to_new,
    'volume_changed_setup_ids': sorted({row['identity'][0] for row in historical_changes if 'volume' in row['changes']}),
    'deal_differences': historical_changes,
    'old_component_cash': {k: float(v) for k, v in old_parts.items()},
    'current_component_cash': {k: float(v) for k, v in new_parts.items()},
    'interpretation': 'Historical control gate failed: swap differences and three size-rounding positions. Timing/price/reason parity is insufficient for the preregistered full economic gate.',
}

off_by = {p['setup_id']: p for p in arms['cap_off']}
on_by = {p['setup_id']: p for p in arms['cap_on']}
common = sorted(off_by.keys() & on_by.keys())
migrations = defaultdict(list)
for key in common:
    a, b = off_by[key], on_by[key]
    name = ('WIN' if a['net_cash'] > 0 else 'LOSS' if a['net_cash'] < 0 else 'FLAT') + '_TO_' + ('WIN' if b['net_cash'] > 0 else 'LOSS' if b['net_cash'] < 0 else 'FLAT')
    migrations[name].append(key)
descriptive = {
    'matched_setup_ids': len(common), 'missing_in_on': sorted(off_by.keys() - on_by.keys()), 'new_in_on': sorted(on_by.keys() - off_by.keys()),
    'same_entry_time_price_direction': sum(all(a[k] == b[k] for k in ('entry_msc', 'entry_price', 'direction')) for key in common for a, b in [(off_by[key], on_by[key])]),
    'same_entry_time_price_direction_original_sl': sum(all(a[k] == b[k] for k in ('entry_msc', 'entry_price', 'direction', 'original_sl')) for key in common for a, b in [(off_by[key], on_by[key])]),
    'volume_changed_positions': sum(off_by[k]['volume'] != on_by[k]['volume'] for k in common),
    'costs_cash_delta': {k: float(sum((on_by[x][k] - off_by[x][k] for x in common), D(0))) for k in components},
    'net_cash_delta': float(sum((on_by[x]['net_cash'] - off_by[x]['net_cash'] for x in common), D(0))),
    'net_r_delta': float(sum((on_by[x]['net_r'] - off_by[x]['net_r'] for x in common), D(0))),
    'migrations': {name: {'n': len(ids), 'delta_cash': float(sum((on_by[x]['net_cash'] - off_by[x]['net_cash'] for x in ids), D(0))), 'delta_r': float(sum((on_by[x]['net_r'] - off_by[x]['net_r'] for x in ids), D(0))), 'setup_ids': ids} for name, ids in migrations.items()},
}

summary = {
    'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
    'status': 'QUARANTINED_BASELINE_ECONOMIC_DRIFT' if not historical['exact_economic_parity'] else 'PASS_INDEPENDENT_ACCOUNTING_NATIVE_WITH_DATA_LIMITATIONS',
    'comparative_adoption_gate': 'BLOCKED' if not historical['exact_economic_parity'] else 'PENDING_OTHER_GATES',
    'arms_descriptive_only': {name: stats(value) for name, value in arms.items()},
    'historical_off_control': historical, 'current_off_on_descriptive_only': descriptive,
    'accounting_checks': len(checks), 'accounting_errors': [c['name'] for c in checks if not c['passed']],
    'daytrade_reason_delimiter_repairs': repair,
    'limitations': [
        'Historical OFF economic reproduction failed; do not promote or call this a validated improvement.',
        'Current native recorded costs reflect this test symbol environment; historical swap schedule fidelity is not established.',
        '2025 was already viewed and is not new out of sample.',
        'Closed-trade drawdown does not measure intratrade equity or margin drawdown.',
        'No new optimization, threshold rescue, or MT5 rerun performed.',
    ],
    'input_sha256': inputs,
}
(OUT / 'independent_accounting.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
flat = [p for group in arms.values() for p in group]
with (OUT / 'independent_positions.csv').open('w', encoding='utf-8', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=list(flat[0])); writer.writeheader(); writer.writerows(flat)
md = ['# Independent native accounting: cap-only diagnostic', '', '**QUARANTINED: historical OFF economic control failed.**', '',
      'Recorded native deals are reconstructed by original position, including every profit, commission, swap and fee. These are descriptive accounting totals, not a passed experiment or adoption decision.', '',
      '| Arm | Trades | W/L | Net cash | Net R | Cash PF | Max loss streak |', '|---|---:|---:|---:|---:|---:|---:|']
for name in arms:
    a = summary['arms_descriptive_only'][name]
    md.append(f"| {name} | {a['n']} | {a['wins']}/{a['losses']} | {a['net_cash']:.2f} | {a['net_r']:.6f} | {a['pf_net_cash']:.6f} | {a['maximum_loss_streak_exit_order']} |")
md += ['', f"Historical control: {historical['differing_deals']} deal records differ; component cash drift {old_to_new}. All 694 identities, execution times, prices and reasons match. Eleven swap changes and three quantity changes remain an economic reproduction failure.", '',
       f"All {descriptive['matched_setup_ids']} current setup IDs are common; new={len(descriptive['new_in_on'])}, missing={len(descriptive['missing_in_on'])}. Current arms differ in net cash by {descriptive['net_cash_delta']:.2f}, but the original comparison gate remains blocked.", '',
       f"Accounting checks={len(checks)}, errors={len(summary['accounting_errors'])}. Daytrade reason text has unescaped semicolons; repaired only its free-text reason using fixed prefix and typed suffix, then cross-checked every risk and final cash against correctly escaped EXIT events and raw deals. Repair counts: {repair}.", '',
       'See [JSON](independent_accounting.json) and [positions](independent_positions.csv). Inputs are the archived quarantine copies; source bytes were not modified.', '']
(OUT / 'independent_accounting.md').write_text('\n'.join(md), encoding='utf-8')
print(json.dumps({k: summary[k] for k in ('status', 'arms_descriptive_only', 'accounting_checks', 'accounting_errors', 'daytrade_reason_delimiter_repairs')}))
if summary['accounting_errors']:
    raise SystemExit(1)
