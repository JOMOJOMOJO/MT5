# Wave33 全量利益保護＋段階SL・固定比較の準備QA

状態：**PREPARING / NATIVE_PENDING / NOT_ADOPTED**。[固定PLAN](../../reports/optimization/wave33_protected_runner_2024h2_2025/PLAN.md)を正とする。

ユーザーは既存データ品質を受け入れて比較の実施を指定した。純粋real-tick FAILは解除せず、今回の研究用native比較の起動前に品質修復を必須にしない。旧資料/結果を改変せず、通常EAを維持する。

一つの新boolだけで、現行全量TPと、同TPを仮想triggerにした全量建値＋0.5R刻みSLを比較する。部分利確なし、初期数量を変えない。希望SL/確認済みSL/成行fallback、費用後の旧勝ち→負け、後続入口の差、24h/年末cutoff/強制終了を確認対象とする。

最終build/静的/独立レビュー状態は [deployment.json](../../reports/qa/w33_protected_runner_20261107/deployment.json)を正とする。新EAを起動した後はユーザー再開まで停止する。収益性/OOSや通常版への採用は別判断。

起動前の独立ソースレビュー281項目・親のbuild/静的照合340項目にエラーなし。旧223資産はSHA不変、57ローカル依存を確認。最終sourceはcanonical compileで0 errors/0 warnings、MetaEditorの終了コード1と原ログの合格を区別し、最新EX5を確認した。48追加policy検査と既存148主要検査はcompile済みだが、native実行成功は起動後の別確認。
