# 実験台帳 W33-R23-A　金の初期SLと価格格子

1dff7115 からの事前登録。[計画](../../reports/qa/w33_wataame_stop_23/PLAN.md)・[入力](../../reports/qa/w33_wataame_stop_23/inputs.sha256)。初期SLが必要な最小の外向きtickからずれるという仮説を人工領域Dで反証する。D限定の証明が成立すれば修正を見送る。証明不足はBLOCK、差があればFAILとして波頂までの余地を別に調べる。

照合した先行範囲は [R22](2027-01-01-wataame-ratio.md)、[報酬比テスト](../../mql/Include/Wave33Visual/RewardRatioTests.mqh)、[段階SL](../../reports/qa/w33_daytrade_20261026/README.md)、[①目標](../../reports/qa/w33_w1_target_20261102/independent_review.md)、[①上限](../../reports/qa/w33_w1_cap_20261104/independent_review.md)。既存の確定済みSLからのTPや保有後の移動とは計算の開始点が異なる。この範囲で保存仕様の初期SLの連続した演算誤差を有界化した同等試験なし。R22の初回FAILを保持し、比率・8桁・数量・費用の再試験なし。

## 判定

ff6740fd 事前固定、c219fb5b [初回照合と証明](../../reports/qa/w33_wataame_stop_23/README.md)。主116と対照32に不足・過剰なし、16はUNKNOWN。別プロセス一致。人工領域Dでのみ技術PASS、反例仮説はD内で棄却。保存仕様に対する初期SL修正と影響試算は見送り。実機、頻度、費用後期待値はBLOCK。入力仕様の変更かネイティブ差の証拠がなければ再試験しない。[引継ぎ](../../docs/devlog/2027-01-01-wataame-stop.md)。
