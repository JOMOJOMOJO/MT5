# 確定逆①の競合見送り v2.00 — 年間比較完了

状態：**PASS_WITH_DATA_LIMITATIONS / SMALL_IMPROVEMENT_BUT_NEGATIVE / NOT_PROMOTED**。2026-10-30の[比較案](2026-10-30-wave33-opposite-conflict-proposal.md)をユーザーが実施指定。終了連絡後に今回の年間OFF/ONを回収・独立監査し、固定比較を終了した。

新ルールは線の交差ではなく、両方の①が確定・有効・未発注であるという候補状態に基づく。同じ下位足の両方向更新を終えてから一括判定し、双方終了する。発注試行の履歴は拒否後も保持する。共有端点の既存除外と、そのメタデータは別のまま維持する。

[仕様](../../docs/validation/wave33-opposite-conflict-v200.md)、[QA](../../reports/qa/w33_opposite_conflict_20261031/deployment.json)、[独立レビュー](../../reports/qa/w33_opposite_conflict_20261031/independent_review.md)、[年間PLAN](../../reports/backtest/runs/wave33_opposite_conflict_2025/PLAN.md)、[作業ログ](../../docs/devlog/2026-10-31-wave33-opposite-conflict.md)。

v1.99から別版へ分離。EAの28関数中23関数がテキスト同一。コンパイルと71項目の静的検査、既存119資産のハッシュ一致を確認。年間実行では双方76項目の自己テストが失敗0、旧OFF356件は個別入口・出口・数量・現金/Rまで完全再現した。

原子的な処理は実装品質であり、優位性の証拠ではない。2025年は新OOSではない。起動後は停止し、ユーザーの終了連絡後だけ回収・分析した。

[年間結果](../../reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4/analysis/README.md)：OFF356件・174勝182敗・−15.5309R、ON347件・171勝176敗・−12.0364R。+3.4946R／+$119.10改善だが、両側最大8連敗、年間赤字。native証拠金DDは29.02%→28.17%。

14組28候補を取消。従来取引11件（負け7・勝ち4）が消え、+3.5663R。新規2件（1勝1敗）は−0.0717R。残存345件の入口・元SL・出口は同じで、数量差80件は残高経路による。1月は−12.3389R→−11.3166Rと依然大幅赤字。週単位参考区間は0をまたぎ、効果の確証ではない。

実装は保持し、収益改善策としての標準採用は保留する。この結果を救済する月/閾値調整・出口変更・追加起動を行わない。家族目標である正の費用後期待値に未達であり、追加除外の積み重ねを自動継続しない。新しい仮説は別計画・未見期間で定義する。

生成6分、不整合14分/1,466ticksを含み、純粋なリアルティック検証ではない。休場をまたぐ約49.17hの24h決済例外が双方2件。CSVにprivate状態を直接記録していない限定と、生成済みSIGNAL遮断分岐はこの年0件という未実行範囲も[独立監査](../../reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4/analysis/integrity_audit.md)へ明記した。
