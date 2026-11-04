# Wave33：①手前TPの固定347件・一比較

状態：**BUILD_STATIC_PASS / NATIVE_PENDING / NOT_ADOPTED**。[11-02提案](2026-11-02-wave33-adaptive-wave1-tp-proposal.md)をユーザーが検証指定し、11-04に継続した。

[仕様](../../docs/validation/wave33-wave1-target-diagnostic-v202.md)、[PLAN](../../reports/backtest/runs/wave33_w1_target_2025/PLAN.md)、[入力・known照合](../../reports/qa/w33_w1_target_20261102/cohort_metadata.json)、[QA](../../reports/qa/w33_w1_target_20261102/deployment.json)。

固定347件の全数量RR1と、既知①終点手前の固定価格目標を同じtickで追う。入口・SL・数量・24h共通。bufferは既存定義を固定し、低RRの除外や他出口の最適化はしない。延長/短縮は利益ラベルを使わず、tick目標間の位置関係で定義する。

専用EAは注文を送らずquote観測を記録する。変わる保有時間のswap/feeとbroker約定は未確認なので、価格Rと歴史的費用proxyを分ける。元nativeと差のあった4件や未決着も隠さず、全347分母で失う勝ち・救う負けを帰属する。

この診断に研究価値があるかを先に判定し、通常EAの採用や追加閾値探索へ自動的に進めない。既検討2025年を新OOSと呼ばない。起動後は停止し、ユーザー再開後に結果を監査する。
