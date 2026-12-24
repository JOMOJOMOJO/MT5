# Wave33：現在TP後の上積み余地を全535入口で観測する準備

ユーザーの「検証して」を受け、[固定PLAN](../../reports/backtest/runs/wave33_continuation_2024h2_2025/PLAN.md)を作成した。[採用した現行版](../validation/wave33-current-v205.md)は変更せず、全535実約定・元SL・数量・確認済みTPを凍結して、注文なしの専用診断で価格経路を測る。

保存済みの分足と約定記録だけでは利確後Bid/Askの到達順序が分からないため、同じcacheによるnative replayを用意する。元のMFE全0は未計測であり再利用しない。開始same-msの順序不明、24h後のquoteでの到達誤認、最大/最小の逆順による戻り幅誤認を防ぐ。

独立レビューから、2024H2最終入口の期限が2025/1/1になることを確認した。H2の分母188を保ったまま2025/1/2の追跡quoteまで観測し、2026は開かない。仮想保有が後続入口と重なる可能性や、変更後費用/実注文の未再現を区別する。

[QA](../../.company/qa/2026-11-06-wave33-continuation-diagnostic.md)、[cohort](../../reports/qa/w33_continuation_20261106/cohort_manifest.json)。起動前にsource/compile/review/cacheを凍結し、2ジョブ起動直後に停止する。起動状態は [latest.json](../../reports/backtest/runs/wave33_continuation_2024h2_2025/latest.json)を正とする。実行前の結果や有効性は主張しない。

初回compileではMQL予約語`input`をファイルhandle名に使って失敗したため、`source_file`へ修正し、元の[失敗ログ](../../reports/qa/w33_continuation_20261106/ea_compile_attempt1.log)も保存した。修正後の[原ログ](../../reports/qa/w33_continuation_20261106/ea_compile.log)は0 errors/0 warnings。same-ms除外counterの順序と、最初のquoteが24h後で観測0の場合の打切り分類もレビューで修正した。36境界テストはcompile済みで、native実行の成功は起動後の別ゲート。
