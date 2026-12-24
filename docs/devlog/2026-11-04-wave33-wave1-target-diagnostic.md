# Wave33 固定347件で①手前TPを検証する準備

11-02の実施指示から継続。専用v2.02へRR1/W1の両observerを実装した。[仕様](../validation/wave33-wave1-target-diagnostic-v202.md)、[固定PLAN](../../reports/backtest/runs/wave33_w1_target_2025/PLAN.md)、[独立レビュー](../../reports/qa/w33_w1_target_20261102/independent_review.md)。通常のEA・既存結果を変更しない。

元347件のSIGNAL/ORDER/FILLで①終点とspreadが一致し、known順序も全件確認した。①目標は発注時に既知の値へ固定。延長156/短縮190/同じ1の群を、結果の勝敗を使わず定義する。配置不能・打切りを全件の記録へ残す。

この段階は注文を送らないquote経路診断で、native帳票は0取引となる。専用CSVを比較し、歴史的費用proxyと実約定純損益を区別する。前回4件の休場明け残差も監査対象へ残す。起動後はユーザーの終了連絡まで作業を止める。

途中でサブエージェントの利用上限により未完となった部分を引き継ぎ、11-04に専用EA・収集手順・QAを完了させる。ビルド・静的検査とnative結果は分けて扱う。

準備batchは`20261104_072803_UTC_4d1acd7f`。EA/113項目スクリプトのコンパイルは各0 errors/0 warnings、48静的検査PASS、旧140資産のSHA不変。凍結した年次データで単一passを準備し、実際の起動状態は[status.json](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/status.json)を正とする。起動後の監視・収集・解析はユーザー再開まで実施しない。

## ユーザー再開後の完了記録

2025年XAUUSD+の71,083,382tickを回収し、固定347入口・SL・数量・24hのRR1/W1目標を対応付けた。[結果](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/README.md)、[結果QA](../../.company/qa/2026-11-04-wave33-wave1-target-diagnostic-results.md)。通常EAの処理・設定を変更せず、`tools/wave33_w1_target/`へ解析・独立会計・整合監査・完了記録を追加した。

①目標の価格差は固定1Rに対して−2.0664R。短縮190件の+13.6634Rより、延長156件の−15.7298Rが大きかった。救われた元SL33件と、失った元TP26件（別1件は時間決済）を全347分母で記録。勝率proxyが50%を超えても平均勝ち幅が縮み、全体改善にはならなかったため、組合せルールは採用しない。

独立会計15,983照合とデータ・実装27,609照合は計算エラー0。基準RR1は前回observer全347件と一致し、元nativeとの差は既知の休場明け4件。変更出口202件の費用とbroker実約定は未確認で、今回の価格経路・費用proxyを新戦略の実益と呼ばない。2025年は新OOSではない。

保存欠落も判明した。凍結manifest24件中6件が当初見つからず、元manifestのSHAと一致したEA.ex5・検査script.ex5・presetの3件を回復した。コンパイルログ3件は原本がなく、準備時の0 errors/0 warningsの原ログを今回再照合できていない。元manifestと結果CSVは不変。再コンパイル・テスター再実行による置き換えは行わず、[回復記録](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/archive_recovery.json)へ残した。

次の一要因候補は「延長なし・①が近ければ短縮」。結果を見た後の仮説として残し、通常EAへの採用や新規起動へは進めていない。比較図は表示を確認した。
