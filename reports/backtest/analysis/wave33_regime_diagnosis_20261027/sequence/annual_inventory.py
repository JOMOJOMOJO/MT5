"""Inventory prior annual evidence without pooling it into 2025 v1.92 entries."""
import csv
import hashlib
import json
from pathlib import Path

repo = Path.cwd()
out = Path(__file__).resolve().parent
rows = []
hashes = {}
for version, directory, exit_rule in [
    ('1.70','wave33_v170_2020','basic RR1; opposite wave1 profit exit; no v1.92 partial/stepSL/24h'),
    ('1.80','wave33_v180_2020','RR1 plus wave1 TP extension; connected opposite cancel; no v1.92 partial/stepSL/24h'),
]:
    path = repo/'reports/backtest/runs'/directory/'analysis/streak_summary.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    hashes[str(path.relative_to(repo))] = hashlib.sha256(path.read_bytes()).hexdigest()
    for arm, result in data['results'].items():
        s = result['summary']
        run = dict(version=version, year=2020, symbol='XAUUSD+', arm=arm,
                   timeframes='M15xM5' if arm=='A' else 'M5xM1',
                   positions=s['n'], wins=s['wins'], losses=s['losses'], sum_r=s['sum_r'],
                   mean_r=s['mean_r'], cash=s['net_cash'], max_loss_streak=s['max_loss_streak'],
                   max_win_streak=s['max_win_streak'],
                   loss_streak_permutation_p=result['permutation']['max_loss_streak']['one_sided_p'],
                   loss_streak_holm6=result['permutation']['max_loss_streak']['holm_adjusted_p_family6'],
                   exit_rule=exit_rule,
                   compatibility='SUPPLEMENTARY_ONLY_DIFFERENT_YEAR_VERSION_EXITS_NOT_POOLABLE',
                   data_quality='native report real-tick quality0percent; source OHLC checked; generatedtick execution not equivalent to currentJanuary realticks',
                   source=str(path.relative_to(repo)))
        rows.append(run)
for directory,batch,exit_rule in [
    ('wave33_v185_2020','20261026_100045_50909ab6','scale flag OFF fixed/extended TP vs ON wave1/baseTP half+entryBE; no v1.92 stepSL/24h'),
    ('wave33_v185_prior_2020','20261026_164002_b8936809','scale OFF fixed/extended TP; prior-level exclusion OFF/ON; no v1.92 stepSL/24h'),
]:
    path = repo/'reports/backtest/runs'/directory/batch/'analysis/summary.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    assert data['status']=='PASS' and not data['failures']
    hashes[str(path.relative_to(repo))]=hashlib.sha256(path.read_bytes()).hexdigest()
    for name,s in data['runs'].items():
        arm='A' if '_a_' in name else 'B'
        rows.append(dict(version='1.85',year=2020,symbol='XAUUSD+',arm=name,
                         timeframes='M15xM5' if arm=='A' else 'M5xM1',
                         positions=s['closed_positions'],wins=s['position_net_wins'],losses=s['position_net_losses'],
                         sum_r=s['sum_r'],mean_r=s['mean_r'],cash=s['native']['net'],
                         max_loss_streak=s['max_loss_streak'],max_win_streak=s['max_win_streak'],
                         loss_streak_permutation_p=None,loss_streak_holm6=None,exit_rule=exit_rule,
                         compatibility='SUPPLEMENTARY_ONLY_DIFFERENT_YEAR_VERSION_EXITS_NOT_POOLABLE',
                         data_quality='2020 generatedticks all year; no realticks',source=str(path.relative_to(repo))))
with (out/'annual_inventory.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
(out/'annual_inventory_audit.json').write_text(json.dumps(dict(status='PASS_READ_ONLY_INVENTORY',source_hashes=hashes,
  no_pooling=True,inventory_row_count=sum(r['positions'] for r in rows),
  caution='versions and comparisonarms share many underlying entries and the same year; sum is rowinventory count only, not independent observations; priorOFF exactly reproduces scaleOFF'),indent=2),encoding='utf-8')
print(json.dumps(rows,indent=2))
