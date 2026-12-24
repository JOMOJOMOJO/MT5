# Wave33：現行TPを仮想triggerにした全量利益保護を一比較へ固定

ユーザーの「データ品質はいったんそのままで大丈夫。比較して検証して。」を受け、[固定PLAN](../../reports/optimization/wave33_protected_runner_2024h2_2025/PLAN.md)を作成した。既存データの制約は記録したまま比較し、修復を新しい起動条件にしない。[前診断](../../reports/backtest/runs/wave33_continuation_2024h2_2025/20261106_102011_UTC_4ac30f07/analysis/README.md)のMFEを将来利益や最良TPへ読み替えない。

過去の部分利確では元の勝ちの減益が大きかったため、今回は部分利確を入れず全量を維持する。現行TP到達で建値SL、そのtriggerから0.5R伸びるたびSLを0.5R進める。上限TPなし・24h・元risk/入口を共通にし、新しいbool OFF/ONだけを2期間4passで比較する。0.5Rは一定の追従距離ではなく更新刻み。価格建値は費用込み建値ではない。

元EA/旧include/結果を保持する別EA・helper・preset・runnerを用意し、[QA](../../.company/qa/2026-11-07-wave33-protected-runner.md)とsource/compile/SHAの証拠へ接続する。H2は新規入口を年末で止めて1/2まで保有を追跡し、2026payloadは開かない。年末強制決済や未完了は打切りとして残す。

起動前にすべてを凍結し、起動直後に停止する。状態は [latest.json](../../reports/optimization/wave33_protected_runner_2024h2_2025/latest.json)を正とする。実行前に成績・効果・採用を主張しない。新しい外向け実証知見はまだないため、記事seedは結果確認後に判断する。

最終sourceの独立レビュー281項目、親の照合340項目、0 errors/0 warningsのcompileを確認。旧223資産不変・57依存を凍結対象とする。レビューでON時にも残っていた「元SL不変・固定TP」という説明を条件分岐で修正し、取引計算は変更せず再compileした。終了時の強制決済と未完了、SL変更待ちよりfloor/24h決済を優先する条件もログ/PLANに明記した。
