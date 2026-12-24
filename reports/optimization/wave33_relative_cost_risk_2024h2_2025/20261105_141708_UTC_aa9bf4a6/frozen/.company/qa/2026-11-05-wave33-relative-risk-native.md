# Wave33 v2.04 条件付きrisk縮小・起動前QA

状態：**BUILD_PASS / STATIC_PENDING / NATIVE_PENDING / NOT_ADOPTED**。最新の静的凍結判定は[deployment.json](../../reports/qa/w33_relative_risk_20261105/deployment.json)を正とする。

[PLAN](../../reports/optimization/wave33_relative_cost_risk_2024h2_2025/PLAN.md)、[仕様](../../docs/validation/wave33-relative-cost-risk-v204.md)。

- 84入力のうちbool risk縮小だけを変更。capは両群ON。境界3.05%・倍率0.5を固定し、SLTP/入口/24hを維持する。
- budgetを先に縮小し、元のlot切り下げを維持。最小lotへ切り上げない。元SL・quote・spread・raw/final lot・risk予算・actual filled riskをsidecarへ記録。
- 旧221資産をSHA保護。完成版は親の自己レビュー・コンパイル・静的検査で確認し、エージェント使用上限後の独立最終レビューは未実施と明記する。
- EAと検査scriptの元compileログを保存。risk48/cap46/RR54のnative検査は起動後に別確認する。
- swap等の観測payloadを初期guardで共通化し、途中driftをstickyで検出。全費用を強制固定できたとは呼ばず、actual commissionも終了後の別ゲート。
- 2期間4pass完走後に費用契約共通/不変・flat fee profile・同じbar stream・数量/SLTPの整合を先に照合する。以前の対照再現FAILは解除しない。

起動後はユーザーの終了連絡まで停止する。追加最適化・通常EAへの反映はこの準備に含めない。
