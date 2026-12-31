# 実験台帳 W33-R23-A　金の初期SLと価格格子

1dff7115 からの事前登録。[計画](../../reports/qa/w33_wataame_stop_23/PLAN.md)・[入力](../../reports/qa/w33_wataame_stop_23/inputs.sha256)。初期SLが必要な最小の外向きtickからずれるという仮説を人工領域Dで反証する。D限定の証明が成立すれば修正を見送る。証明不足はBLOCK、差があればFAILとして波頂までの余地を別に調べる。

照合した先行範囲は [R22](2027-01-01-wataame-ratio.md)、[報酬比テスト](../../mql/Include/Wave33Visual/RewardRatioTests.mqh)、[段階SL](../../reports/qa/w33_daytrade_20261026/README.md)、[①目標](../../reports/qa/w33_w1_target_20261102/independent_review.md)、[①上限](../../reports/qa/w33_w1_cap_20261104/independent_review.md)。既存の確定済みSLからのTPや保有後の移動とは計算の開始点が異なる。この範囲で保存仕様の初期SLの連続した演算誤差を有界化した同等試験なし。R22の初回FAILを保持し、比率・8桁・数量・費用の再試験なし。
