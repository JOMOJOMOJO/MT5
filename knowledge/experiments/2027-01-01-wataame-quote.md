# 実験台帳 W33-R24-A　判断気配と要求の対応

1b9892f6 からの[事前登録](../../reports/qa/w33_wataame_quote_24/PLAN.md)。価格を動かして閾値をまたぐ64試験は採用しない。問いは、旧記録の共通項目が同一でも別の観測事実を区別できるか。追加の識別がなければ終了。

- [固定1R](../../docs/devlog/2026-12-06-wave33-apex-fixed-1r.md)の18例は境界・再取得・約定ずれ。[R06](../../reports/qa/w33_wataame_entry_06/README.md)の524件は価格と記録秒が一致。中間の気配更新は不明。[R22](2027-01-01-wataame-ratio.md)は同一気配の比率精度。
- [R07](../../reports/qa/w33_wataame_observer_07/README.md)のtick・poll・受理順は足処理の証拠。[R18](../../reports/qa/w33_wataame_evidence_18/README.md)は環境証拠、[R21](../../reports/qa/w33_wataame_gap_21/README.md)は履歴窓と版の対応。今回の要求入力と気配世代を結ぶ検査はこれらにない。
- [条件3](../../reports/backtest/runs/wave33_wataame_h1_01/README.md)の設定と保存列、現在のソースを参照。過去結果の再計数はしない。待機版は現行で無効。実機と採用は保留。
