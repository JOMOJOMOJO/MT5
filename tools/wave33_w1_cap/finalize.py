"""Close the descriptive accounting, preserving the FAILED acceptance gate."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if os.name == 'nt' and not str(ROOT).startswith('\\\\?\\'):
    ROOT = Path('\\\\?\\' + str(ROOT))
BATCH = ROOT / 'reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e'
OUT = BATCH / 'analysis'


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


s = load(OUT / 'summary.json')
i = load(OUT / 'independent_accounting.json')
g = load(OUT / 'integrity_audit.json')
assert s['status'] == 'QUARANTINED_DESCRIPTIVE_ONLY_CONTROL_ECONOMIC_PARITY_FAILED'
assert i['status'] == 'QUARANTINED_BASELINE_ECONOMIC_DRIFT' and not i['accounting_errors']
assert g['status'] == 'FAIL_CONTROL_ECONOMIC_REPRODUCTION'
assert g['engineering_status'] == 'PASS_WITH_EVIDENCE_LIMITATIONS'
assert not [e for e in g['errors'] if e['gate'] == 'engineering']
assert [e for e in g['errors'] if e['gate'] == 'control_economic_reproduction']
for arm in ('cap_off', 'cap_on'):
    a, b = s[arm], i['arms_descriptive_only'][arm]
    for key in ('n', 'wins', 'losses', 'net_cash', 'net_r'):
        assert abs(a[key] - b[key]) < 1e-8, (arm, key)
    assert abs(a['pf_cash'] - b['pf_net_cash']) < 1e-10
    assert a['max_loss_streak'] == b['maximum_loss_streak_exit_order']
    assert abs(a['closed_cash_dd'] - b['closed_trade_cash_drawdown']) < 1e-8
prior = i['historical_off_control']
assert prior['differing_deals'] == 17 and not prior['exact_economic_parity']
assert prior['same_all_execution_times_prices_reasons']
assert abs(prior['component_cash_drift']['net_cash'] + 9.93) < 1e-8

a, b, comp = s['cap_off'], s['cap_on'], s['comparison']
pairs = pd.read_csv(OUT / 'paired_trades.csv')
assert len(pairs) == 347 and pairs.category.eq('RETAINED_SAME_ENTRY').all()
assert comp['migrations']['losses_to_wins'] == 33 and comp['migrations']['wins_to_losses'] == 0
groups = []
for (off_win, on_win), rows in pairs.groupby(['off_winner', 'on_winner']):
    groups.append({'off_winner': bool(off_win), 'on_winner': bool(on_win), 'n': len(rows),
                   'delta_r': float(rows.delta_r.sum()), 'delta_cash': float(rows.delta_cash.sum())})
(OUT / 'migration_attribution.json').write_text(json.dumps(groups, indent=2) + '\n', encoding='utf-8')
monthly = pd.read_csv(OUT / 'monthly.csv').pivot(index='entry_month', columns='arm', values='net_cash')
lines = [
    '# Wave33：1R上限・①が近い場合だけTP短縮の年次結果', '',
    '判定：**2条件とも年末まで完走／前回固定1Rの経済的再現は不一致／正式な比較受け入れ・採用は保留**。', '',
    '2025年・XAUUSD+・M5→M1・全量決済。SL・入口条件・24h・分割なしを共通とし、cap OFF/ONだけを変更した。'
    '[固定PLAN](../PLAN.md)の対照再現ゲートを緩めず、通常collectorは不一致で停止。'
    '[隔離保存のmanifest](../quarantine_manifest.json)へ原本SHA付きで保存した。以下は今回のnative記録値の記述であり、検証合格や実運用採用の結果ではない。', '',
    '## 今回の2条件の記録値', '',
    '| 指標 | 固定1R | ①が近い時だけ短縮 |', '|---|---:|---:|',
]
for label, left, right in [
    ('取引数', str(a['n']), str(b['n'])),
    ('勝ち／負け', f"{a['wins']}／{a['losses']}", f"{b['wins']}／{b['losses']}"),
    ('費用後勝率', f"{a['win_rate']:.2%}", f"{b['win_rate']:.2%}"),
    ('native費用後金額', f"${a['net_cash']:+,.2f}", f"${b['net_cash']:+,.2f}"),
    ('各取引の元risk金額で割ったR合計', f"{a['net_r']:+.4f}R", f"{b['net_r']:+.4f}R"),
    ('PF（費用を元positionへ合算）', f"{a['pf_cash']:.6f}", f"{b['pf_cash']:.6f}"),
    ('native equity DD', f"{a['native_equity_dd_percent']:.4f}%", f"{b['native_equity_dd_percent']:.4f}%"),
    ('最大連敗・決済順', str(a['max_loss_streak']), str(b['max_loss_streak'])),
    ('平均勝ち幅R', f"{a['average_win_r']:.4f}R", f"{b['average_win_r']:.4f}R"),
    ('平均負け幅R', f"{a['average_loss_magnitude_r']:.4f}R", f"{b['average_loss_magnitude_r']:.4f}R"),
]:
    lines.append(f'| {label} | {left} | {right} |')
lines += ['', f"差は{comp['delta_cash']:+.2f}ドル／{comp['delta_r']:+.4f}R。ただし①短縮も年間金額は−47.58ドル、PFは1未満。"
          '黒字化の達成や優位性の認定とはしない。', '',
          '全347件の入口時刻・価格・元SLは同じ。新規約定・消えた約定は0、33件が負け→勝ち、勝ち→負けは0。'
          '決済時刻は122件、数量は259件で変化した。保有時間・残高経路を含む通常EAの結果であり、同じ数量を固定した347件診断とは異なる。'
          f"SIGNALは{a['signal_count']}／{b['signal_count']}、ORDERは{a['request_orders']}／{b['request_orders']}、約定は347／347。未約定候補を約定分母へ混ぜない。", '',
          '勝ちを増やす代わりに利幅も小さくなる。短縮群の平均勝ちは約0.73R、平均負けは約1.04R。'
          'さらに各取引のrisk金額が異なり、R合計+0.7023でも、金額へ重み付けした実損益は−47.58ドルになる。'
          '勝率58.79%やR合計だけを黒字判定に使わない。', '',
          '## 前回の固定1Rを再現できなかった理由', '',
          '前回RR1は−672.83ドル、今回は−682.76ドルで−9.93ドルの差がある。全694dealのsetup・時刻・価格・決済理由は一致したが、17行が不一致。'
          '11決済のswap、3取引の数量（IN/OUTで6行）、それに対応する利益・commissionが異なった。', '',
          '| 旧固定1R→今回固定1Rの構成差 | 金額 |', '|---|---:|',
          '| 価格利益 | +$0.71 |', '| commission | +$0.18 |', '| swap | −$10.82 |', '| fee | $0.00 |', '| 合計 | −$9.93 |', '',
          'swap差が先に現れ、残高経路によるlot刻み差と整合するが、サーバーがいつ何のswap契約値を適用したかは直接記録されていない。'
          '凍結tick・source DB・EX5の一致だけで、実行時のswap設定まで固定できたとは認定できない。'
          'post-run DBのbyte差を解読せず、特定のDB更新が原因と断定しない。', '',
          'そのため事前ゲートはFAIL_CONTROL_ECONOMIC_REPRODUCTIONのまま。'
          '結果を見て許容幅を増やしたり、collectorを書き換えて合格させたりしていない。'
          '実行時の費用契約を記録・固定できることを確認する作業を、次の戦略調整より先に扱う。', '',
          '## 月別の記録値（入口月・ドル）', '', '| 月 | 固定1R | 短縮のみ | 差 |', '|---|---:|---:|---:|']
for month, row in monthly.iterrows():
    lines.append(f'| {month} | {row.cap_off:+.2f} | {row.cap_on:+.2f} | {row.cap_on-row.cap_off:+.2f} |')
lines += ['', '金額が改善したのは7/12月、黒字月は3→5月。月によって逆効果もあり、良い月だけ使う事後ルールは作らない。'
          '53週の記述的再標本化95%区間も元取引1件あたり差で0をまたぐ。対照再現失敗・既検討年の結果を独立OOSとは扱わない。', '',
          '![今回記録値・対照不一致のため隔離](comparison.png)', '',
          '## 会計・実装・資料の確認と限定', '',
          f"- [独立会計](independent_accounting.md)：{i['accounting_checks']:,}照合、計算エラー0。全deal費用・元position・数量・EXITとRを一致させた。",
          f"- [実装と対照監査](integrity_audit.md)：{g['check_evaluations']:,}照合。実装は{g['engineering_status']}、経済的対照再現の失敗を別に保持。",
          '- native cap46・RR54等の起動時検査成功。元211資産、凍結72資料、隔離39資料をSHA照合。元EX5・設定を変更せず、再テストしていない。',
          '- ①/known/注文spread/固定目標/元SLの不変と、実約定基準1Rを越えて延長しないことを確認。sidecarにはclose要求時の同時Bid/Askがなく、正確なtrigger quote・同tick順は独立に再証明できない。',
          '- ONの成行決済要求26回は2取引に集中し、すべてMarket closedで拒否された。全positionは最終的に決済済みだが、要求の送信とbroker受理・実約定を区別する。quoteの存在だけではその時刻の決済可能性を保証できない。',
          '- daytrade.csvは既存の自由文reasonに未引用セミコロンがあり、独立会計で各347行を固定prefix/typed tailでメモリ内復元し、正しく引用されたEXITと原dealへ全件照合した。元CSVは変更していない。',
          '- 2025年は既検討。生成/不整合tickの既知制約、broker時計の不確実性を維持し、純粋real-tickと認定しない。',
          '- 全347positionは両群で決済済み。24hを越える2件は休場を跨ぎ約49.17時間で初回実行可能quoteへ到達した記録。24hちょうどの約定を保証する結果ではない。',
          '- nativeXMLのdeal集計PFと、元positionへ全費用を帰属した本表PFは定義が異なる。closed cash DDもintratrade equity DDと区別する。', '',
          '## 結論', '',
          '「①が近い時だけ短縮」は今回の記録値で損失を減らしたが、年間金額は黒字にならず、前回対照の経済的再現ゲートも未達。'
          '**正式採用は保留し、通常EAへ反映しない。** 同一費用条件の再現を確認するまでは、新しいRR・SL・入口filterの追加探索へ進めない。', '',
          '[summary](summary.json)、[全347対応](paired_trades.csv)、[独立会計JSON](independent_accounting.json)、'
          '[実装/対照監査JSON](integrity_audit.json)、[月別](monthly.csv)、[方向別](sides.csv)。']
(OUT / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
completion = {'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
              'status': 'DESCRIPTIVE_ANALYSIS_COMPLETE_ACCEPTANCE_GATE_FAILED',
              'native_passes_completed': 2, 'normal_result_collection_accepted': False,
              'decision': 'DO_NOT_ADOPT_CONTROL_REPRODUCTION_FAILED_AND_NATIVE_ON_CASH_NEGATIVE',
              'control_economic_gate': g['status'], 'engineering': g['engineering_status'],
              'independent_accounting_checks': i['accounting_checks'],
              'delta_native_cash_descriptive': comp['delta_cash'],
              'delta_native_r_descriptive': comp['delta_r'],
              'native_on_cash_descriptive': b['net_cash'], 'root_independent_reconciled': True,
              'ea_or_preset_changed': False, 'tester_or_compiler_reexecuted': False,
              'next_work': 'Establish reproducible execution-time swap/cost contract before further strategy adjustment; not executed'}
(OUT / 'completion_audit.json').write_text(json.dumps(completion, indent=2) + '\n', encoding='utf-8')
for p in (BATCH / 'status.json', ROOT / 'reports/optimization/wave33_w1_cap_2025/latest.json'):
    state = load(p)
    assert state['batch'] == BATCH.name and state['status'] == 'VALIDATION_BLOCKED_CONTROL_PARITY'
    state['analysis_status'] = completion['status']
    state['analysis_report'] = 'analysis/README.md'
    state['comparison_decision'] = completion['decision']
    p.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
artifacts = list(OUT.glob('*')) + list((ROOT / 'tools/wave33_w1_cap').glob('*.py'))
(OUT / 'artifact_manifest.json').write_text(json.dumps({p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(artifacts)
                                                      if p.is_file() and p.name != 'artifact_manifest.json'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps(completion))
