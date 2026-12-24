"""Reconcile two independent accounts and close this fixed comparison, no MT5 launch."""
from datetime import datetime, timezone
import csv
import os
import re

from common import ROOT, RUN, QA, load, lp, put, sha

state = load(RUN / 'latest.json')
assert state['status'] in ['RESULTS_COLLECTED', 'ANALYSIS_COMPLETE_DO_NOT_ADOPT']
BATCH = lp(state['output'])
OUT = BATCH / 'analysis'
s = load(OUT / 'summary.json')
a = load(OUT / 'independent_accounting.json')
i = load(OUT / 'integrity_audit.json')
assert a['status'] == 'PASS_INDEPENDENT_NATIVE_ACCOUNTING' and not a['accounting_errors']
assert i['status'] == 'PASS_WITH_NATIVE_DATA_AND_EXECUTION_LIMITATIONS' and not i['errors']
assert i['common_initial_fingerprints'] == ['6A98E0FFABE69851']
assert i['user_accepted_existing_tick_quality'] and not i['ea_or_preset_changed']
assert not i['tester_or_compiler_launched']
assert not load(BATCH / 'boundary_observations.json')
assert not load(BATCH / 'risk_boundary_observations.json')
checks = 0


def eq(actual, expected, tolerance=1e-8):
    global checks
    checks += 1
    assert abs(actual - expected) < tolerance, (actual, expected)


for w, d in s.items():
    for mode in ['off', 'on']:
        r, independent = d[mode], a['arms'][w][mode]
        mapping = {
            'n': 'n', 'wins': 'wins', 'losses': 'losses', 'net_cash': 'net_cash',
            'net_r': 'net_r', 'win_rate': 'win_rate', 'pf_cash': 'pf_net_cash',
            'mean_win_r': 'mean_win_r', 'mean_loss_magnitude_r': 'mean_loss_magnitude_r',
            'max_loss_streak': 'maximum_loss_streak', 'closed_cash_dd': 'closed_cash_dd',
            'gross_zero_net_loss': 'gross_price_zero_net_loss',
            'gross_nonnegative_net_loss': 'gross_price_nonnegative_net_loss',
            'runner_armed_positions': 'armed_positions', 'armed_then_net_loss': 'armed_net_losers',
            'native_equity_dd_percent': 'native_equity_dd_percent', 'over24h': 'over24h',
        }
        for key, other in mapping.items():
            eq(r[key], independent[other])
        for key, other in {'price_profit': 'profit', 'commission': 'commission', 'swap': 'swap', 'fee': 'fee'}.items():
            eq(r['costs'][key], independent['components'][other])
        eq(r['net_cash'], float(r['native_xml']['Profit']))
        eq(r['n'], int(r['native_xml']['Trades']))
        end = a['end_snapshots'][w][mode]
        for key in ['owned_open_positions', 'unsettled_entry_records', 'pending_sl_records',
                    'pending_close_records', 'tester_forced_exit_deals', 'censored_records']:
            eq(int(end[key]), 0)
        eq(int(end['end_reason']), 1)
        native = i['windows'][w]['arms'][mode]
        assert native['closed_full_volume'] and native['no_new_entries_after_cutoff']
        assert native['same_observed_payload_as_v204_on']
        assert not independent['more_than_one_fill_positions']
    parent = a['parent_v204_on_parity'][w]
    assert parent['all_time_price_quantity_cost_fields_exact'] and parent['initial_observed_contract_exact']
    eq(parent['new_off_native_cash'], d['off']['net_cash'])
    p, q = d['comparison'], a['pairs'][w]
    for key in ['matched', 'removed', 'added', 'delta_cash']:
        eq(p[key], q[key])
    for key in ['entry_msc', 'entry_price', 'initial_sl', 'planned_tp']:
        eq(p['changes'][key], 0)
    eq(p['changes']['initial_broker_tp'], p['matched'])
    for migration in p['migrations']:
        category = ('W' if migration['off_win'] else 'L') + '_TO_' + ('W' if migration['on_win'] else 'L')
        independent = next(row for row in q['attribution'] if row['category'] == category)
        for key, other in [('n', 'n'), ('delta_cash', 'delta_cash'), ('delta_r', 'delta_own_r')]:
            eq(migration[key], independent[other])
    assert p['delta_cash'] < 0 and d['on']['native_equity_dd_percent'] > d['off']['native_equity_dd_percent']
    assert d['on']['mean_r'] < d['off']['mean_r']

protected = load(QA / 'protected_before.json')
for name, digest in protected.items():
    assert sha(ROOT / name) == digest, name
    checks += 1
for source in ['input_hashes.json', 'independent_accounting.json', 'integrity_audit.json']:
    payload = load(OUT / source)
    hashes = payload if source == 'input_hashes.json' else payload['input_sha256']
    for name, digest in hashes.items():
        assert sha(lp(name) if os.path.isabs(name) else ROOT / name) == digest, name
        checks += 1


def link(path, parent=OUT):
    return os.path.relpath(path, parent).replace('\\', '/')


labels = {'year2025': '2025年', 'year2024h2': '2024年7〜12月'}
table = ['| 期間 | 方式 | 取引数 | 費用後損益 USD | 勝率 | Equity最大DD | 最大連敗 | 平均損益R | 全費用PF |',
         '|---|---|---:|---:|---:|---:|---:|---:|---:|']
for w, d in s.items():
    for mode, label in [('off', '現行TP'), ('on', '利確を延長＋段階SL')]:
        r = d[mode]
        table.append(f"| {labels[w]} | {label} | {r['n']} | {r['net_cash']:+,.2f} | {r['win_rate']:.2%} | {r['native_equity_dd_percent']:.2f}% | {r['max_loss_streak']} | {r['mean_r']:+.4f} | {r['pf_cash']:.4f} |")
migrations = ['| 期間 | 現行→新方式 | 件数 | 損益差 USD | 各取引の実初期リスク基準の差R |',
              '|---|---|---:|---:|---:|']
for w, d in s.items():
    for r in d['comparison']['migrations']:
        label = ('勝' if r['off_win'] else '負') + '→' + ('勝' if r['on_win'] else '負')
        migrations.append(f"| {labels[w]} | {label} | {r['n']} | {r['delta_cash']:+,.2f} | {r['delta_r']:+.4f} |")

monthly = list(csv.DictReader((OUT / 'monthly.csv').open(encoding='utf-8-sig', newline='')))
month_table = ['| 入口月 | 現行 USD | 新方式 USD | 差 USD |', '|---|---:|---:|---:|']
for w in ['year2024h2', 'year2025']:
    for month in sorted({r['month'] for r in monthly if r['window'] == w}):
        off, on = [next(r for r in monthly if r['window'] == w and r['month'] == month and r['mode'] == mode) for mode in ['off', 'on']]
        x, y = float(off['net_cash']), float(on['net_cash'])
        month_table.append(f'| {month} | {x:+,.2f} | {y:+,.2f} | {y-x:+,.2f} |')

report = f'''# Wave33：全量の利確延長＋段階SL 固定比較の結果

状態：**ANALYSIS_COMPLETE_DO_NOT_ADOPT**。新方式は両期間で費用後損益・DD・平均Rが悪化したため不採用。現行EA v2.05および既存presetは変更しない。追加のテスター実行なし。

## 比較結果

{chr(10).join(table)}

2025年の差は−672.49 USD / −18.1332R、2024年後半は−228.10 USD / −4.7368R。各窓を5000 USDから独立開始した実際の複利・ロット丸め込みの成績。Rは各取引の実約定数量と初期SLの金額リスクで正規化し、費用も含む。期間をつないだポートフォリオ成績ではない。

PFはpositionごとにprofit・commission・swap・feeを合算した勝敗で計算した。MT5 XMLのdeal集計PFと小差があるため、同一指標と混同しない。DDはMT5 XMLのEquity DD %、図は決済済position残高で、含み損益曲線ではない。

![費用後の決済残高](comparison.png)

## 固定した条件と変更点

[事前計画](../PLAN.md)を保持。XAUUSD+、M5→M1、Model4、5000 USD、leverage100、比較用の基準risk1%。spread/元SL幅が0.0305超ならrisk予算0.5倍。入口・深いFibの確定終値除外・逆①競合等は共通。部分利確・逆①確定後利益決済・H1突破待ち・週末前早期決済はOFF。

OFFは基準1Rと既知①手前の近い方へ全量TP、初期SL固定。ONは初回注文からbroker TP=0にし、同じ計算上のTPを仮想トリガーとして固定する。実約定後のentry・元SL・既知①から計算し、LONG Bid / SHORT Askで到達後に価格建値SLを要求する。さらにトリガーから最高到達が0.5R増すごとに希望SLを0.5Rずつ上げる。0.5Rは更新刻みであり、固定追従距離ではない。SL要求とbroker確認済SLを区別し、希望floor割れ中の設置待ちは新しい実行可能quoteで全量決済を要求する。

両群とも初回fillから24hで、実行可能な最初のquoteにて決済。休日・無tick時間中の24時間ちょうどでの決済やSL価格約定は保証しない。2024H2は新規入口を2025.01.01で打ち切り、保有だけ01.03まで管理。2025の新規入口cutoffは2026.01.01。2026の履歴payloadを開かない。

## 利益を伸ばせても全体が悪化した理由

平均勝ちRは2025年0.7322→1.2075、H2は0.6423→1.1166へ増加した。一方、現行の勝ち204件中92件、108件中43件が新方式では費用後負けへ移行し、増益を上回った。負け→勝ちは両窓0件。

{chr(10).join(migrations)}

負→負のcash改善283.80 / 115.91 USDは主に残高経路が低下した後の数量縮小によるもの。各取引の実リスクで正規化した差はほぼゼロで、元の負けを救った証拠ではない。共通入口の数量は155 / 103件変化した。2025年は新方式だけの1取引が追加され−1.00 USD / −0.0235R、消えた入口は0件。H2は追加・消失とも0件。

共通535入口は時刻・価格・初期SL・計算上のTPが一致し、決済時刻/価格/理由は現行勝ちの204 / 108件で変化した。`planned_tp`は計算上のTP、`initial_broker_tp`は実際の初回broker TPである。ONの後者は0で、OFFと同一TPが設置されたとの主張はしない。

## 建値・費用・執行の確認

価格利益ちょうど0から費用後負けになった新方式の取引は15 / 17件、合計−11.70 / −13.56 USD。価格利益が0以上でも費用後負けは16 / 18件ある。ただし勝→負の92 / 43件がすべて手数料だけで負けたわけではない。価格建値より不利な実際のSL約定・戻り・gapも含む。主要な代償は、現行TPで得られた利益を手放して伸びを待つことである。

トリガー到達後の費用後負けは93 / 43件（2025年は追加1件を含む）。最大連敗は7→17、5→11へ増加。平均保有は0.6995→1.0612h、0.8345→1.6047h。24.01h超保有は現行2 / 2件、新方式3 / 4件で、試験終了による打切りとは別に全件残した。

H2の例 `W33_XAUUSD+_5_1_LONG_1729886100_448` はentry2741.89、元SL2740.09、最終記録SL2745.49に対し、実exit2732.46。保有50.7833h、価格損益−113.16 USD、commission−0.72、swap−8.31、合計−122.19 USD / −5.6569Rだった。無quote区間を挟むため、上げたSLや24h制限は約定価格・実保有時間の上限を保証しない。この尾部損失を除外していない。

ONのSL確認は481 / 256回。2025年は12回のSL拒否を確認済へ数えず記録。H2は希望floor割れのfresh-quote成行決済要求2回が受理された。初期無効化なし、SLの不利方向への戻しなし、意図的部分決済なし、実際の複数fillもなし。4条件とも自然終了し、終了時の保有・未清算・SL待ち・決済待ち・強制終了・打切りはすべて0。

## 再現・会計・回収処理

- 新OFFは以前のv2.04 ONの全deal時刻/価格/数量/費用を両窓で完全再現。4条件の初期観測費用payload・指紋は同一 `6A98E0FFABE69851`。途中の費用変更なし。USD6/entry lot、exit commission0、fee0はcent丸め以内で実dealと一致した。
- 独立会計：{a['accounting_checks']:,}検査、エラー0、1071position。独立執行/保全監査：{i['check_evaluations']:,}検査、エラー0。新48＋既存148の純粋helper検査が各passで成功。主会計と独立会計の損益・R・費用・勝敗移行・入口差を再照合した。
- 回収原本`collect.py`を保持し、`collect_v2.py`だけで2つの書式不整合を修正した。protected検査ログは`checks`でなく`tests=48`。Configの2列CSVは自由文に未quoteの`;`を含むため、parameter後の全セルをvalueへ再結合する。raw bytesは変更せず、空/重複key拒否や全経済判定を保持。EA・注文・比較条件の修正や再走行はない。[修正記録]({link(QA / 'collection_parser_fix.json')})。
- 保護対象223資産・原本94・凍結77・runtime/parent cacheのSHAを独立照合。過去の別条件の費用再現失敗は今回の完全再現で書き換えない。

## 判定と次の扱い

今回の固定した出口は**不採用、現行EA維持**。0.5Rや月を後付け調整して救済しない。伸びた勝ちの平均やMFEだけから出口の有効性を判断できず、失った勝ち・費用・後続入口・数量の変化まで含めた実損益が必要だった。

両窓は既に閲覧した期間で未使用OOSではない。ユーザーが認めた既存データのまま条件を共通化した比較であり、純粋な実tick/過去全コスト忠実性を新たに認証しない。空の今回warningsファイルは既知のデータ制限解消を意味しない。今回の不採用判断と現行EAの収益性・OOS・demo/live認定は別である。

## 月別内訳（入口月・後付け選別なし）

{chr(10).join(month_table)}

## 証拠と再実行

- [主会計summary](summary.json)、[全position](positions.csv)、[対応取引](paired_trades.csv)、[月別](monthly.csv)、[到達段階](mechanism.csv)
- [独立会計](independent_accounting.md) / [JSON](independent_accounting.json) / [独立position](independent_positions.csv)
- [独立保全監査](integrity_audit.md) / [JSON](integrity_audit.json)
- [native終了](../native_completion.json)、[既知制限](../data_quality_limits.json)、[集計入力SHA](input_hashes.json)、[最終判定](decision.json)、[成果物SHA](artifact_manifest.json)
- 回収・解析コードは`tools/wave33_protected_runner/`に保存。`collect_v2.py`で回収後、`analyze.py`、`independent_accounting.py`、`audit_results.py`、`finalize.py`で集計・照合した。どれもMT5を起動しない。完了済batchを再回収する必要はない。
'''
(OUT / 'README.md').write_text(report, encoding='utf-8')

relative_report = BATCH.relative_to(ROOT).as_posix() + '/analysis/README.md'
documents = {
    '.company/qa/2026-11-07-wave33-protected-runner-results.md': '''# Wave33 protected runner：比較終了

結論：ANALYSIS_COMPLETE_DO_NOT_ADOPT。固定した全量利確延長＋段階SLは両期間で損益/DDが悪化し、通常EAへ採用しない。現行v2.05・既存presetを保持。

2025：現行+266.11→新方式−406.38 USD、勝率58.79→32.18%、DD14.79→20.92%、最大連敗7→17。2024H2：−551.00→−779.10 USD、57.45→34.57%、DD13.02→17.74%、最大連敗5→11。勝→負は92 / 43件、負→勝0件。共通入口535件の時刻・価格・初期SLは一致。

主/独立会計、native終了、費用・数量・実SL確認を照合済み。独立会計22526検査/0エラー、独立保全69288検査/0エラー。4passすべて自然終了、未決済/強制終了/打切り0。旧v2.04 ONを新OFFが経済deal完全再現。共通観測費用指紋6A98E0FFABE69851。既知データ品質と過去費用忠実性の未認定はそのまま。

回収のみ2つのschema修正をcollect_v2へ隔離し、元collector・source CSV・EAを保持。再走行なし。今回の出口不採用と現行EAの利益/OOS/live認定を分ける。
''',
    'docs/devlog/2026-11-07-wave33-protected-runner-results.md': '''# Wave33：伸びる勝ちより失った利確が大きかった

ユーザーの「終了した」を受け、v2.07の固定OFF/ON 4passを回収した。新方式は元TPを全量利確せず仮想triggerとし、建値SL→0.5R刻みのSL更新で保有を延ばす。部分利確なし、24h管理、入口条件・元SL・相対コストriskは共通。

2025の費用後cashは+266.11→−406.38 USD、H2は−551.00→−779.10 USD。平均勝ちは伸びたが、現行勝ち204件中92件・108件中43件が新方式では負けた。負→負のcash縮小は複利数量の変化で、救済効果ではない。共通535入口の時刻/価格/元SLが一致し、ONのみ2025の1入口−1USDが追加された。

回収の検査カウンタ名とConfig自由文の未quoteセミコロンをcollect_v2に局所修正。nativeログ・CSV原本・frozen collectorを保持し、再テストなし。主会計、独立会計22526検査、保全監査69288検査のエラー0。4条件終了残高・native XML一致、強制打切り0、保護対象223資産変更なし。

価格建値は費用後損益ゼロを意味しない。quote不在やgapでは確認済SLからも悪い値で約定し、24h超保有が起こる。その損失を削除しない。事前の両期間cash/DD基準から新方式は不採用。現行EAは変更せず、失敗後に0.5Rを再調整しない。
''',
    'knowledge/experiments/2026-11-07-wave33-protected-runner-results.md': '''# Wave33 fixed protected runner：不採用記録

仮説：現行TPで全量決済せず、同水準到達後に価格建値SL、以後0.5R刻みのSL更新を行えば、全量を保ちながら大きな伸びを回収できる。

固定比較：XAUUSD+ M5→M1、2025年と2024H2。OFF/ONだけ変更。全量・初期構造SL・24h・risk半減条件共通。既知cache品質はユーザー合意で維持。比較窓は既知期間、OOSではない。

結果：2025で−672.49 USD/−18.1332R、H2で−228.10 USD/−4.7368R悪化。勝→負92/43、負→勝0。平均勝ちRは増加したが勝率とDDが悪化したため不採用。通常EAを保持。

再利用する教訓：MFEや平均勝ちが伸びても、元の勝ちを失う率を含めた期待値は悪化し得る。建値SLは費用・gapを無効にしない。残高低下後の同じ負けのcash縮小を「負けを減らした」と帰属しない。全入口、自己リスクR、約定費用、後続入口を追う。失敗した固定policyを閾値や月除外で救済しない。
''',
    'content/seeds/2026-11-07-breakeven-trailing-can-sacrifice-winners.md': '''# 記事種：建値へ守れば利益が伸びる、とは限らない

問い：利確を待ち、SLを建値から段階的に上げれば、元の勝率を保ちながら大きな勝ちを取れるのか。

固定比較では平均の勝ちは増えたが、2025年は現行の勝ち204件中92件が負けへ変わり、費用後損益+266.11→−406.38 USD、DDも悪化した。別の2024年後半でも同方向。価格建値の決済でも手数料・swapで負けになる。

伝えたい点：利益を伸ばす戦略は、伸びた成功例と失った既存利益を一緒に数える。建値SLや24hルールも、quote不在とgapの実約定を消せない。複利で数量が小さくなっただけの損失減も区別する。

公開時は特定の実験の結果と明記し、トレーリング全般の無効性へ一般化しない。既知データ品質・既知期間で、収益性/live認定はしていない。
''',
}
for name, text in documents.items():
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    text += '\n[固定比較の結果・会計・監査証拠](' + link(ROOT / relative_report, path.parent) + ')\n'
    path.write_text(text, encoding='utf-8')

now = datetime.now(timezone.utc).isoformat()
decision = dict(
    status='ANALYSIS_COMPLETE_DO_NOT_ADOPT', recorded_at_utc=now,
    decision='REJECT_PROTECTED_RUNNER_RETAIN_CURRENT_V205',
    fixed_policy='full volume; existing TP as virtual trigger; price BE then0.5R ratchet;24h first executable quote',
    windows={w: dict(delta_cash=d['comparison']['delta_cash'], delta_own_r=d['comparison']['delta_r'],
                    off_cash=d['off']['net_cash'], on_cash=d['on']['net_cash']) for w, d in s.items()},
    accounting_checks=a['accounting_checks'], integrity_checks=i['check_evaluations'],
    final_reconciliation_checks=checks, errors=[], normal_ea_or_preset_changed=False,
    protected_assets_unchanged=len(protected), native_or_compiler_launched_during_analysis=False,
    current_baseline_reproduced_exactly=True, historical_cost_fidelity_established=False,
    pure_real_tick_certified=False, oos=False, live_ready=False,
    no_threshold_retuning=True, no_new_tests_started=True,
)
put(OUT / 'decision.json', decision)
acceptance = load(BATCH / 'native_completion.json')
for r in acceptance:
    r['native_profit_acceptance'] = 'ACCEPTED_FOR_FIXED_EXISTING_DATA_COMPARISON_NOT_PROMOTED'
    r['accounting_and_boundary_attribution_complete'] = True
put(OUT / 'results_acceptance.json', acceptance)
state['status'] = decision['status']
state['analysis'] = dict(completed_at_utc=now, decision=decision['decision'], report=str(OUT / 'README.md').removeprefix('\\\\?\\'))
for job in state['jobs']:
    job['status'] = decision['status']
put(BATCH / 'status.json', state)
put(RUN / 'latest.json', state)

paths = [p for p in OUT.iterdir() if p.is_file() and p.name != 'artifact_manifest.json']
paths += [ROOT / name for name in documents]
paths += [ROOT / 'tools/wave33_protected_runner' / name for name in [
    'analyze.py', 'independent_accounting.py', 'audit_results.py', 'finalize.py', 'collect_v2.py']]
paths += [BATCH / 'status.json', RUN / 'latest.json']
manifest = {p.relative_to(ROOT).as_posix(): sha(p) for p in paths}
put(OUT / 'artifact_manifest.json', manifest)
for name, digest in manifest.items():
    assert sha(ROOT / name) == digest
for path in [OUT / 'README.md'] + [ROOT / name for name in documents]:
    for ref in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding='utf-8')):
        if '://' not in ref:
            assert lp(os.path.normpath(str(path.parent / ref.split('#')[0]))).exists(), (str(path), ref)
print(__import__('json').dumps(dict(status=decision['status'], errors=0, reconciliation_checks=checks,
      artifact_hashes=len(manifest), normal_ea_changed=False, native_or_compiler_launched=False)))
