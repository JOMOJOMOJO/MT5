# Wave33 v2.02：固定347入口の1R対①手前TP診断

ユーザーが2026-11-02に検証を指定し、11-04に継続を指定した。[仮説](../../knowledge/experiments/2026-11-02-wave33-adaptive-wave1-tp-proposal.md)の固定一比較を実施する。元EA/設定を変更せず、専用`Wave33Wave1TargetDiagnostic`を使う。

## 比較する目標

- RR1：実約定の元入口と元SLの幅から全数量1Rを、利益側tickへ丸める。
- W1：元SIGNALで固定された①終点から、max（既存追加余裕10points、元ORDER時spread、1tick）だけ内側に置く。LONGは高値より下、SHORTは安値より上へtick丸めする。
- 同じ347件の入口時刻/価格・初期SL・数量・初期金額リスク・24hを共通にする。W1目標は保有中の後の波で引き直さない。低RRの除外・最小RR閾値・部分利確等を追加しない。

元SIGNAL/ORDER/FILLの①終点と記録spreadが347件すべて一致し、peak-known<=signal-known<=entryを確認した。元ORDERのspreadを入力へ凍結する。[入力記録](../../reports/qa/w33_w1_target_20261102/cohort_metadata.json)。

## 動作と記録

1回のModel4・2025年・XAUUSD+のtick列を、RR1/W1の両observerへ同じ順番で渡す。注文を送らないためnative帳票の取引件数は0。対応する347件の観測決済を専用CSVへ記録する。

入口millisecond以後の最初の有効quoteから、LONG Bid/SHORT AskでSL、TP、24hの順に先着判定する。同一millisecond内の元約定との前後順は未確認。24hの終了は最初の観測可能quoteであり、その時刻のbroker約定を保証しない。

配置不能は`NOT_PLACEABLE_TARGET`、未開始/未決着は打切り行として全件分母へ残す。勝手な除外・1Rへのfallbackはしない。今回入力の事前形状確認では、延長156件/短縮190件/同じ1件、配置不能0件。分類はW1目標とtick丸め済み1R目標を比較する。

各出力は62列で、元時刻/SL/数量、①known、buffer、両目標、実現RR、延長/短縮群、観測quoteの決済、元nativeとの残差、費用proxy・打切り等を持つ。summaryで全347件の開始・決着・打切り・配置不能を照合する。

## 成績の意味

価格差は`OrderCalcProfit`で計算し、金額Rは元の初期リスク金額で割る。記録済みcommission/swap/feeを加えた値は歴史的費用proxy。出口変更後のswap/feeを再推定しておらず、brokerの実純損益と混同しない。

前回の同じ347入口では、RR1観測343件が元native出口と一致し、休場明け付近の4件に合計−0.75938Rの残差があった。今回の基準RR1が前回observerと一致するかを確認し、4件の制約も継承する。改善が見えても、この診断だけで実運用へ採用しない。後続候補/複利数量まで変化する通常EAのnative比較は別の段階となる。

2025年は既検討で新OOSではない。凍結したHCC/TKC・terminal/metatester・PRE-v2.00銘柄DBのSHAを前回と照合する。生成/不整合の既知制約は維持する。保護期間2026年は開かない。

## 実行管理

[実行PLAN](../../reports/backtest/runs/wave33_w1_target_2025/PLAN.md)、[ビルドQA](../../reports/qa/w33_w1_target_20261102/deployment.json)。専用runtimeとport39780を使い、通常EA・ライブ発注・DLL・remote/cloudをOFFにする。標準backtestスクリプトは監視待機を行うため、ユーザーの停止指示に合わせて専用Hidden launcherで起動する。

OnInitで既存RR54＋W1方針59の113項目を検査し、失敗時は起動を拒否する。コンパイルとnative実行成功は別に記録する。起動時点でCodexは停止し、ユーザーの終了連絡後だけ回収・集計する。
