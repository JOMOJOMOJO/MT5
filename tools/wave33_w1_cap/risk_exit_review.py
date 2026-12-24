"""Bounded descriptive risk/exit review; no SL/TP grid, EA edits or MT5 launch."""
from pathlib import Path
from datetime import datetime, timezone
import csv
import hashlib
import json
import os

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
BATCH = ROOT / 'reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e'
OUT = ROOT / 'reports/backtest/analysis/wave33_cap_followup_20261105'
OUT.mkdir(parents=True, exist_ok=True)
position_path = BATCH / 'analysis/positions_cap_on.csv'
cap_path = next((BATCH / 'quarantine/cap_on/source').glob('*_wave1_cap.csv'))
day_path = next((BATCH / 'quarantine/cap_on/source').glob('*_daytrade.csv'))
old_meta_path = ROOT / 'reports/backtest/analysis/wave33_winner_features_20261027/paths/metadata.csv'
inputs = [position_path, cap_path, day_path, old_meta_path]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before = {p.relative_to(ROOT).as_posix(): sha(p) for p in inputs}

p = pd.read_csv(position_path)
assert len(p) == 347 and p.setup_id.is_unique
p['winner'] = p.net_cash > 0
cap = pd.read_csv(cap_path, sep=';')
orders = cap.loc[cap.phase.eq('ORDER_FREEZE')].set_index('setup_id')
assert orders.index.is_unique
p = p.join(orders[['applied', 'order_spread_points', 'entry', 'original_sl', 'selected_tp']], on='setup_id')
assert p.applied.notna().all()
d = p.direction.map({'LONG': 1, 'SHORT': -1})
p['order_risk_price'] = abs(p.entry - p.original_sl)
p['request_rr'] = d * (p.selected_tp - p.entry) / p.order_risk_price
p['spread_r'] = p.order_spread_points * .01 / p.order_risk_price
p['wave1_span'] = abs(p.wave1_peak_price - p.wave1_start_price)
p['wave1_minutes'] = (pd.to_datetime(p.wave1_peak_at) - pd.to_datetime(p.wave1_start_at)).dt.total_seconds() / 60
p['wave1_span_r'] = p.wave1_span / p.order_risk_price
assert p.order_risk_price.gt(0).all() and p.request_rr.gt(0).all()
assert p.request_rr.le(1 + 1e-8).all()

def metrics(g):
    return {'n': len(g), 'wins': int(g.winner.sum()), 'losses': int((~g.winner).sum()),
            'win_rate': float(g.winner.mean()), 'net_cash': float(g.net_cash.sum()),
            'net_r': float(g.net_r.sum()),
            'costs': {c: float(g[c].sum()) for c in ['price_profit', 'commission', 'swap', 'fee']}}

side = {label: metrics(g) for label, g in p.groupby('direction')}
cells = []
for (direction, applied), g in p.groupby(['direction', 'applied']):
    cells.append({'direction': direction, 'cap_applied': bool(applied), **metrics(g)})
features = ['risk_money', 'order_risk_price', 'request_rr', 'spread_r', 'wave1_minutes', 'wave1_span_r']
feature_summaries = {}
for winner, g in p.groupby('winner'):
    feature_summaries['wins' if winner else 'losses'] = {
        'n': len(g),
        'mean': {f: float(g[f].mean()) for f in features},
        'median': {f: float(g[f].median()) for f in features},
        'q25': {f: float(g[f].quantile(.25)) for f in features},
        'q75': {f: float(g[f].quantile(.75)) for f in features}}

# Native MFE field is present but unused by this fixed-RR code path.
rows = []
repairs = 0
with day_path.open(encoding='utf-8-sig', newline='') as f:
    reader = csv.reader(f, delimiter=';')
    header = next(reader)
    assert len(header) == 24 and header[4] == 'reason'
    for row in reader:
        if len(row) > len(header):
            row = row[:4] + [';'.join(row[4:-19])] + row[-19:]
            repairs += 1
        assert len(row) == len(header)
        rows.append(dict(zip(header, row)))
day = pd.DataFrame(rows)
closed = day.loc[day.event.eq('DAYTRADE_POSITION_CLOSED')].copy()
assert len(closed) == 347 and closed.setup_id.is_unique
closed.max_favorable_r = pd.to_numeric(closed.max_favorable_r)
assert closed.max_favorable_r.eq(0).all()

old = pd.read_csv(old_meta_path)
old2025 = old.loc[old.cohort.eq('current_2025_v192')]
overlap = p.merge(old2025, on='setup_id', suffixes=('_now', '_old'))
matching = (overlap.entry_price_now - overlap.entry_price_old).abs().lt(1e-8) & (overlap.initial_sl_now - overlap.initial_sl_old).abs().lt(1e-8)
target_cell = p.direction.eq('LONG') & ~p.applied
removed = p.loc[target_cell]
kept = p.loc[~target_cell]

result = {
    'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
    'status': 'DESCRIPTIVE_ONLY_QUARANTINED_NATIVE_CONTROL_DRIFT_NO_STRATEGY_PROMOTION',
    'cohort': '2025 XAUUSD+ v2.03 cap ON; all347 original native positions',
    'baseline': metrics(p), 'side': side, 'natural_design_cells': cells,
    'winner_loss_feature_summaries': feature_summaries,
    'risk_weighting': {
        'cash_identity_residual': float(p.net_cash.sum() - (p.net_r * p.risk_money).sum()),
        'fixed50cash_algebraic_counterfactual': float(50 * p.net_r.sum()),
        'counterfactual_is_executable_backtest': False,
        'fixed50_note': 'Recorded returns reweighted to equal cashrisk only; ignores broker lot steps/minimum, endogenous cost/entry paths. Not a sizing recommendation.',
        'uniform_proportional_scaling_note': 'Ideal proportional scaling of every trade scales profit and loss together and cannot change the sign of cash expectancy. Native lot constraints can change actual paths.'},
    'one_followup_priority': {
        'candidate': 'Investigate LONG trades whose original1R remains before frozenW1 target (cap not applied)',
        'why': 'Largest negative inherent design cell, not a searched numerical threshold; sideprice imbalance remains before commission/swap.',
        'mechanically_omitted_sample': metrics(removed),
        'mechanically_retained_sample': metrics(kept),
        'warning': 'Selected after observing outcomes. Removing this group discards35 existing wins and47 losses. Future entries/sizing/costs change; no native filtered backtest or OOS evidence.'},
    'path_data_applicability': {
        'current_native_mfe_rows': len(closed), 'all_current_max_favorable_r_zero': True,
        'current_mfe_usable': False,
        'reason': 'v2.03 fixed-RR OnTick does not invoke stepSL tracker; zero is inactive/default, not proof winners/losers never had favorable movement.',
        'prior_path_cohort_counts': old.groupby('cohort').size().to_dict(),
        'prior2025_source_version': '1.92', 'prior2025_source_exit': 'half1R_stepSL_24h',
        'prior2025_rows': len(old2025), 'same_setup_overlap': len(overlap), 'same_entry_sl_overlap': int(matching.sum()),
        'prior_path_transfer_allowed': False,
        'stop_change_requirement': 'Need actual path order for current347, including winners that touch a proposed tighter stop before their original TP. MFE alone and old OHLC/Bid labels cannot establish this.'},
    'daytrade_reason_repairs_in_memory': repairs,
    'definitions': {
        'request_rr': 'Signed final selected orderTP minus orderentry divided by original orderSL width; entry-known geometry.',
        'spread_r': 'Order spread_points times native point0.01 divided by original orderSL width; excludes commission/swap and is not total cost.',
        'order_risk_price': 'Absolute orderentry minus originalSL; do not infer a volatility-normalized threshold.',
        'wave1_minutes': 'Confirmed signal W1 peak source time minus origin source time; not future-held duration.',
        'risk_money': 'Recorded monetary risk budget/lot outcome; current balance and lotsteps are endogenous, so winner/loss averages are not causal risk predictors.'},
    'limits': [
        'Original strict control economic reproduction failed (swap/quantity drift); current numbers remain quarantined.',
        'All2025 already viewed, no independent validation. Natural cells and continuous summaries are hypothesis generation only.',
        'No feature cutoff/SL/TP search, no MT5 launch, no source/preset change.',
        'Narrower stops can remove existing winners; farther TP can remove existing winners; neither preserves winrate by construction.'],
    'input_sha256': before,
}
assert abs(result['baseline']['net_cash'] + 47.58) < 1e-8
assert result['baseline']['wins'] == 204 and result['baseline']['losses'] == 143
assert len(removed) == 82 and int(removed.winner.sum()) == 35
assert all(sha(ROOT / name) == digest for name, digest in before.items())
(OUT / 'risk_exit_review.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')

lines = ['# 現行cap347件：リスク・SL/TP変更の前に見る範囲', '',
         '**記述的診断のみ。元対照の費用再現ゲート未達のため採用不可。**', '',
         '## 同じ入口でも方向と目標位置で差がある', '',
         '| 方向 | TP短縮 | 件数 | 勝ち/負け | 勝率 | 費用後金額 | 費用後R |', '|---|---|---:|---:|---:|---:|---:|']
for c in cells:
    lines.append(f"| {c['direction']} | {'あり' if c['cap_applied'] else 'なし'} | {c['n']} | {c['wins']}/{c['losses']} | {c['win_rate']:.2%} | {c['net_cash']:+.2f} | {c['net_r']:+.4f} |")
lines += ['', 'LONG全体は価格損益だけで−340.81ドル、SHORTは+655.42ドル。差はswapだけでは説明できない。', '',
          '次に一つだけ優先するなら「LONG・TP短縮なし」の82件の原因調査。このセルは既存ルールの自然な分類で、新しい数値閾値を探していない。'
          'ただし今回を見てから選んだ仮説であり、即座に除外しない。機械的除外では47負けと同時に35勝も消え、再エントリーや数量の経路も変わる。', '',
          '## 勝ち204件と負け143件の比較', '',
          '| ORDERで分かる特徴の中央値 | 勝ち204 | 負け143 |', '|---|---:|---:|']
for name, title in [('order_risk_price', 'SLまでの価格幅'), ('request_rr', '要求TPまでのR'), ('spread_r', 'spread/SL幅'), ('wave1_minutes', '①の長さ・分'), ('wave1_span_r', '①値幅/SL幅')]:
    lines.append(f"| {title} | {feature_summaries['wins']['median'][name]:.4f} | {feature_summaries['losses']['median'][name]:.4f} |")
lines += ['', '負けのSL幅が単純に広いわけではなく、中央値ではむしろ狭い。価格水準・volatility・方向が混ざるため、これをSL拡大の根拠や除外閾値にしない。'
          '負けのspread/Rは相対的に大きいが、commission/swapを含む全費用指標ではない。', '',
          '## リスク量と出口', '',
          '全取引のriskを同じ比率で増減する理想計算では損益も同倍率になり、期待値の符号は改善しない。'
          '固定50ドルriskへの単純再加重なら+35.11ドルになるが、nativeのlot刻み・最小数量・費用・後続入口を再現しておらず、利益化できる設定と扱わない。', '',
          '現行daytradeのmax_favorable_rは全347件で0。204勝を含め全件0で、v2.03固定RR経路ではstepSL trackerを呼ばないため、未計測の既定値である。'
          '「143負けは一度も含み益にならなかった」と読んではいけない。建値/追従やSL短縮を評価するには、元の勝ちが先に新SLへ触れる順序も必要。', '',
          '旧path studyの2025 v1.92は100件で、現在と同じsetupは28件だけ。入口/SLが同じ28件も当時の出口は半分利確/段階SLで、他年はv1.80。'
          'これらのOHLC/Bid診断や2020年334件の最大Rを、現行347件の建値・追従改善へ移植しない。', '',
          '[JSONと定義・SHA](risk_exit_review.json)。新しいSL/TP探索、EA変更、MT5起動は行っていない。']
(OUT / 'risk_exit_review.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
print(json.dumps({'status': result['status'], 'natural_cells': cells, 'current_mfe_usable': False,
                  'prior_path_same_entry_overlap': int(matching.sum()), 'native_or_tester_launched': False}))
