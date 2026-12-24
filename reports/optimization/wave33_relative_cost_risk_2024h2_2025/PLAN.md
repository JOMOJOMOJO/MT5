# Wave33 v2.04：入口の相対spread負担によるrisk半減・固定比較

状態：**PREPARING / NOT_ADOPTED**。ユーザーの「検証してみて」「続けて」に基づく。[元仮説](../../../knowledge/experiments/2026-11-05-wave33-relative-cost-risk-hypothesis.md)と[記述的診断](../../backtest/analysis/wave33_cap_followup_20261105/README.md)から選んだ、結果確認後の一候補。最適境界・倍率の探索はしない。

## 一つだけ変更すること

別版 `Wave33RelativeCostRiskVerifier` v2.04を使用。両群とも①手前へのTP短縮ON・基準1R・全量決済・元SL固定・24hを維持し、入口条件・逆①競合処理・部分利確OFF・SL追従OFF等はv2.03 cap ONへそろえる。

- OFF：従来の口座equity×固定risk率で数量を求める。
- ON：最終発注直前quoteの `spread_points / originalSL_risk_points > 0.0305` の時だけ、通常risk予算を0.5倍にする。それ以外は同じ予算。
- 境界3.05%と倍率0.5は実行前に固定。3.05%は元2025の87件の高比率群と同じ所属になることを確認したが、採用済みの最良値ではない。複合filter・他閾値の追加探索をしない。
- budgetを縮めてから従来のlot刻みで切り下げる。最小lot未満は理由付き見送りとし、最小lotへ切り上げたり、元riskへ戻したりしない。SLとTPの価格を変更しない。

## 固定した2期間

1. 2025.01.01〜2026.01.01：既検討年で実装・帳簿上再加重との違いを確認。
2. 2024.07.01〜2025.01.01：境界を変更せず別期間で確認。2024年は別研究で見ているため未検討OOSとは呼ばない。

XAUUSD+・M5→M1・Model4・5000USD・lev100・比較用risk1%を共通とする。1%は過去比較の再現値で運用推奨ではない。2026保護期間は開かない。2024年1〜5月のtick cacheがないため全2024年を選ばず、7〜12月の保存済みTKCを用いる。cacheの存在だけで完全tick coverageや純粋real-tickを認定しない。2024年6月は暖機用候補でcoverage未確認。

各期間に一つの専用runtimeを用意し、MT5 Optimization=1のbool OFF/ON 2passだけを実行する（2期間で計4pass）。remote/cloudはOFF、ForwardMode0、Balanceの表示順位を採用条件にしない。

## 費用契約の新しい比較ゲート

前回の[対照再現FAIL](../wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/analysis/README.md)は保持する。新しく記録する費用条件を共通にする前向きの比較であって、旧結果を後から合格に変更しない。

v2.04はswap mode/long/short/3days/曜日倍率、tick/contract/lot/currency/session等をINIT・発注前・deal・終了時に保存する。同じ期間の2passは元run prefixを使うFILE_COMMONの排他的初期guardで同じpayloadを要求し、違えば初期化を拒否する。Sleepを使わずOS時計で最大250msに限定する。途中の契約変化はstickyに記録し、新規入口を止めて比較を不成立にする。保有positionのSLTPや数量は変更しない。

これはnative brokerの過去swap仕様を強制上書きする仕組みではない。**同じ観測契約で比較できたかを確認し、不一致を拒否する仕組み**。account-levelのcommission tierはSymbolInfoで取得できないので、実dealを使い、この実験で先に仮定するflat profile（USD6/entry lot、exit commission0、fee0、cent丸め以内）への一致も検査する。外れる場合は費用比較を保留し、一般に非線形手数料が誤りだとは扱わない。

## 起動前保存と停止

元EA・Include・presetと過去結果を保持し、新source・純粋helper検査・元compileログ・依存include全体・新preset・PLAN・runner・QAを新batchへ凍結する。2025 cache/binaryとPRE-v2.00銘柄DBのSHAを維持し、2024 cacheはコピー前後で全SHA照合。元221資産のSHA不変も確認する。

標準optimize.ps1は同期監視するため、専用launcherが2期間のterminalをHiddenで起動し、PIDと状態を書いて直ちに戻る。**起動は最後の操作。ユーザーの再開までポーリング・回収・解析・追加起動をしない。**

## 終了後の判定

全4passの完走・期間内の同じM1/M5 stream・helper成功・費用fingerprint共通/不変・実fee profileを先に確認。失敗したら数字を参考扱いに隔離し、閾値変更で救済しない。

主指標はnative全dealの費用後cashとequity/closed DD。win/loss、勝率、取引数、cashflow、実risk予算・lot丸め・最小lot見送り・新規/消失入口・元33救済勝ちの保持を帰属する。数量配分の比較では、各取引自身のriskで割ったR合計が同じでもcash/DDは変わり得るので、R差プラスを必須にしない。

2025だけの改善では採用しない。別期間でのcash改善と不調/DDの悪化・勝ちの欠落を確認し、次の固定検証へ進む研究価値を判断する。どちらの結果でも通常EAへ自動反映しない。
