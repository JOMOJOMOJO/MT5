# Wave33 v2.01 RR2条件・最適化 QA

判定：**BUILD_STATIC_PASS / NATIVE_PENDING**。利益改善・native自己テスト完了ではない。

[仕様](../../docs/validation/wave33-reward-ratio-v201.md)、[実行PLAN](../../reports/optimization/wave33_rr_2025/PLAN.md)、[QAデプロイ](../../reports/qa/w33_rr_20261031/deployment.json)、[独立レビュー](../../reports/qa/w33_rr_20261031/independent_review.md)。

- `InpRewardR`をPlan・発注直前・加重平均約定後の全ルートで反映。元SLを変更しない。
- RR54項目＋観測helper46項目を起動時に実行する構成。EA/スクリプトのコンパイル各0 errors/0 warnings。native結果は未確認。
- 元Gold実測694点のRR1丸め比較で差0。ただしnative取引全体の一致証明ではない。
- 既存資産130件を保護し、新EA・adapter・helper・診断・presetへ分離。Engine/取消ルールは変更しない。
- `Optimization=1`、RR1.0/1.2だけ、80入力、remote/cloud OFF。risk量その他のパラメータを同時探索しない。
- 固定347入口の観測は非介入。時刻一致でも同一ms内順序は未確定。出口変更時の費用proxyとnative原約定を区別する。
- 起動後は停止、終了連絡後だけ両passと全期間・費用・取引帰属を確認する。
