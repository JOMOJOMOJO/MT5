# Wave33 v2.02 固定347件・結果QA

判定：**COMPLETE_WITH_DATA_AND_ARCHIVE_LIMITATIONS / DO_NOT_ADOPT_COMBINED_W1_TARGET**。注文を出さない価格経路診断の完了であり、通常EAの新戦略や実費用込み純益の認定ではない。

[結果](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/README.md)、[独立会計](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/independent_accounting.json)、[整合監査](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/integrity_audit.json)、[完了監査](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/completion_audit.json)。

- 同一347入口・SL・数量・24h・既知①・ORDER spread、両観測器の同一tick配信を確認。配置不能・打切り0、注文0。
- 独立会計15,983照合、実装・データ27,609照合の計算エラー0。native helper113項目成功、旧140資産のSHA不変。
- 全体の価格差−2.0664R。短縮190件+13.6634R、延長156件−15.7298R、同じ1件0。元SL→TP33件、元TP→SL26件、元TP→時間決済1件を明示。
- 歴史的費用proxyは固定1R −12.7958R、①目標−14.8621R。実注文の費用込み純益ではない。変更出口202件の新費用・後続入口・broker約定/最小距離は未確認。
- 基準RR1は前回observer347件と完全一致。元nativeとは343件一致し、休場明け付近4件の残差−0.75938Rを保留。2025年は既検討、生成・不整合データの限定あり。
- 保存資料は24件中21件のSHAを照合。最初に見つからなかった6件のうち元manifestと同一SHAの3件を回復し、コンパイルログ3件は欠落のまま。元manifest・結果CSVは不変。原コンパイルログの再証明はできていない。[保存回復記録](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/archive_recovery.json)。
- 比較図を目視確認。追加テスター起動・再コンパイル・通常EA設定変更・閾値探索なし。

全量①目標は採用しない。短縮のみは次の未検証仮説として保存し、新期間・実費用・後続入口を含む別の固定比較を経ず採用しない。
