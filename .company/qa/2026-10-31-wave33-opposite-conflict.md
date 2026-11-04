# Wave33 v2.00 確定逆①競合 QA

目的は[未検証の一要因](../../knowledge/experiments/2026-10-30-wave33-opposite-conflict-proposal.md)を実装し、OFF/ONで確認可能にすること。利益改善の採用決定ではない。

- [仕様](../../docs/validation/wave33-opposite-conflict-v200.md)：同一銘柄/TF、双方①確定・有効・未発注。両方向下位足更新後/発注前の一括判定。
- [独立レビュー](../../reports/qa/w33_opposite_conflict_20261031/independent_review.md)：旧版との関数比較、失効SIGNAL遮断、MergeExecution、発注履歴保護。
- [静的QA](../../reports/qa/w33_opposite_conflict_20261031/static_checks.json)と[凍結物](../../reports/qa/w33_opposite_conflict_20261031/deployment.json)。原本と別版を分け、旧資産のハッシュを照合。
- [EAコンパイル](../../reports/qa/w33_opposite_conflict_20261031/build/ea_compile.log)、[76項目スクリプトのコンパイル](../../reports/qa/w33_opposite_conflict_20261031/build/policy_tests_compile.log)。各0 errors/0 warnings。native実行成功とは区別する。
- [年間比較](../../reports/backtest/runs/wave33_opposite_conflict_2025/PLAN.md)：固定1R/元SL/24h。native完了・品質・取引帰属・採否はユーザー再開後。

共有Engine、v1.99、旧preset、既存結果は変更しない。連敗数だけで採用せず、除いた負け・失った勝ち・双方取消後の新規入口・費用後R/DDを併せて確認する。
