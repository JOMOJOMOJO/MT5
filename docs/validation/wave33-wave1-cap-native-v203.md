# Wave33 v2.03：1R上限・①手前TP

[固定PLAN](../../reports/optimization/wave33_w1_cap_2025/PLAN.md)、[仮説](../../knowledge/experiments/2026-11-04-wave33-wave1-cap-native-plan.md)。元v2.01は保持し、専用EAとexecution includeを新設する。通常利用へ採用した版ではない。

## 目標の定義

入力 `InpCapTPAtWave1` がfalseなら元の固定1R計算をそのまま使う。trueなら、発注時に既知の①終点から既存bufferだけ内側の価格を固定する。bufferはmax（追加10points、注文quoteのspread、1tick）、LONGは下へfloor、SHORTは上へceilのtick丸め。

注文時のTPは、LONGでmin（1R TP、固定①手前）、SHORTでmax（1R TP、固定①手前）。目標が利益側へ置けない・①が未確定/未既知などの場合は、理由付きの未発注として残し、1Rへ黙って戻さない。SLと数量計算を変更しない。

Planと発注直前で同じ方針を使い、発注直前quoteのspreadで凍結した①目標を保持する。約定後は実際の加重平均fillから元SLまでの1Rのみを再計算し、固定①目標との近い方を選ぶ。後のspreadや①で凍結価格を再計算しない。broker確認済みTPを記録し、request成功だけで確認済みとはしない。

slippageで①目標がfillの損失側へ入る場合も既約定の取消扱いや遠い1Rへのfallbackをしない。固定価格へ実行可能quoteが達した場合は従来の成行決済要求経路を使い、未到達なら固定目標のTP変更・確認・保留理由を残す。元SLは保持する。brokerの最小距離・freeze等の拒否も記録する。

## 固定する項目

RR1、全量決済、部分利確OFF、SL追従OFF、逆①利益決済OFF、①TP延長OFF、週末前決済OFF、保有24h。他の基準入力はv2.01 RR1presetへ一致させる。固定cohort観測器はOFFで、将来の元入口を読み込まない。候補発見とnative注文が後続入口・複利数量を自然に決める。

新しい `Wave1Cap.mqh` は凍結価格とcap選択を純粋関数へ分離する。`Wave1CapTests.mqh` は両方向、余裕、tick丸め、OFFの値保持、延長禁止、加重平均fill変更、fill通過、無効入力を検査する。EAのOnInitで元RR検査と追加検査を実行し、失敗時は起動拒否。コンパイル成功とnative実行成功は別に記録する。

## 証跡と実行

共有ledgerのスキーマを変更せず、`*_wave1_cap.csv` に①の位置/既知時刻・凍結価格・注文spread・元SL・基準TP・選択TP・brokerTP・fill通過・risk金額・数量・positionを追記する。OFFもORDER_OFFを残す。

MT5でcap boolのfalse/trueだけを2pass比較する。2025年・XAUUSD+・M5→M1・Model4は前回と同じ。既検討年を新OOSへ言い換えず、2026保護期間を開かない。純粋リアルtickや実運用利益の保証はしない。

起動前に依存include全体・新EX5・検査script・preset・元ビルドログ・QA・runnerを新batchへ凍結しSHA照合する。[準備QA](../../.company/qa/2026-11-04-wave33-wave1-cap-native.md)。旧211資産のSHAも比較する。起動はHiddenで最後の操作とし、ユーザー再開まで監視・回収・分析をしない。

終了後、OFFの前回347実約定再現を先に照合し、ON/OFFの実deal費用後cash・R・勝敗入替・後続新規/消失入口・broker制約・打切りを全数比較する。前回quote経路の短縮群を組み合わせた参考値を今回native結果に混ぜない。
