"""Account the fixed native exit comparison; no new parameter/test runs."""
import importlib.util
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import ROOT, RUN, load, lp, put, sha

state = load(RUN / 'latest.json')
assert state['status'] in ['RESULTS_COLLECTED', 'ANALYSIS_COMPLETE_DO_NOT_ADOPT']
BATCH = lp(state['output'])
OUT = BATCH / 'analysis'
OUT.mkdir(exist_ok=True)
spec = importlib.util.spec_from_file_location('protected_native_reader', ROOT / 'tools/wave33_visual/analyze_h1_wait_native.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
reader.EVENTS += ['FIXED_RR_TP_CONFIRMED']
ns = {'s': 'urn:schemas-microsoft-com:office:spreadsheet'}
summary, frames, pairs, monthly, mechanism, inputs, repairs = {}, [], [], [], [], {}, []
for job in state['jobs']:
    window = job['id']
    reader.BATCH = lp(job['output'])
    reader.OUT = OUT
    report = next((reader.BATCH / 'native').glob('*.xml'))
    inputs[report.relative_to(ROOT).as_posix()] = sha(report)
    tree = ET.parse(report).getroot()
    rows = [[(''.join(c.itertext())).strip() for c in row.findall('s:Cell/s:Data', ns)] for row in tree.findall('.//s:Table/s:Row', ns)]
    native_rows = [dict(zip(rows[0], row)) for row in rows[1:]]
    native = {('on' if r['InpProtectAndRun'].lower() in ['true', '1'] else 'off'): r for r in native_rows}
    assert set(native) == {'off', 'on'}
    reader.native_html = lambda mode: {'Total Net Profit:': native[mode]['Profit'], 'Total Trades:': native[mode]['Trades'], 'Profit Factor:': native[mode]['Profit Factor']}
    positions, signals, waits, metrics = {}, {}, {}, {}
    for mode in ['off', 'on']:
        for suffix in ['events', 'raw_deals', 'h1_breakout_wait', 'relative_cost_risk', 'protected_runner', 'protected_runner_end']:
            path = reader.source(mode, suffix)
            inputs[path.relative_to(ROOT).as_posix()] = sha(path)
        p, events, sig, wait, info, fixed, raw = reader.extract(mode)
        # The legacy ledger field is the conceptual cap target. ON deliberately
        # submitted broker TP=0, so do not label that planned price as an order TP.
        p = p.rename(columns={'request_tp': 'planned_tp'})
        p['initial_broker_tp'] = 0.0 if mode == 'on' else p.planned_tp
        info.pop('native_html')
        info['native_xml'] = native[mode]
        info['native_equity_dd_percent'] = float(native[mode]['Equity DD %'])
        cash = np.r_[0, p.sort_values(['exit_msc', 'position_id']).net_cash.cumsum().to_numpy()]
        info['closed_cash_dd'] = float(np.max(np.maximum.accumulate(cash) - cash))
        info['mean_win_r'] = float(p.loc[p.net_r.gt(0), 'net_r'].mean())
        info['mean_loss_magnitude_r'] = float(-p.loc[p.net_r.lt(0), 'net_r'].mean())
        info['gross_zero_net_loss'] = int((p.price_profit.abs().lt(1e-9) & p.net_cash.lt(0)).sum())
        info['gross_nonnegative_net_loss'] = int((p.price_profit.ge(0) & p.net_cash.lt(0)).sum())
        policy = pd.read_csv(reader.source(mode, 'protected_runner'), sep=';')
        armed_ids = set(policy.loc[policy.event.eq('ARM'), 'setup_id'])
        p['runner_armed'] = p.setup_id.isin(armed_ids)
        stage = policy.groupby('setup_id').stage.max() if len(policy) else pd.Series(dtype=float)
        p['runner_max_stage'] = p.setup_id.map(stage).fillna(-1)
        p['window'] = window
        info['runner_armed_positions'] = int(p.runner_armed.sum())
        info['armed_then_net_loss'] = int((p.runner_armed & p.net_cash.lt(0)).sum())
        info['armed_gross_zero_net_loss'] = int((p.runner_armed & p.price_profit.abs().lt(1e-9) & p.net_cash.lt(0)).sum())
        info['policy_events'] = policy.event.value_counts().to_dict()
        for (armed, advanced), group in p.groupby([p.runner_armed, p.runner_max_stage.gt(0)]):
            mechanism.append(dict(window=window, mode=mode, armed=bool(armed), advanced_half_r_stage=bool(advanced), **reader.stats(group)))
        for month, group in p.groupby('entry_month'):
            monthly.append(dict(window=window, mode=mode, month=month, **reader.stats(group)))
        p.to_csv(OUT / f'positions_{window}_{mode}.csv', index=False)
        positions[mode], signals[mode], waits[mode], metrics[mode] = p, sig, wait, info
        frames.append(p)
        repairs += fixed
    paired = reader.pair(positions['off'], positions['on'], signals, waits)
    paired['window'] = window
    assert abs(paired.delta_cash.sum() - (metrics['on']['net_cash'] - metrics['off']['net_cash'])) < 1e-8
    attribution = []
    for category, group in paired.groupby('category'):
        attribution.append(dict(category=category, n=len(group), delta_cash=float(group.delta_cash.sum()), delta_r=float(group.delta_r.sum())))
    migration = []
    retained = paired.loc[paired.category.str.startswith('RETAINED')]
    for (off_w, on_w), group in retained.groupby(['off_winner', 'on_winner']):
        migration.append(dict(off_win=bool(off_w), on_win=bool(on_w), n=len(group), delta_cash=float(group.delta_cash.sum()), delta_r=float(group.delta_r.sum())))
    common = positions['off'].merge(positions['on'], on='candidate_key', suffixes=('_off', '_on'), validate='one_to_one')
    changes = {key: int(common[key + '_off'].ne(common[key + '_on']).sum()) for key in ['entry_msc', 'entry_price', 'initial_sl', 'planned_tp', 'initial_broker_tp', 'volume', 'exit_msc', 'exit_price', 'exit_reason']}
    comparison = dict(delta_cash=float(paired.delta_cash.sum()), delta_r=float(paired.delta_r.sum()), attribution=attribution, migrations=migration,
        matched=len(common), changes=changes, removed=int(paired.category.eq('REMOVED_OFF_POSITION').sum()), added=int(paired.category.eq('ADDED_ON_POSITION').sum()),
        gross_zero_losses_off=metrics['off']['gross_zero_net_loss'], gross_zero_losses_on=metrics['on']['gross_zero_net_loss'])
    summary[window] = dict(off=metrics['off'], on=metrics['on'], comparison=comparison)
    pairs.append(paired)

all_positions = pd.concat(frames, ignore_index=True)
all_pairs = pd.concat(pairs, ignore_index=True)
all_positions.to_csv(OUT / 'positions.csv', index=False)
all_pairs.to_csv(OUT / 'paired_trades.csv', index=False)
pd.DataFrame(monthly).to_csv(OUT / 'monthly.csv', index=False)
pd.DataFrame(mechanism).to_csv(OUT / 'mechanism.csv', index=False)
put(OUT / 'summary.json', summary)
put(OUT / 'csv_repairs.json', repairs)
put(OUT / 'input_hashes.json', inputs)
for name, digest in inputs.items():
    assert sha(ROOT / name) == digest, name

fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), constrained_layout=True)
for ax, window in zip(axes, ['year2025', 'year2024h2']):
    for mode, label, color in [('off', 'Current full TP', '#198a73'), ('on', 'Protected full-volume runner', '#c27735')]:
        p = all_positions.loc[all_positions.window.eq(window) & all_positions.arm.eq(mode)].sort_values(['exit_msc', 'position_id'])
        ax.plot(pd.to_datetime(p.exit_msc, unit='ms'), 5000 + p.net_cash.cumsum(), label=label, color=color)
    ax.axhline(5000, color='#888', lw=.7)
    ax.set(title=window, ylabel='Closed-position cash balance (USD)')
    ax.legend(fontsize=9);ax.grid(alpha=.2);ax.tick_params(axis='x', rotation=30)
fig.suptitle('Fixed protected-runner OFF/ON | full volume, no partial exits\nNative costs included; each window starts at5000; accepted cached-data limitations', fontsize=11)
fig.savefig(OUT / 'comparison.png', dpi=160)
plt.close(fig)
print(__import__('json').dumps({w:{'off_cash':a['off']['net_cash'],'on_cash':a['on']['net_cash'],'gross_zero_net_losses_on':a['on']['gross_zero_net_loss'],'comparison':a['comparison']} for w,a in summary.items()}))
