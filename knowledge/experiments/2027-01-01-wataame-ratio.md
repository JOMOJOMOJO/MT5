# 実験台帳 W33-R22-A　等値の誤縮小を検出できるか

041ab4a2 から独立。[計画](../../reports/qa/w33_wataame_ratio_22/PLAN.md)・[固定入力](../../reports/qa/w33_wataame_ratio_22/inputs.sha256)。売買判断の算術検査に限定。現在の基準は最終気配のspread/初期SL幅が3.05%を超えるときだけ予算0.5倍。

- [v2.04](../../reports/optimization/wave33_relative_cost_risk_2024h2_2025/PLAN.md)と[固定比較](2026-11-06-wave33-relative-cost-risk-results.md)を参照。純粋試験では整数304/305/306を関数に直接渡す。丸め済みSLと2価格の減算からの境界は未検証。
- [R08](../../reports/backtest/analysis/wave33_wataame_lanes_08/README.md)で既知の最低lot差は予算が必要額をまたいだ事例。今回の仮説で説明しない。既存のRや成績の再集計なし。
- 状態は事前固定。境界反例がなければ棄却。分類を正す範囲だけを許し、他の正常差が出ればFAIL。実機の採用は保留。

## 初回結果

61cc4855 で固定し、db6768f9 で価格差による反例を再現。c4d0d43f [初回FAIL](../../reports/qa/w33_wataame_ratio_22/first.json)。248例のうち同一SL193例は現行誤半減36、候補差0、正しい157例に変更なし。OFF4と適用外50は一致。残りの格子1例は売り8桁で元SLが1点異なる。[演算の切り分け](../../reports/qa/w33_wataame_ratio_22/README.md)後も初回判定を維持。数量の刻み境界は独立所見。入力や旧QAを変更せず、実装採用はBLOCK。[引継ぎ](../../docs/devlog/2027-01-01-wataame-ratio.md)参照。
