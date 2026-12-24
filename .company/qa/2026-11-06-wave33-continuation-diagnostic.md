# Wave33 全535入口固定・利確後の伸び診断QA

状態：**PREPARING / NATIVE_PENDING / NO_TRADING_POLICY_CHANGE**。

[固定PLAN](../../reports/backtest/runs/wave33_continuation_2024h2_2025/PLAN.md)を正とする。ユーザーの「検証して」に基づき、現行TP後の上積みと勝ちの取り逃しを価格経路で観測する。通常EA/旧結果は保持し、別名の注文なし診断で行う。

全535実約定とbroker確認済みTPをcohortへ凍結。正しい決済側Bid/Ask、同millisecond順序不明、厳密24h内と期限後最初のquote、元SL後の打切り、時間順の戻り幅、未開始/欠測を確認対象とする。後続入口の重複や変更後の費用を再現したnative利益と混同しない。

2024H2の12/31入口の追跡だけ2025年1/2まで延長し、分母188は維持。2026保護payloadは参照しない。独立レビュー/コンパイル/静的結果の最終状態は [deployment.json](../../reports/qa/w33_continuation_20261106/deployment.json)を正とする。EA起動後はユーザー再開まで停止する。
