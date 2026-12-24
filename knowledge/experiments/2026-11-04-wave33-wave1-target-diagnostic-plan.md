# Wave33：①手前TPの固定347件・一比較

状態：**COMPLETE_WITH_DATA_AND_ARCHIVE_LIMITATIONS / DO_NOT_ADOPT_COMBINED_W1_TARGET**。[11-02提案](2026-11-02-wave33-adaptive-wave1-tp-proposal.md)をユーザーが検証指定し、11-04に継続した。

[仕様](../../docs/validation/wave33-wave1-target-diagnostic-v202.md)、[PLAN](../../reports/backtest/runs/wave33_w1_target_2025/PLAN.md)、[入力・known照合](../../reports/qa/w33_w1_target_20261102/cohort_metadata.json)、[QA](../../reports/qa/w33_w1_target_20261102/deployment.json)。

固定347件の全数量RR1と、既知①終点手前の固定価格目標を同じtickで追う。入口・SL・数量・24h共通。bufferは既存定義を固定し、低RRの除外や他出口の最適化はしない。延長/短縮は利益ラベルを使わず、tick目標間の位置関係で定義する。

専用EAは注文を送らずquote観測を記録する。変わる保有時間のswap/feeとbroker約定は未確認なので、価格Rと歴史的費用proxyを分ける。元nativeと差のあった4件や未決着も隠さず、全347分母で失う勝ち・救う負けを帰属する。

この診断に研究価値があるかを先に判定し、通常EAの採用や追加閾値探索へ自動的に進めない。既検討2025年を新OOSと呼ばない。起動後は停止し、ユーザー再開後に結果を監査する。

## 完了結果（2026-11-04）

[結果と限定](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/README.md)、[完了監査](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/completion_audit.json)。全347件が決着し、配置不能・打切り0。①目標への変更は価格差で合計−2.0664R。入口で既知の短縮群190件は+13.6634R、延長群156件は−15.7298R、同じ1件は0だった。元SL33件をTPへ救った一方、元TP26件がSL、別1件が時間決済になった。

歴史的費用proxy勝率は48.70%→50.72%、最大連敗は8→7だが、平均勝ち幅が小さく、合計proxy Rは−12.7958R→−14.8621R。実注文は0で、変更出口202件の新費用や後続入口は未検証。元nativeとの差4件、生成・不整合データも限定に残す。

独立会計15,983件と実装・データ監査27,609件の照合で計算エラー0、native helper113項目成功、旧資産140件のSHA不変。ただし元コンパイルログ3件が保存欠落。同一SHAの実行ファイル等3件は回復できたが、欠落ログの再証明はせず記録を残した。

組み合わせた①目標は採用しない。次の候補は「基準1Rより遠くへ延長せず、①が近い場合のみ短縮」だが、これは群別結果から得た次の仮説で、独立検証済みの戦略ではない。追加実装・起動・閾値探索は行っていない。
