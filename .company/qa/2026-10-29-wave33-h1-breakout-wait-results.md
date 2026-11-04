# Wave33 H1突破待ち v1.98：年間比較の終了QA

事前QAは[凍結時の記録](2026-10-29-wave33-h1-breakout-wait.md)として保持。本記録はユーザー再開後の回収・分析結果であり、事前deploymentを上書きしない。

- 証拠：[主報告](../../reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf/analysis/README.md)、[独立会計](../../reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf/analysis/independent_accounting.json)、[integrity](../../reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf/analysis/integrity_audit.json)。
- 工学・会計：PASS_WITH_DATA_LIMITATIONS。両腕native正常終了、各63ポリシーテスト成功、697ポジション独立照合、40収集・65凍結・8runtimeハッシュ一致。integrity5,445チェック差異0。
- 全数量約定基準1R TP・元SL・部分決済なしを確認。28待機→13解除/15取消、nearest選択716件を照合。known_atを保持したM1/M5とH1/H4スナップショットが両腕一致。
- 純R OFF -15.53095 → ON -16.19786。356→341件、勝率48.88→48.68%、最大連敗8→7、有効証拠金DD29.02→31.88%。**DO_NOT_PROMOTE_H1_WAIT**。
- 見送り15件は元条件で全敗（+15.52667R）、遅延13件は12勝1敗→4勝9敗（-16.19338R）。相殺後-0.66691R。同入口328件の費用・丸め差を別計上。金額+6.25 USDだけで改善と判断しない。
- 厳密24h以内はFAIL：両腕2件が週末休場により49.17h。期限後最初の執行可能時点という実装仕様には合う。休場前執行の変更・再実行は行わない。
- 純粋real-tick証明は未達：14不整合分足・1466tick価格警告、6代替生成分。Ask/tick経路・4pivotの前後窓不足も限定事項として記載。
- 待機CSV13行の未引用区切り文字は読取側で決定的復元、行スキップ0、原本変更なし。
- 2025単一既検討年、OOS/多銘柄/live昇格なし。週クラスタ区間はゼロを含む。方向・月・閾値の事後救済なし。標準EA変更なし、新規EA実行なし。

このサイクルのplateau判断：抵抗待機による負け回避だけでは目的を満たさず、元SL固定の遅延入口で勝ちを失った。別の入口/出口仮説を立てるまで、この組み合わせは凍結して不採用とする。
