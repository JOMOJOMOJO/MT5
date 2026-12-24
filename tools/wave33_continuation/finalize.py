"""Reconcile the diagnostic and record its limited conclusion; no new tests."""
from datetime import datetime, timezone

import pandas as pd

from common import ROOT, RUN, load, lp, put, sha

state = load(RUN / 'latest.json')
BATCH = lp(state['output'])
OUT = BATCH / 'analysis'
s = load(OUT / 'summary.json')
i = load(OUT / 'independent_analysis.json')
g = load(OUT / 'integrity_audit.json')
quality = load(OUT / 'native_data_quality.json')
ladder = pd.read_csv(OUT / 'ladder.csv')
assert i['status'] == 'DESCRIPTIVE_FIXED535_PRICE_PATH_ANALYSIS_COMPLETE' and not i['errors']
assert g['status'] == 'PASS_WITH_PRICE_PATH_AND_DATA_LIMITATIONS' and not g['errors']
assert g['pure_real_tick_gate'] == 'FAIL_KNOWN_GENERATED_OR_DISCARDED_TICKS_IN_BOTH_WINDOWS'
for window in ['year2025', 'year2024h2']:
    a, b = s[window], i['windows'][window]
    for left, right in [('n', 'cohort_rows'), ('native_wins', 'native_winners'), ('native_losses', 'native_losses'),
                        ('current_tp_strict_hits', 'current_tp_crossed_within_strict_horizon'),
                        ('current_tp_then_original_sl', 'current_tp_crossers_later_original_sl'),
                        ('current_tp_then_ever_at_or_below_entry', 'current_tp_crossers_later_at_or_below_entry')]:
        assert a[left] == b[right], (window, left)
    for item in b['ladder']:
        row = ladder.loc[ladder.window.eq(window) & ladder.target.eq(item['target'])].iloc[0]
        assert row.target_hits == item['total_hits']
        assert row.native_wins_not_reaching_target == item['native_winners_not_reaching_target']
        assert row.native_losses_reaching_target == item['native_losses_reaching_target']
    assert a['censored'] == 0 and a['native_quote_timestamp_price_exact'] == a['n']
    assert quality[window]['real_tick_discarded_minutes'] > 0

lines = ['# Wave33：利確後の伸びと取り逃し・全535入口の結果', '',
    '**2期間とも完走。伸びる余地はあるが、一律TP延長の採用根拠にはしない。現行EAは維持。**', '',
    '[固定PLAN](../../PLAN.md)の全535実約定を、元SLまたは厳密24時間まで注文なしで追跡した。'
    '現在の利確を残した場合の実利益と、延長後の費用込み運用成績を比較したテストではない。'
    '期間別の数値は保存済み・再構築quote経路の記述である。特に2024年後半の実tick破棄が大きく、相場への一般化は保留する。', '',
    '## 元SLまたは24hより先に各段階へ到達した件数', '',
    '| 到達段階 | 2025・347入口 | 全入口比 | 2024後半・188入口 | 全入口比 |', '|---|---:|---:|---:|---:|']
names = {'CURRENT_TP': '現在TP（①短縮を含む）', 'R1': '1R', 'R1_25': '1.25R', 'R1_5': '1.5R', 'R2': '2R', 'R3': '3R', 'R5': '5R'}
for key, label in names.items():
    a = ladder.loc[ladder.window.eq('year2025') & ladder.target.eq(key)].iloc[0]
    b = ladder.loc[ladder.window.eq('year2024h2') & ladder.target.eq(key)].iloc[0]
    lines.append(f'| {label} | {a.target_hits} | {a.hit_fraction_all_entries:.2%} | {b.target_hits} | {b.hit_fraction_all_entries:.2%} |')
lines += ['', '現在のnative勝ちは204件／108件。2025の1件は1/31の入口から週末を跨ぎ49.17時間後にTPへ届いた取引で、'
          '厳密24h内の到達203件へ混ぜていない。ID・native費用後利益+$4.13・期限/出口は[対応表](native_quote_parity.csv)と独立監査に残した。'
          '535件すべてnative出口時刻/価格のquote照合は一致し、未開始・打切り・不正quote・schemaエラー0。'
          '同millisecond内のbroker約定順序まで再証明したものではない。', '',
          '到達Rはエントリー時の元SL価格幅を1Rとする絶対距離で、現在TPから追加でそのRだけ伸びたという意味ではない。'
          'また「未達」は常に実現損失ではない。24h時点手前の最終quoteがプラスのケースもあり、期限ちょうどの約定を仮定していない。', '',
          '## 現在の勝ちをどれくらい取り逃すか', '',
          '| 目標 | 2025：元204勝のうち未達 | そのうち元SLへ | 2024後半：元108勝のうち未達 | そのうち元SLへ |',
          '|---|---:|---:|---:|---:|']
for key in ['R1', 'R1_25', 'R1_5', 'R2', 'R3', 'R5']:
    a = next(r for r in i['windows']['year2025']['ladder'] if r['target'] == key)
    b = next(r for r in i['windows']['year2024h2']['ladder'] if r['target'] == key)
    lines.append(f"| {names[key]} | {a['native_winners_not_reaching_target']} | {a['nonreaching_native_winners_sl_endpoint']} | {b['native_winners_not_reaching_target']} | {b['nonreaching_native_winners_sl_endpoint']} |")
lines += ['', 'たとえば1.5Rに届かない現在の勝ちは80/204件・32/108件。そのうち78件・30件は元SLまで戻る。'
          '2Rでは104/204件・46/108件が未達、99件・43件は元SLへ戻る。'
          '元の負けが上の固定段階へ届く新規救済は0。どの段階が最良かを選別していない。', '',
          '## それでも、利幅の余地自体はある', '',
          '| 現在TPに届いた取引だけを追跡 | 2025・203件 | 2024後半・108件 |', '|---|---:|---:|']
a, b = s['year2025'], s['year2024h2']
lines += [f"| その後の最高到達R・中央値 | {a['after_current_tp_peak_absolute_price_r']['0.5']:.2f}R | {b['after_current_tp_peak_absolute_price_r']['0.5']:.2f}R |",
          f"| 最高到達R・最大値 | {a['after_current_tp_peak_absolute_price_r']['1']:.2f}R | {b['after_current_tp_peak_absolute_price_r']['1']:.2f}R |",
          f"| 現在TPより追加の到達幅・中央値 | {a['after_current_tp_extra_peak_over_frozen_tp_r']['0.5']:.2f}R | {b['after_current_tp_extra_peak_over_frozen_tp_r']['0.5']:.2f}R |",
          f"| その後、建値以下を再訪 | {a['current_tp_then_ever_at_or_below_entry']}/203（{a['current_tp_then_ever_at_or_below_entry']/203:.1%}） | {b['current_tp_then_ever_at_or_below_entry']}/108（{b['current_tp_then_ever_at_or_below_entry']/108:.1%}） |",
          f"| その後、元SLまで再訪 | {a['current_tp_then_original_sl']}/203（{a['current_tp_then_original_sl']/203:.1%}） | {b['current_tp_then_original_sl']}/108（{b['current_tp_then_original_sl']/108:.1%}） |", '',
          '戻りの件数は「TPの直後に必ず反落した」という意味ではなく、元SLまたは24hまで無管理で保有した経路の結果。'
          '先に大きく伸びてから戻る場合も含む。最大戻り幅はrolling peakから後のquoteへの落差であり、未来の高値と過去の安値を逆順に組み合わせていない。'
          '極値と段階到達時刻だけで、任意の建値/追従SLの損益を再現することはできない。', '',
          '![全入口の段階到達率と利確後の伸びの分布](continuation.png)', '',
          '## データ品質：新しく明確になった制約', '',
          '| native最終期間summary・重複除外 | 2025 | 2024後半＋年末追跡 |', '|---|---:|---:|']
for label, key in [('期間内minute bars', 'total_minute_bars'), ('実tick不在で生成を使用したminutes', 'real_tick_absent_minutes'),
                   ('実tickを破棄して生成を使用したminutes', 'real_tick_discarded_minutes'),
                   ('価格不一致ticks・期間summary値', 'price_mismatch_ticks'), ('価格不一致minute bars', 'price_mismatch_bars')]:
    lines.append(f"| {label} | {quality['year2025'][key]:,} | {quality['year2024h2'][key]:,} |")
lines += ['', '2024後半は29,472/180,916分（約16.3%）の実tick破棄と、9日分の全実tick破棄が記録されている。'
          '日別警告は主に7/1～7/30。元データと同じcacheによる一致は、生成経路が実際の相場の到達順序と同じであることを保証しない。'
          '警告のある期間を後から除外して良い成績へ作り直していない。', '',
          '2025の期間summaryは不在6分・破棄14分・価格不一致1,297ticks/14bars。'
          '日別行169と1,297を足した1,466を期間総数として使わない。tester/coreの重複行や日別の累計counterを加算しない。'
          '旧資料の1,466という記述は当時の集計として保持し、今回のauthoritative period summaryで補足する。'
          'Last price不在時のBid使用は別に記録し、Bid/Askそのものの欠測と混同しない。', '',
          '[品質summaryと原ログ行](native_data_quality.json)、[独立監査](integrity_audit.md)。'
          '旧collectorのwarning一覧は広いregexによる部分抽出で、モード説明の「generating based on real ticks」も拾う一方、'
          '「real ticks discarded」「not matched」等の期間summaryを取りこぼす。元一覧・原ログを改変せず、新parserで完全なsummaryを補った。', '',
          '## 実運用成績との違い・今回の判断', '',
          '- これは価格到達の診断。変更後swap/commission/fee、broker滑り/拒否、実際の利益確定や複利成績を計算していない。',
          '- 元TP後の仮想保有が続くと、その間に本来の次の入口が現れる。今回の無管理延長区間に入る元入口は55件／38件。実EAでは保有制約で入口集合が変わり得るので、535件をそのまま延長運用できるとは扱わない。',
          '- 全535件でfillと同msのquoteを1個ずつ除外。開始遅れ中央値は2025が202ms、H2が254.5ms、最大9.779秒／27.293秒。同ms順序や開始前の動きは復元しない。',
          '- 価格経路の独立tick再出力は未実施。元cohort・ソース・出力整合とnative終点535件の照合であり、全tickを独立計算した検証と呼ばない。',
          '- 両期間は既検討。OOS・pure real-tick・新出口の収益性はいずれも未認定。', '',
          '**一律TP延長は採用せず、現行EAを維持する。** 伸びる余地は残るが、勝ちを保持したまま取り切れるとは確認できなかった。'
          '次の出口研究を行うなら、データ品質を確認した固定データを先に用意し、利益保護を伴う規則を一つだけ事前に固定してnative比較する。'
          'この診断を見て最良TP・追従幅・分割率を選び出したり、現行EAへ追加したりしていない。今回は結果確認で終了し、新しいEA起動は行っていない。', '',
          f"会計/到達率の独立集計は{i['check_count']}照合、出力/実装の独立監査は{g['checks']:,}照合、どちらもエラー0。"
          '工学的な整合と価格データ品質の不合格は別判定として保存する。', '',
          '[summary](summary.json)、[全535経路](positions.csv)、[7段階の対応](ladder.csv)、[独立集計JSON](independent_analysis.json)、'
          '[独立監査JSON](integrity_audit.json)、[元の回収manifest](../result_manifest.json)。']
(OUT / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')

report = '../../reports/backtest/runs/wave33_continuation_2024h2_2025/' + BATCH.name + '/analysis/README.md'
qa = ROOT / '.company/qa/2026-11-06-wave33-continuation-results.md'
qa.write_text('# Wave33 全535利確後経路・結果QA\n\n'
    '**OUTPUT_INTEGRITY_PASS_WITH_LIMITATIONS / PURE_REAL_TICK_FAIL / NO_EXIT_ADOPTION**。\n\n'
    f'[結果と原本]({report})。2期間正常終了、36境界テスト各pass成功、全535行・3745目標行、注文0。'
    'native出口535件のquote時刻/価格は一致。1件の49.17h後TPは厳密24hへ含めず、203/108到達として保持。\n\n'
    '利確後の最高到達中央値1.97R/2.59Rだが元SL再訪162/203・85/108。利益保護の研究余地はあるが、一律延長は採用しない。'
    '現行EA/設定変更、新しいnative実行なし。\n\n'
    '新たにH2原ログの実tick破棄29472/180916分・9whole daysが確認された。2025も不在6分/破棄14分。'
    '日別累計/複数journalを重複加算せず、期間summaryの価格不一致1297/4113971ticksを採用する。'
    '旧warning抽出が期間summaryを取りこぼすため、別parserで補い、元資料は保持。品質不合格を工学PASSで相殺しない。\n', encoding='utf-8')
devlog = ROOT / 'docs/devlog/2026-11-06-wave33-continuation-results.md'
devlog.write_text('# Wave33：伸びる余地は確認、無管理の延長とデータ品質に制約\n\n'
    f'[全535診断]({report})、[結果QA](../../.company/qa/2026-11-06-wave33-continuation-results.md)。'
    'ユーザーの「確認して」で回収再開。全535件・注文0・正常終了を確認し、独立集計/監査と照合した。\n\n'
    '現在TP後の最高到達中央値は1.97R/2.59R、最大23.48R/31.55R。一方、元SL再訪は約8割、建値以下再訪は約9割。'
    '一律TP延長は元の勝ちを大きく失い得る。極値だけで追従SLの効果は再現できず、新しい出口は追加しない。\n\n'
    'nativeH2原ログから実tick破棄29472分・9日分の記録を確認。旧collectorのwarningregexでは期間summaryが抜け、'
    '日別累計の加算も誤解を生むため、原本を保持して期間summary用parserを追加した。'
    '現行採用と継続収益性/データ品質認定を分け、品質確認後の一つの利益保護比較を次の候補とする。追加起動/最適化なし。\n', encoding='utf-8')
knowledge = ROOT / 'knowledge/experiments/2026-11-06-wave33-continuation-results.md'
knowledge.write_text('# Wave33：利確後の最大値と実現可能な出口を分ける\n\n'
    f'[固定診断]({report})で535入口・元SL/24h内を観測。最高到達は23.48R/31.55Rまであるが、'
    '現在TPから無管理なら約8割が元SL、約9割が建値以下を再訪した。高いMFEをそのまま利益に変換しない。\n\n'
    '一律延長は元の勝ちを失い得る。次の候補は利益保護の一つの固定比較だが、極値/段階時刻から任意のtrailを後付け再現しない。'
    '元の入口が延長仮想保有と重なるため、固定535件の結果を実EAの成績と混同しない。\n\n'
    'H2には約16.3%のminute barsで実tick破棄があり、9日分は全実tickを破棄。正しいソース/会計照合だけでは価格経路の市場忠実性は保証できない。'
    '先にデータ品質を確認し、新exit採用は保留。現在のEAは変更せず結果のみ保存。\n', encoding='utf-8')
seed = ROOT / 'content/seeds/2026-11-06-mfe-is-not-captured-profit.md'
seed.write_text('# 30R伸びたチャートでも、30R取れる出口とは限らない\n\n'
    '入口と元SLを固定した診断では、大きな伸びがあっても、その後利益を失う経路が多かった。'
    '最高値は未来が分かれば選べる値で、現実の利確ルールではない。元の勝ちの維持、戻りの時間順、保有による次の入口の変化、費用が必要。\n\n'
    'さらに、工程の整合確認が通ってもデータに生成tickが多い場合がある。検証の完走・正しい集計・市場に忠実な価格経路・収益性を分けて伝える。'
    '利益や再現性の保証に使わず、内部の研究例として扱う。\n\n'
    f'[条件と制約]({report})、[再利用知見](../../knowledge/experiments/2026-11-06-wave33-continuation-results.md)。\n', encoding='utf-8')
completion = {'recorded_at_utc': datetime.now(timezone.utc).isoformat(), 'status': 'ANALYSIS_COMPLETE_NO_EXIT_CHANGE',
    'original_entries': 535, 'native_jobs_completed': 2, 'orders_sent': 0, 'root_independent_reconciled': True,
    'independent_analysis_checks': i['check_count'], 'independent_integrity_checks': g['checks'],
    'output_integrity': g['status'], 'pure_real_tick_gate': g['pure_real_tick_gate'],
    'decision': 'KEEP_CURRENT_EA; DO_NOT_ADOPT_BLANKET_TP_EXTENSION; QUALIFY_DATA_BEFORE_ONE_FIXED_PROFIT_PROTECTION_TEST',
    'new_exit_rule_adopted': False, 'native_exit_profit_established': False, 'untouched_oos': False,
    'tester_or_compiler_reexecuted': False, 'ea_or_preset_changed': False,
    'native_winners_reference': 312, 'current_tp_hits_within_strict24h': 311, 'strict_horizon_difference_accounted': True}
put(OUT / 'completion_audit.json', completion)
for path in [BATCH / 'status.json', RUN / 'latest.json']:
    current = load(path)
    assert current['batch'] == BATCH.name and current['status'] in ['RESULTS_COLLECTED', completion['status']]
    current['status'] = completion['status']
    current['analysis_report'] = 'analysis/README.md'
    current['analysis_completed_at_utc'] = completion['recorded_at_utc']
    current['comparison_decision'] = completion['decision']
    current['native_performance'] = 'NO_ORDER_PATH_DIAGNOSTIC_COMPLETE; NO_EXIT_PROFIT_OR_ADOPTION_CLAIM'
    current['pure_real_tick_gate'] = completion['pure_real_tick_gate']
    put(path, current)
assets = list(OUT.glob('*')) + list((ROOT / 'tools/wave33_continuation').glob('*.py')) + [qa, devlog, knowledge, seed]
put(OUT / 'artifact_manifest.json', {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(assets) if p.is_file() and p.name != 'artifact_manifest.json'})
print(__import__('json').dumps(completion))
