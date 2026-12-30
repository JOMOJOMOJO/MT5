# 実験台帳 W33-R17-A

[事前登録](../../reports/qa/w33_wataame_aggregation_17/PLAN.md)の判定を維持する。親は[06受理時計](2026-12-30-wataame-entry-clock.md)。[R16-A](2026-12-30-wataame-readiness.md)は棄却済みで再試験しない。旧版の[2020年v1.80](../../reports/backtest/runs/wave33_v180_2020/analysis/integrity/README.md)と[v1.85](../../reports/backtest/runs/wave33_v185_2020/FINAL_REVIEW.md)のM15×M5は87件と82件。今回の検査は時間足の選定を行わない。

問いは既存受理足の完全枠で集約経路によらず整数価格と時刻が再現するか。競合説明は部分枠、受理の遅れ、生成履歴の差。事前時点で結果未確認。価格差・時刻矛盾・未来混入は停止。ネイティブM15や来歴が不明なまま全期間へ一般化しない。

## 固定後の記録

- 97eafb82 で対象と停止条件、6db335b2 で集約を封印。c220b086 の[初回結果](../../reports/qa/w33_wataame_aggregation_17/README.md)は完全5分211,601枠、完全15分70,021枠で価格と秒差0。完全枠の技術PASS、来歴不明を含む全期間BLOCK、独立のネイティブM15照合BLOCK。
- [v2.11](../../mql/Experts/Wave33MaturityOneR.mq5)はM5×M1に固定。[Aの480秒とH1の受理M1依存](../../mql/Include/Wave33Visual/MaturityFilter.mqh)も維持。上位96本の名目時間はM5で8時間、M15で24時間に相当し、同じ入力値でも時間制約が変わる。いずれも今回は変更していない。
- 次の判断には同一入力由来の独立したネイティブM15受理列と空白・部分枠の来歴証拠が必要。現在の資料から時間足選定に進まない。
