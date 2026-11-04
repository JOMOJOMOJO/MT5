# v2.00 年間OFF/ON 独立整合性監査

判定：**PASS_WITH_DATA_LIMITATIONS**。2,340,734判定、0エラー。EAやテスターの起動、元証跡の修正は行っていない。

凍結物79件と収集物40件を再ハッシュ。78入力の差はInpSkipBothConfirmedOppositeのみ。M1/M5の観測CSVは両アームと旧OFFでbyte一致。初期契約/ビルド11項目も一致。

新自己テストは両アーム76/0をnative確認。ONの競合は14組、28候補。両側の終点確定済み、延長追跡なし、known時刻、既存の発注/約定/終了なし、双方snapshot後の双方INVALIDATE、全期間で取消IDの発注なしをraw行順で照合。

private active等の事前値は台帳にないため、完全な直接観測とは呼ばない。同じFeedで生成済みSIGNALを遮断する分岐はこの年間では発生0件。生成/不整合tickの限定はnative journalに残る。

詳細は[integrity_audit.json](integrity_audit.json)。収益性・採用判断は別の取引帰属/会計分析を参照する。
