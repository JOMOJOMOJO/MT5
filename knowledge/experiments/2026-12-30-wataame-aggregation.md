# 実験台帳 W33-R17-A

[事前登録](../../reports/qa/w33_wataame_aggregation_17/PLAN.md)の判定を維持する。親は[06受理時計](2026-12-30-wataame-entry-clock.md)。[R16-A](2026-12-30-wataame-readiness.md)は棄却済みで再試験しない。旧版の[2020年v1.80](../../reports/backtest/runs/wave33_v180_2020/analysis/integrity/README.md)と[v1.85](../../reports/backtest/runs/wave33_v185_2020/FINAL_REVIEW.md)のM15×M5は87件と82件。今回の検査は時間足の選定を行わない。

問いは既存受理足の完全枠で集約経路によらず整数価格と時刻が再現するか。競合説明は部分枠、受理の遅れ、生成履歴の差。事前時点で結果未確認。価格差・時刻矛盾・未来混入は停止。ネイティブM15や来歴が不明なまま全期間へ一般化しない。
