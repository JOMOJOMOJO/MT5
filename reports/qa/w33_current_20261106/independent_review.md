# Wave33Current v2.05 独立sourceレビュー

状態：**PASS_INDEPENDENT_SOURCE_REVIEW**。253照合、エラー0。コンパイル・native実行はこの監査では行っていない。

- 既存188資料のSHA不変。新EAの差分はgeneration.json記載の置換だけで、逆置換すると元v2.04 sourceと完全一致。
- CurrentCapExecutionは元共有版からinclude guardと監査文言3か所だけの変更。計算・注文・TP確認は同じ。RR可変時のConfig/監査文言の1R固定表現は修正済み。
- 3プリセットは各84入力。検証済みONからの差はMagic/RunTag・描画とPattern切替だけ。capON・閾値3.05%・risk倍率0.5を維持。
- エントリー、TP変更、成行決済、時間決済にTesterExecutionContextガードを維持。通常チャートでは売買しない。
- 費用観測はresolved run tag単位。共有contractロックなし。取得不能・仕様変化を記録し、取得不能をINIT/入口拒否へ使わない。broker仕様を書き換えない。

元v2.04の成績証拠と現行EAのsource整合性は別。新EAのコンパイルは親の記録、新規native動作や他銘柄/Pattern0の成績は未検証。

[機械照合](independent_review.json)、[変更生成記録](generation.json)。
