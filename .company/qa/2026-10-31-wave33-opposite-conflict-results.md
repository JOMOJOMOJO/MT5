# Wave33 v2.00 年間OFF/ON結果

判定：**COMPLETE_PASS_WITH_DATA_LIMITATIONS / NOT_PROMOTED**。

[固定計画](../../reports/backtest/runs/wave33_opposite_conflict_2025/PLAN.md)、[年次結果](../../reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4/analysis/README.md)、[完了監査](../../reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4/analysis/completion_audit.json)。

- 双方native76項目失敗0。データ/実装の独立照合2,340,734判定、エラー0。原約定会計各側16項目と旧OFF再現6項目がPASS。
- OFF356件・−15.5309R、ON347件・−12.0364R。改善+3.4946R／+$119.10。ただし両方赤字、最大8連敗は同じ。
- 競合14組28候補の取消。従来7敗4勝を除き、新規1勝1敗。残存345件の入口・元SL・出口は同一。候補IDの直列番号に依存せず元点/確定構造で対応した。
- 旧OFFは個別入口・出口・数量・現金/Rまで再現。初期契約値、M1/M5バーは両側・旧OFFで一致。既存119資産のSHAも不変。
- 生成6分、不整合14分/1,466ticksがあり純粋なリアルティック認定なし。双方2件の約49.17h保有は休場中24h決済の既存例外。未決済・末尾強制決済なし。
- active/private stickyはCSVに直接なく、凍結sourceとraw prefixで確認。SIGNAL生成後遮断は年内0件で、年間native実行証明はない。

機能を保持し、標準の収益改善策としては保留。この比較の閾値や月を救済しない。追加のEA/設定変更・起動は行わず、実装品質と収益性を分けて閉じる。
