"""Reconcile and close the fixed native comparison, without launching MT5."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
BASE = ROOT / 'reports/optimization/wave33_relative_cost_risk_2024h2_2025'
BATCH = BASE / '20261105_141708_UTC_aa9bf4a6'
OUT = BATCH / 'analysis'


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def put(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


s = load(OUT / 'summary.json')
i = load(OUT / 'independent_accounting.json')
g = load(OUT / 'integrity_audit.json')
assert i['status'] == 'PASS_INDEPENDENT_NATIVE_ACCOUNTING' and not i['accounting_errors']
# The independent auditor explicitly exposes this gate. Historical cost fidelity
# and profitability are not inferred from an engineering pass.
assert g['status'] == 'PASS_WITH_DATA_AND_EXECUTION_LIMITATIONS', g['status']
assert not g['errors'], g['errors']
assert g['common_payload_count'] == 1
completion = load(BATCH / 'native_completion.json')
assert len(completion) == 4 and all(c['cost_contract_common'] for c in completion)
effects = {}
monthly = pd.read_csv(OUT / 'monthly.csv')
for window in ['year2025', 'year2024h2']:
    for mode in ['off', 'on']:
        a, b = s[window][mode], i['arms'][window][mode]
        for key in ['n', 'wins', 'losses', 'net_cash', 'net_r']:
            assert abs(a[key] - b[key]) < 1e-8, (window, mode, key)
        assert abs(a['pf_cash'] - b['pf_net_cash']) < 1e-10
        assert a['max_loss_streak'] == b['maximum_loss_streak_exit_order']
        assert abs(a['closed_cash_dd'] - b['closed_trade_cash_drawdown']) < 1e-8
        assert abs(a['native_equity_dd_percent'] - b['native_equity_dd_percent']) < 1e-8
        row = next(c for c in completion if c['window'] == window and c['mode'] == mode)
        assert abs(a['net_cash'] - float(row['net_cash'])) < 1e-8
    comp, paired = s[window]['comparison'], i['pairs'][window]
    assert not paired['missing_in_on'] and not paired['new_in_on']
    assert not any(paired['differing_fields'].values())
    assert comp['added'] == comp['removed'] == comp['wins_to_losses'] == comp['losses_to_wins'] == 0
    assert abs(comp['delta_cash'] - paired['delta_cash']) < 1e-8
    assert comp['changes']['volume'] == paired['volume_changed']
    a, b = s[window]['off'], s[window]['on']
    m = monthly[monthly.window.eq(window)].pivot(index='entry_month', columns='mode', values='net_cash')
    winner_r, loser_r = i['arms'][window]['on']['mean_win_r'], i['arms'][window]['on']['mean_loss_r_magnitude']
    effects[window] = {
        'delta_cash': comp['delta_cash'],
        'native_equity_dd_percentage_points_change': b['native_equity_dd_percent'] - a['native_equity_dd_percent'],
        'same_win_loss_sequence': True,
        'improved_entry_months': int((m.on > m.off).sum()),
        'worsened_entry_months': int((m.on < m.off).sum()),
        'positive_months_off': int(m.off.gt(0).sum()),
        'positive_months_on': int(m.on.gt(0).sum()),
        'mean_win_r_on': winner_r,
        'mean_loss_magnitude_r_on': loser_r,
        'equal_risk_descriptive_break_even_win_rate': loser_r / (winner_r + loser_r),
        'break_even_scope': 'Descriptive same-risk payoff identity; not a future win-rate target or conditional-size backtest.',
    }
for mode in ['off', 'on']:
    assert i['parent33_rescued_winners_2025'][mode]['present'] == 33
    assert i['parent33_rescued_winners_2025'][mode]['wins'] == 33
put(OUT / 'risk_effects.json', effects)

lines = [
    '# Wave33 v2.04：勝率を維持した条件付きrisk半減の結果', '',
    '判定：**4pass完走・同一の観測費用条件で比較成立。両期間で損益とDD改善。ただし2024年後半は赤字で、通常EAへの採用は保留。**', '',
    'XAUUSD+・M5→M1。両群とも基準1R、①が近い場合だけTPを①手前へ短縮、全量決済、元SL固定、24h保有上限。'
    '[実行前の固定PLAN](../../PLAN.md)どおり、最終発注quoteのspread/元SL幅が3.05%を超える場合にrisk予算を半分にするかだけを比較した。'
    '部分利確、SL追従、入口条件の追加、閾値・倍率の最適化は行っていない。各期間5000USDから独立開始。比較用risk1%は運用推奨値ではない。', '',
    '## 費用後の実成績', '',
    '| 期間 | 条件 | 取引数・勝/負 | 勝率 | 損益USD | PF・position全費用 | native equity DD | 最大連敗 |',
    '|---|---|---:|---:|---:|---:|---:|---:|',
]
for window, label in [('year2025', '2025通年'), ('year2024h2', '2024年7～12月')]:
    for mode, name in [('off', '通常risk'), ('on', '条件付き半減')]:
        a = s[window][mode]
        lines.append(f"| {label} | {name} | {a['n']}・{a['wins']}/{a['losses']} | {a['win_rate']:.2%} | {a['net_cash']:+,.2f} | {a['pf_cash']:.6f} | {a['native_equity_dd_percent']:.4f}% | {a['max_loss_streak']} |")
lines += ['', '2025は+$304.82、2024年後半は+$260.15の改善。手数料・swap・feeを含む全dealを元positionへまとめた損益。'
          'native XMLのPFはdeal行ごとの集計であり、表のposition集計PFとは小さく異なる。両定義は独立会計で照合済み。', '',
          '![各5000USDから独立開始・決済済み残高の比較](comparison.png)', '',
          '## 勝ちを失ったか・何が変わったか', '',
          '- 全347件／188件の入口時刻・価格・元SL・TP・決済時刻・価格・理由がOFF/ONで一致。新規・消失約定0、勝ち→負け0、負け→勝ち0。連敗の並びも同じ。',
          '- 予算半減の約定は2025で87件、2024年後半で102件。数量が変わったのは178件／131件。半減対象以外でも残高経路とlot刻みで数量が変わる。',
          '- 最小lot未満のSIZE_REJECTは0、最小lotへの切り上げによるrisk超過0。半減はSLを近づけたり、TPを広げたりする操作ではない。',
          '- 前回TP短縮で救済した33勝は両群ですべて保持。うち4件だけ予算半減。合計利益は+$581.63→+$563.91で、勝ちを保持しても利益額まで不変ではない。', '',
          '| 期間・群 | 件数 | 通常risk損益 | 半減ON損益 | 差 |', '|---|---:|---:|---:|---:|']
for window, label in [('year2025', '2025'), ('year2024h2', '2024後半')]:
    for key, group in [('high_ratio', '比率>3.05%'), ('other', 'それ以外')]:
        a = i['pairs'][window]['groups'][key]
        lines.append(f"| {label}・{group} | {a['n']} | {a['off_cash']:+.2f} | {a['on_cash']:+.2f} | {a['delta_cash']:+.2f} |")
lines += ['', '2025では対象群の損失縮小+$355.12に対し、その他の群の利益が$50.30減り、差引+$304.82。'
          '2024年後半は対象外86件も赤字であり、この指標だけで「勝てる取引」を識別できたとはいえない。'
          'spread絶対値が大きい場合だけを見ているのではなく、SL幅に対する相対的なspread負担を見ている。小さい構造SLや値動きの性質との交絡も残る。', '',
          '各取引自身の元riskで割るR合計は2025約+0.8655R、2024年後半約−17.0044Rでほぼ同じ。'
          '同じ取引結果に対する資金の重みを変える比較なので、cashやDDが変わっても自己risk基準Rがほぼ不変なのは整合的。'
          'OFFの実riskを共通単位にした補助値もJSONに残したが、固定riskで再テストした成績とは呼ばない。', '',
          '## 残る問題：勝率より実際の利幅', '',
          '2025の平均勝ち約+0.732R・平均負け約−1.038Rに対し、2024年後半は約+0.642R・約−1.080R。'
          '後半期間は勝率57.45%あっても、勝ち幅が小さく負け幅が大きいため赤字が残る。'
          '同じriskを仮定した記述的な損益分岐勝率は約58.65%／62.70%。条件付き数量・将来成績を保証する値ではない。'
          '基準RR1でも①でTPを短縮するため、実際の平均利益は1Rにならない。', '',
          '## 月別（入口月・USD）', '', '| 月 | 通常risk | 半減ON | 差 |', '|---|---:|---:|---:|']
for window in ['year2024h2', 'year2025']:
    m = monthly[monthly.window.eq(window)].pivot(index='entry_month', columns='mode', values='net_cash')
    for month, a in m.iterrows():
        lines.append(f'| {month} | {a.off:+.2f} | {a.on:+.2f} | {a.on-a.off:+.2f} |')
lines += ['', '金額改善は2025で8/12月、2024年後半で5/6月。すべての月が改善したわけではなく、2025年3月は小幅黒字から小幅赤字へ変化した。'
          'ここから不調月だけの追加ルールや新閾値を探していない。', '',
          '## 成立した検査と未成立の証明', '',
          f"- [独立会計](independent_accounting.md)：{i['accounting_checks']:,}照合、エラー0。native全deal費用・元position・実約定時元risk・riskログを一致させた。",
          f"- [独立実装/費用監査](integrity_audit.md)：{g['check_evaluations']:,}照合、エラー0。4passの完走、risk48/cap46/RR54の主要検査、共通かつ不変の観測費用payload、入口/SLTP/数量、原本SHAを確認。旧221資産・凍結76資料・保存原本86資料・private cache24資料も不変。",
          '- USD6/entry lot・exit commission0・fee0の事前flat profileに実dealがcent丸め以内で一致。2025 OFF/ON、2024 OFF/ONすべて同じINIT payload。途中driftなし。',
          '- これは今回の比較内の費用条件を確認した結果であり、過去の全swap/commission履歴を復元した証明ではない。以前の対照再現FAILは保持し、今回の通常risk−$38.71を旧cap−$47.58と同一費用の再現とは扱わない。',
          '- 両期間とも既検討で、未検討OOSではない。2025の生成/不整合tickに関する既知制約を引き継ぐ。2024H2のcache存在や今回journalに警告がないことだけで純粋real-tickを認定しない。',
          '- すべてのpositionは最終決済済み。ただし各群2件は24h超過。休場時は要求と実約定が一致しないため、24hちょうどの決済を保証しない。2025の発注準備348回に対し約定347件で、余分な1回は両群ともMarket closed（10018）拒否。',
          '- 24h超過の実保有は2025の2件が各約49.17h、2024H2は約49.53hと28.43h。成行close要求のMarket closed拒否は2025各26回、2024H2各7回で、両群共通。24h時点に約定可能quoteがあったとは認定しない。',
          '- 週単位20,000回の記述的再標本化で、差/元取引1件の95%区間は2025約[−0.166,+2.014]ドル、2024H2約[−0.903,+3.701]ドル。双方0を含む。既検討・事後選択された仮説であり、統計的な一般化を証明しない。',
          '- 2期間は各5000USDから独立開始。損益を単純合算して18か月の複利運用成績とは呼ばない。チャートは決済済み残高で、含み損を含むnative equity DDとは区別する。', '',
          '## 今回の判断', '',
          '**条件付きrisk半減は、勝ち機会を保ちながら損失とDDを抑える研究候補として残す。通常EAへの自動採用はしない。**'
          '両期間改善という固定比較の研究価値は確認した一方、2024年後半は赤字で、継続的な正の期待値は未達。'
          'この結果を根拠にriskを増やしたり、同じ年の閾値・倍率を調整して黒字化を狙ったりしない。'
          '次へ進むなら同じ規則を固定した独立検証を別計画にする。追加テスト・2026保護期間の参照・EA/preset変更は今回行っていない。', '',
          '[summary](summary.json)、[全535対応](paired_trades.csv)、[資金配分効果](risk_effects.json)、[独立会計JSON](independent_accounting.json)、'
          '[実装/費用監査JSON](integrity_audit.json)、[元データmanifest](../result_manifest.json)、[完了判定](completion_audit.json)。']
(OUT / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')

report_link = '../../reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6/analysis/README.md'
qa = ROOT / '.company/qa/2026-11-06-wave33-relative-risk-results.md'
qa.write_text('# Wave33 v2.04 条件付きrisk半減・結果QA\n\n'
    '状態：**PAIRED_OBSERVED_COST_COMPARISON_PASS / PROFITABILITY_NOT_ESTABLISHED / NOT_ADOPTED**。\n\n'
    f'[結果と全監査]({report_link})。4pass完走、全535入口/SLTP/出口対応、勝敗不変。独立会計と実装/観測費用監査を照合。'
    '2025は−$38.71→+$266.11、2024年後半は−$811.15→−$551.00。equity DDも17.6058→14.7925%、19.7467→13.0223%。\n\n'
    '起動前に未実施だった独立native監査は今回の成果物で確認。起動前の独立最終sourceレビューが未完だった履歴は書き換えない。'
    '旧対照再現FAILと今回の同一観測費用比較を分ける。歴史的費用忠実性・純粋real-tick・未検討OOS・継続黒字・demo/live適格性は未認定。\n\n'
    '閾値3.05%・倍率0.5は固定のまま。通常EA・preset変更、再compile、新規tester起動なし。両期間改善を研究価値として残すが、採用保留。\n', encoding='utf-8')
devlog = ROOT / 'docs/devlog/2026-11-06-wave33-relative-risk-results.md'
devlog.write_text('# Wave33：勝率を保ったrisk配分の固定比較を回収\n\n'
    'ユーザーの「続けて」で停止を解除し、2025/2024H2の4passを回収・独立会計/実装監査した。'
    f'[結果]({report_link})、[QA](../../.company/qa/2026-11-06-wave33-relative-risk-results.md)。\n\n'
    'spread/元SL>3.05%で予算0.5倍。入口・SLTP・出口は535件すべて不変、数量と残高経路だけが変わった。'
    '2025は+$304.82、2024H2は+$260.15改善、勝率と連敗数は不変、DDは縮小。旧TP短縮の救済33勝も保持。\n\n'
    '2024H2は赤字のまま。平均勝ち約0.64R/平均負け約1.08Rで、勝率57.45%だけでは足りない。'
    '条件付きrisk縮小は損失抑制候補として残すが継続黒字は未達、通常EAへ反映しない。'
    '歴史的費用再現・既検討期間・tick制約を残し、以前の対照FAILを解除しない。閾値再探索や追加テストは実行していない。\n', encoding='utf-8')
knowledge = ROOT / 'knowledge/experiments/2026-11-06-wave33-relative-cost-risk-results.md'
knowledge.write_text('# Wave33：条件付き数量縮小は勝率を保つが、期待値改善の証明とは別\n\n'
    f'[固定比較結果]({report_link})。3.05%/0.5を固定し、2期間4passで検証。'
    '2025は347件58.79%のまま−$38.71→+$266.11、2024H2は188件57.45%のまま−$811.15→−$551.00。\n\n'
    '高比率群の損失はほぼ半分になったが、通常群も後続残高・lot刻みで数量が変わる。各取引自身のrisk基準R合計はほぼ同じでもcash/DDは変わる。'
    '対象群は2025で87/347、2024H2で102/188。閾値は固定でも所属割合が変化し、対象外の2024H2も赤字。単純な勝ち負け分類器とは見なさない。\n\n'
    '負けの並びや機会を変えず損失負担を減らす研究価値はある。一方で平均勝ち/負け幅と費用を含む正の期待値、歴史的費用忠実性、未検討OOSは別の未達ゲート。'
    'この2期間を見て閾値/倍率や不調月を再調整しない。採用保留、通常EAは維持。\n', encoding='utf-8')
seed = ROOT / 'content/seeds/2026-11-06-same-win-rate-different-risk-allocation.md'
seed.write_text('# 同じ勝率・同じ入口でも、数量配分で損益は変わる\n\n'
    '全535入口のSLTP/決済位置と勝敗が同じでも、SLに対するspread負担が大きい取引だけrisk予算を半減すると、損益とDDは変わった。'
    '2025は黒字化、2024年後半は赤字縮小に留まった。数量を変えた実績と、各取引の自己risk単位Rがほぼ不変なことは両立する。\n\n'
    '外向けの論点は「高勝率なら資金を増やせばよい」ではなく、平均利益/損失・費用・数量の重みを同時に見る必要。'
    '利益の一般化や運用推奨は避け、既検討期間・費用/データ制約・採用保留も併記する。\n\n'
    f'[固定条件と原本への橋渡し]({report_link})、[再利用知見](../../knowledge/experiments/2026-11-06-wave33-relative-cost-risk-results.md)。\n', encoding='utf-8')

verdict = {
    'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
    'status': 'ANALYSIS_COMPLETE_RESEARCH_CANDIDATE_NOT_ADOPTED',
    'native_passes_completed': 4,
    'paired_observed_cost_contract': g['status'],
    'independent_accounting_checks': i['accounting_checks'],
    'root_independent_reconciled': True,
    'same_all_535_entry_sltp_exit_paths': True,
    'cash_and_native_equity_dd_improved_both_windows': True,
    'historical_cost_fidelity': 'NOT_ESTABLISHED',
    'untouched_oos': False,
    'profitability_established': False,
    'previous_control_reproduction_failure': 'PRESERVED_NOT_RECLASSIFIED',
    'decision': 'RETAIN_FIXED_RISK_REDUCTION_RESEARCH_CANDIDATE; DO_NOT_ADOPT_IN_NORMAL_EA',
    'ea_or_preset_changed': False,
    'tester_or_compiler_reexecuted': False,
    'new_threshold_or_multiplier_search': False,
    'native_performance': {w: {'off_cash': s[w]['off']['net_cash'], 'on_cash': s[w]['on']['net_cash'], **effects[w]} for w in effects},
}
put(OUT / 'completion_audit.json', verdict)
for path in [BATCH / 'status.json', BASE / 'latest.json']:
    state = load(path)
    assert state['batch'] == BATCH.name and state['status'] in ['RESULTS_COLLECTED', verdict['status']]
    state['status'] = verdict['status']
    state['analysis_report'] = 'analysis/README.md'
    state['analysis_completed_at_utc'] = verdict['recorded_at_utc']
    state['comparison_decision'] = verdict['decision']
    state['native_performance'] = 'PAIRED_OBSERVED_COST_COMPARISON_COMPLETE; NOT_ADOPTED'
    state['coverage'] = 'Same within-period M1/M5 streams confirmed; pure real-tick coverage not established'
    put(path, state)
artifacts = list(OUT.glob('*')) + list((ROOT / 'tools/wave33_relative_risk').glob('*.py')) + [qa, devlog, knowledge, seed]
put(OUT / 'artifact_manifest.json', {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(artifacts)
                                    if p.is_file() and p.name != 'artifact_manifest.json'})
print(json.dumps({k: verdict[k] for k in ['status', 'native_passes_completed', 'independent_accounting_checks', 'profitability_established', 'tester_or_compiler_reexecuted']}))
