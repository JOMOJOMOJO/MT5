# Wave33 H1チャネル内外：別年固定確認QA

Status: OFFLINE_REPLAY_ACCOUNTING_PASS_WITH_DATA_LIMITATIONS / DO_NOT_PROMOTE_INSIDE_FILTER.

[結果と再現手順](../../reports/backtest/analysis/wave33_htf_channel_validation_20261028/README.md)。前回2025年100件で見えたH1内外の差を、定義を固定して2020/2023/2024の旧版1,027件で確認した。元EA、設定、既存Core、元ログは変更していない。MT5/EA/テスターを起動していない。

## 検算

- [replay_audit.json](../../reports/backtest/analysis/wave33_htf_channel_validation_20261028/replay_audit.json)：1,027件・5,441線。source close/known、線・元点knownは注文時刻以下、違反0。原ソースSHA前後一致。2023→2024は連続履歴。
- [独立照合](../../reports/backtest/analysis/wave33_htf_channel_validation_20261028/audit.json)：30件をraw M1から別方式で再構成、全線・分類一致、最大価格差4.55e-13。未来prefix不変。28実損益群・4年除外帰属・112barrier群・2,254primaryラベル・80クロス表群を別計算で一致確認。
- [4件の個別監査](../../reports/backtest/analysis/wave33_htf_channel_validation_20261028/current_1r_cost_losses.json)：現行2025年の1R到達後小幅損失。半分利確＋残り元SL、1.5R段階未到達、SL変更なし。12約定・36管理履歴・16実行イベントから合計価格−1.04USD＋commission−4.92USD＝−5.96USDを確認。
- 比較図を生成して開き、発見群と別年、実損益と1R/2R可能範囲を区別していることを確認。近い上下限の文字が重ならないよう左右に分けた。

## 判断と制約

内側除外後の平均R変化は2020＋0.0483、2023−0.0174、2024−0.0266。全3年で平均改善、という作業開始時の固定判断を満たさず不採用。除外で合計損失は小さくなるが、残り平均は全3年で負。未取得を追加除外して救済することも行わない。

旧v1.80と現行v1.92の出口・受入約定群が異なる。過去年は既使用データで未使用OOSではない。2020生成ティック、2023/24の当時EX5とtick品質未確認、完全H1再構成とネイティブ短縮足の差、秒約定、sourceclock未確認を明示。固定経路の識別上下限を信頼区間と呼ばず、Ask近似・費用未モデルを保持する。

このQAのPASSはコード・会計・時刻の再現性であり、収益性・現行EA改善・live準備のPASSではない。
