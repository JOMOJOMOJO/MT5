"""Describe quarantined native cap results without accepting the failed control.

No tester launches, parameter selection, source repair, or adoption decision.
"""
from pathlib import Path
import importlib.util
import json
import os
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
BATCH = ROOT / 'reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e'
ARCHIVE = BATCH / 'quarantine'
OUT = BATCH / 'analysis'
OUT.mkdir(exist_ok=True)
spec = importlib.util.spec_from_file_location('cap_native_reader', ROOT / 'tools/wave33_visual/analyze_h1_wait_native.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
reader.BATCH = ARCHIVE
reader.OUT = OUT
reader.EVENTS += ['FIXED_RR_TP_CONFIRMED']
manifest = json.loads((BATCH / 'quarantine_manifest.json').read_text(encoding='utf-8'))
assert manifest['status'] == 'QUARANTINED_CONTROL_ECONOMIC_PARITY_FAILED'
assert manifest['completed_passes'] == 2 and not manifest['normal_result_collection_accepted']

ns = {'s': 'urn:schemas-microsoft-com:office:spreadsheet'}
report = next((ARCHIVE / 'native').glob('*.xml'))
tree = ET.parse(report).getroot()
cells = [[(''.join(c.itertext())).strip() for c in row.findall('s:Cell/s:Data', ns)]
         for row in tree.findall('.//s:Table/s:Row', ns)]
head = cells[0]
xml_rows = [dict(zip(head, row)) for row in cells[1:]]
assert len(xml_rows) == 2
native = {}
for row in xml_rows:
    value = row['InpCapTPAtWave1'].lower()
    assert value in ('true', 'false', '1', '0')
    native['cap_on' if value in ('true', '1') else 'cap_off'] = row
assert set(native) == {'cap_off', 'cap_on'}
reader.native_html = lambda arm: {'Total Net Profit:': native[arm]['Profit'],
                                 'Total Trades:': native[arm]['Trades'],
                                 'Profit Factor:': native[arm]['Profit Factor']}
positions, events, signals, waits, summary = {}, {}, {}, {}, {}
repairs = []
hashes = {report.relative_to(ROOT).as_posix(): reader.sha(report)}
for arm in ('cap_off', 'cap_on'):
    for suffix in ('events', 'raw_deals', 'h1_breakout_wait', 'wave1_cap'):
        path = reader.source(arm, suffix)
        hashes[path.relative_to(ROOT).as_posix()] = reader.sha(path)
    p, e, sig, w, info, fixed, raw = reader.extract(arm)
    p = p.sort_values(['exit_msc', 'position_id'])
    cash_curve = np.r_[0, p.net_cash.cumsum().to_numpy()]
    r_curve = np.r_[0, p.net_r.cumsum().to_numpy()]
    info.pop('native_html')
    info.update(native_optimization_row=native[arm],
                native_equity_dd_percent=float(native[arm]['Equity DD %']),
                closed_cash_dd=float(np.max(np.maximum.accumulate(cash_curve) - cash_curve)),
                closed_r_dd=float(np.max(np.maximum.accumulate(r_curve) - r_curve)),
                average_win_r=float(p.loc[p.net_cash > 0, 'net_r'].mean()),
                average_loss_magnitude_r=float(-p.loc[p.net_cash < 0, 'net_r'].mean()),
                average_win_cash=float(p.loc[p.net_cash > 0, 'net_cash'].mean()),
                average_loss_magnitude_cash=float(-p.loc[p.net_cash < 0, 'net_cash'].mean()))
    positions[arm], events[arm], signals[arm], waits[arm], summary[arm] = p, e, sig, w, info
    repairs.extend(fixed)
    p.to_csv(OUT / ('positions_' + arm + '.csv'), index=False)
    print(json.dumps({'arm': arm, **{key: info[key] for key in ('n', 'wins', 'losses', 'net_cash', 'net_r', 'pf_cash', 'max_loss_streak')}}), flush=True)

paired = reader.pair(positions['cap_off'], positions['cap_on'],
                     {'off': signals['cap_off'], 'on': signals['cap_on']},
                     {'off': waits['cap_off'], 'on': waits['cap_on']})
assert abs(paired.delta_r.sum() - (summary['cap_on']['net_r'] - summary['cap_off']['net_r'])) < 1e-8
assert abs(paired.delta_cash.sum() - (summary['cap_on']['net_cash'] - summary['cap_off']['net_cash'])) < 1e-7
attr = []
for category, g in paired.groupby('category'):
    attr.append({'category': category, 'n': len(g), 'delta_r': float(g.delta_r.sum()), 'delta_cash': float(g.delta_cash.sum())})
matched = paired.loc[paired.off_setup_id.ne('') & paired.on_setup_id.ne('')]
migrations = {'matched': len(matched),
              'wins_to_losses': int((matched.off_winner.eq(True) & matched.on_winner.eq(False)).sum()),
              'losses_to_wins': int((matched.off_winner.eq(False) & matched.on_winner.eq(True)).sum()),
              'wins_kept': int((matched.off_winner.eq(True) & matched.on_winner.eq(True)).sum()),
              'losses_kept': int((matched.off_winner.eq(False) & matched.on_winner.eq(False)).sum())}
merged = positions['cap_off'].merge(positions['cap_on'], on='candidate_key', suffixes=('_off', '_on'), validate='one_to_one')
both = pd.concat(positions.values(), ignore_index=True)
monthly = pd.DataFrame([dict(arm=a, entry_month=m, **reader.stats(g)) for (a, m), g in both.groupby(['arm', 'entry_month'])])
sides = pd.DataFrame([dict(arm=a, direction=d, **reader.stats(g)) for (a, d), g in both.groupby(['arm', 'direction'])])
months = monthly.pivot(index='entry_month', columns='arm', values='net_cash')

# The week interval is descriptive on already-viewed, control-failed data.
paired['week'] = pd.to_datetime(paired.original_signal_at, format=reader.FMT).dt.strftime('%G-W%V')
weeks = pd.date_range('2025-01-01', '2025-12-31', freq='D').strftime('%G-W%V').unique()
weekly = paired.groupby('week').agg(delta_r=('delta_r', 'sum'), n=('off_setup_id', lambda x: x.ne('').sum())).reindex(weeks, fill_value=0)
rng = np.random.default_rng(2032025)
ix = rng.integers(0, len(weekly), size=(20000, len(weekly)))
den = weekly.n.to_numpy()[ix].sum(axis=1)
num = weekly.delta_r.to_numpy()[ix].sum(axis=1)
interval = np.quantile(num[den > 0] / den[den > 0], [.025, .975]).tolist()
summary['status'] = 'QUARANTINED_DESCRIPTIVE_ONLY_CONTROL_ECONOMIC_PARITY_FAILED'
summary['adoption_allowed'] = False
summary['comparison'] = {
    'delta_r': float(paired.delta_r.sum()), 'delta_cash': float(paired.delta_cash.sum()),
    'attribution': attr, 'migrations': migrations,
    'entry_time_changes': int(merged.entry_msc_off.ne(merged.entry_msc_on).sum()),
    'entry_price_changes': int(merged.entry_price_off.ne(merged.entry_price_on).sum()),
    'initial_sl_changes': int(merged.initial_sl_off.ne(merged.initial_sl_on).sum()),
    'volume_changes': int(merged.volume_off.ne(merged.volume_on).sum()),
    'exit_time_changes': int(merged.exit_msc_off.ne(merged.exit_msc_on).sum()),
    'cash_improved_months': int(months.cap_on.gt(months.cap_off).sum()),
    'positive_cash_months_off': int(months.cap_off.gt(0).sum()),
    'positive_cash_months_on': int(months.cap_on.gt(0).sum()),
    'weekly_clusters': len(weeks), 'bootstrap_reps': 20000,
    'weekly_bootstrap_95_delta_r_per_off_position': interval,
    'inference': 'DESCRIPTIVE_ONLY_VIEWED2025_CONTROL_PARITY_FAILED_NOT_NEW_OOS',
}
summary['limits'] = ['Original strict control economic reproduction gate FAILED; no accepted comparison or adoption',
                     'Actual native deal costs reflect this run, not proof of historical swap fidelity',
                     'Cash and sum R have different trade risk weights; a positive R sum can coexist with cash loss',
                     '2025 is already viewed, no new OOS; generated/mismatched tick limitations remain',
                     'Future entries and quantities are native EA outcomes, not frozen cohort positions']
for path, digest in hashes.items():
    assert reader.sha(ROOT / path) == digest
(OUT / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
(OUT / 'source_input_hashes.json').write_text(json.dumps(hashes, indent=2) + '\n', encoding='utf-8')
(OUT / 'csv_repairs.json').write_text(json.dumps(repairs, indent=2) + '\n', encoding='utf-8')
paired.to_csv(OUT / 'paired_trades.csv', index=False)
monthly.to_csv(OUT / 'monthly.csv', index=False)
sides.to_csv(OUT / 'sides.csv', index=False)
weekly.to_csv(OUT / 'weekly_deltas.csv')

fig, axes = plt.subplots(1, 2, figsize=(12, 4.7), constrained_layout=True)
for arm, label, color in [('cap_off', 'Fixed1R', '#697583'), ('cap_on', 'Cap at known Wave1', '#198a73')]:
    p = positions[arm].sort_values(['exit_msc', 'position_id'])
    axes[0].plot(pd.to_datetime(p.exit_msc, unit='ms'), 5000 + p.net_cash.cumsum(), label=label, color=color)
    m = monthly.loc[monthly.arm.eq(arm)]
    axes[1].plot(m.entry_month, m.net_cash, marker='o', label=label, color=color)
axes[0].axhline(5000, color='#666', lw=.7)
axes[0].set_title('Closed cash balance: actual native deal costs')
axes[1].axhline(0, color='#666', lw=.7)
axes[1].set_title('Monthly net cash by entry month')
axes[1].tick_params(axis='x', rotation=60)
for ax in axes:
    ax.set_ylabel('USD')
    ax.grid(axis='y', alpha=.2)
    ax.legend()
fig.suptitle('QUARANTINED: prior control economic reproduction FAILED\n2025 XAUUSD+ M5/M1 | full-position TP only | no adoption', fontsize=12)
fig.savefig(OUT / 'comparison.png', dpi=160)
plt.close(fig)
print(json.dumps(summary['comparison']), flush=True)
