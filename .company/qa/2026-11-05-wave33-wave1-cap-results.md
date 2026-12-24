# Wave33 v2.03 ①TP短縮のみ：完了結果QA

判定：**FAIL_CONTROL_ECONOMIC_REPRODUCTION / 記述的会計完了 / 正式採用保留**。

[固定PLAN](../../reports/optimization/wave33_w1_cap_2025/PLAN.md)、[結果](../../reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/analysis/README.md)、[完了監査](../../reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/analysis/completion_audit.json)。

- 2条件とも2025年末まで完走。全期間M1/M5のSHAは基準へ一致し、両群347positionの全数量が決済済み。cap46・RR54等の起動時検査成功。
- 対照の旧RR1経済的再現はFAIL。全694dealの時刻・価格・理由は同じだが、17行でswap/数量/利益/commissionが異なる。−9.93ドルの差はswap−10.82、価格利益+0.71、commission+0.18。
- 通常collectorはこの事前ゲートで停止した。合格へ変更せず、39資料をSHA付きで隔離し、statusはVALIDATION_BLOCKED_CONTROL_PARITYを維持。
- [独立会計](../../reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/analysis/independent_accounting.json)：7,648照合、計算エラー0。native全dealと元positionの費用後cash・R・数量を一致させた。
- [実装/対照監査](../../reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/analysis/integrity_audit.json)：13,221照合、実装エラー0・対照失敗1。旧211資産、凍結72ファイル、隔離39ファイルのSHA一致。
- ONは190件で短縮。既知①・buffer・元SL不変、1Rを超える延長なし、347件のbroker TP確認を照合。close時の同時Bid/Askは保存されず、正確なquote/tick順は再証明できない。26成行決済要求は全て休場拒否で、受理済みとは扱わない。
- 記録値はOFF−682.76ドル／−12.2983R、ON−47.58ドル／+0.7023R。ONも年間cash赤字・金額PF0.992686。33負け→勝ち、勝ち→負け0、入口・元SL同じ347件、数量259件変化。Rとcashは異なるrisk重みで区別。
- daytradeの未引用セミコロンは各347行のreason欄だけメモリ内復元し、EXIT/rawへ全件照合。元CSVは変更せず、比較図を表示確認した。

swapの契約仕様を直接記録できておらず、変更の正確な原因は未証明。既検討2025年・生成/不整合tick等の限定を維持する。通常EAへの反映・追加起動・最適化・再コンパイルは行わない。費用契約の記録・固定方法を確立するまでは、戦略パラメータ調整より検証環境の再現性を先に扱う。
