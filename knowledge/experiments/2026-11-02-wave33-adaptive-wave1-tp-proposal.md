# Wave33：①終点の手前へTPをそろえる仮説

状態：**PROPOSAL / ENTRY_GEOMETRY_ONLY / NOT_TESTED**。ユーザーの「状況に応じてRRを変える」「①より手前なら延長、①より先なら近づける」という相談に対する整理。EA/設定変更・バックテスト起動なし。

## ルールの意味

LONGは発注時に既知の①高値−価格余裕、SHORTは①安値＋価格余裕へ全数量TPを置く。RRは、その固定TPまでの距離/実約定から元SLまでの幅で結果的に決まる。①とbufferを入口時点で固定し、後のチャートで都合よく①やTPを引き直さない。約定ずれ後も元SLは保持し、固定した価格目標と実現RRを記録する。

既存`Wave1Target.mqh`は延長のみで、元TPが①以上なら短縮しない。今回案は短縮も含む新ルールであり、旧入力をONにするだけでは実現しない。以前の部分利確＋建値移動の結果を、今回の全量①TPの成績とは扱わない。

## 勝敗を使わない形状確認

[位置関係の記録](../../reports/backtest/analysis/wave33_adaptive_w1_tp_20261102/geometry_summary.json)、[全347件](../../reports/backtest/analysis/wave33_adaptive_w1_tp_20261102/entry_geometry.csv)。元はv2.01のRR1実約定347件で、①は元SIGNALで固定された値、入口/SLは実約定の参照。勝敗ラベルを条件選択に使っていない。

既存buffer定義max（追加余裕10points、記録された注文spread、1tick）と①内側のtick丸めで、1Rより延長156件、短縮190件、同じ1件。0.5R未満70件、2R超54件。中央値0.9212R、範囲0.2138〜7.4160R。全件で利益側のTPを置ける。費用・quote経路による新しい勝率/利益は未計算。

この分布から「①へそろえれば改善」とは結論できない。0.5R/−1Rの二値例なら費用前でも勝率66.7%超が必要。TPを近づけても初期SL・数量が同じなら損切り金額は減らない。損失額を減らすロット/SL変更は別要因にする。

## 次の固定比較案

同じ347入口・元SL・数量・24hを固定し、「全数量固定1R」と「全数量①手前TP」の価格経路を比較する。最初は低RRの新規除外・分割・建値・追従・buffer最適化を混ぜない。入口既知の①余地で延長群/短縮群を分け、失う勝ち・救う負け・費用・打切りを全347分母で示す。配置不能が出た場合は明示し、勝手な除外や1R fallbackを入れない。

前回の固定cohortでは4件の休場明けquoteとnative約定残差があり、quote存在を約定可能性の保証にしない。同じ制約を残した診断と、保有で後続入口/数量も変わるnative全体比較を別にする。現2025年は既検討で新OOSではない。①TPの有効性や最小RR閾値は未確認。

一般的な前高安を支持抵抗の参考にする考え方は[CME](https://www.cmegroup.com/education/courses/technical-analysis/support-and-resistance)、SLと数量によるリスク管理は[CME](https://www.cmegroup.com/education/courses/trade-and-risk-management/proper-position-size)を参照。今回のEAや目標式の優位性をこれらの教材が証明したとは扱わない。
