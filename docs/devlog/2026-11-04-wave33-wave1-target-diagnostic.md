# Wave33 固定347件で①手前TPを検証する準備

11-02の実施指示から継続。専用v2.02へRR1/W1の両observerを実装した。[仕様](../validation/wave33-wave1-target-diagnostic-v202.md)、[固定PLAN](../../reports/backtest/runs/wave33_w1_target_2025/PLAN.md)、[独立レビュー](../../reports/qa/w33_w1_target_20261102/independent_review.md)。通常のEA・既存結果を変更しない。

元347件のSIGNAL/ORDER/FILLで①終点とspreadが一致し、known順序も全件確認した。①目標は発注時に既知の値へ固定。延長156/短縮190/同じ1の群を、結果の勝敗を使わず定義する。配置不能・打切りを全件の記録へ残す。

この段階は注文を送らないquote経路診断で、native帳票は0取引となる。専用CSVを比較し、歴史的費用proxyと実約定純損益を区別する。前回4件の休場明け残差も監査対象へ残す。起動後はユーザーの終了連絡まで作業を止める。

途中でサブエージェントの利用上限により未完となった部分を引き継ぎ、11-04に専用EA・収集手順・QAを完了させる。ビルド・静的検査とnative結果は分けて扱う。

準備batchは`20261104_072803_UTC_4d1acd7f`。EA/113項目スクリプトのコンパイルは各0 errors/0 warnings、48静的検査PASS、旧140資産のSHA不変。凍結した年次データで単一passを準備し、実際の起動状態は[status.json](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/status.json)を正とする。起動後の監視・収集・解析はユーザー再開まで実施しない。
