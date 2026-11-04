# Wave33 v2.01 RR入力と固定2条件のMT5最適化

ユーザーの「実施して」「RRをパラメータにすればMT5で最適化できるか」を受けた別版。旧v2.00と過去結果は保持する。

## 注文のRR

`InpRewardR`は有限の正数で指定する全数量TPの利益幅/初期SL幅。1Rは実際の加重平均約定値から不変の初期SLまでの価格幅で、数量計算の元リスク金額と記録上の分母も勝手に変更しない。

元版はPlanで入力RRを使う一方、発注直前と約定後に1Rへ戻す実験用処理があった。新しい`RewardRatioExecution.mqh`と共通`W33RewardTarget`で、Plan・発注直前・約定後のすべてが同じ入力RRを使用する。ティック単位へ利益側に丸め、broker確認後にTPを確定扱いとする。初期SLが違っていれば上書きせず記録。約定ずれ後に目標へ到達済みなら、確認済みの従来ルートで成行決済を要求する。

部分利確、建値移動、SL追従、①へのTP延長、逆①後利益決済、週末前決済は今回OFF。既存の入口・逆①競合取消・初期SL生成は維持する。保有は初回約定から24h、休場時は最初の実行可能気配へ延びる既存仕様を固定する。

## 今回の最適化

[固定PLAN](../../reports/optimization/wave33_rr_2025/PLAN.md)で、`InpRewardR=1.0 / 1.2`の2値だけを全探索する。最適RRが判明したという意味でなく、事前指定した2条件の比較をMT5の最適化器で実行する。`Optimization=1`、`OptimizationCriterion=0`、`ForwardMode=0`。評価指標のBalanceは表示上の順位で、採用判定そのものではない。

2025年・XAUUSD+・M5→M1・Model4。2025年は既検討で新OOSではない。2026保護期間は使わない。risk1%等は前回比較の固定値であり、実運用の推奨ではない。他パラメータやrisk量を同時に最適化しない。より多い探索を実施する場合は別の事前範囲と別期間確認を定義する。

[MT5公式](https://www.metatrader5.com/en/terminal/help/algotrading/strategy_optimization)の通り、inputのStart/Step/Stopで範囲を指定できる。今回のSETではRRだけが`1.0||1.0||0.2||1.2||Y`、他は固定。[CLI公式](https://www.metatrader5.com/en/terminal/help/start_advanced/start)でOptimization1、Criterion0、XML出力を確認した。標準`scripts/optimize.ps1`は待機・監視を伴うため、ユーザーの起動後停止指示に合わせ、専用prepare/Hidden launchを使う。リモート/クラウドはOFF。

## 同じ347入口の診断

`InpFixedEntryRRAudit`は追加の観測専用。通常利用の標準はfalse。trueではFILE_COMMONの凍結347件CSVが必要で、その元銘柄XAUUSD+だけを許容する。読み込んだ将来の元取引時刻/価格は通常Engineの判断へ渡さない。

各条件で同じ入口時刻・価格・初期SL・数量・リスク金額を固定し、LONGはBid、SHORTはAskの観測tickでTP/SL/24h先着を記録する。元TP後も監視を継続するため、入口固定の出口診断と、保有期間で後続入口も変わる通常EAのnative成績を別に比較できる。未開始・未決着も打切り行に残す。

元の約定millisecond以後の最初のtickで開始し、遅延を記録する。同じmillisecond内のtickと元約定の前後関係は不明。遅延0でも完全な元約定経路の再現とは呼ばない。1R観測結果と元native出口の時刻・価格・損益の残差を保存する。

観測quoteはbrokerの約定価格を保証しない。`OrderCalcProfit`の価格差と既知の元手数料/fee/swapによる値は`net_cost_proxy`。出口が変わる場合のswap/feeは再推定せず`CHANGED_EXIT_COSTS_UNVERIFIED`と明記し、厳密なnative純利益とは分ける。実EA2passの原約定台帳側で実際の費用後Rを評価する。

## QAと完了ゲート

54項目のRR純粋テストと46項目の観測helperテストをOnInitで実行し、失敗時は拒否。コンパイル成功とnative実行成功を区別する。観測CSV取込/同時millisecond/broker約定残差などをすべて純粋テストで証明したとは扱わない。

終了後に2passの実RR、全期間の同一M1/M5、1Rの旧347件再現、約定後TPが要求RRになっているか、原約定の費用/数量/DD/連敗、残存/失う勝ち/新規入口、固定347件の到達・打切り・費用不明を照合する。起動後はユーザーの終了連絡までポーリング・収集・解析をしない。
