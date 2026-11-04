# Wave33 確定逆①の双方見送りを別版で固定比較

[比較案](../../knowledge/experiments/2026-10-30-wave33-opposite-conflict-proposal.md)の実施指示を受け、v2.00を分離。既存の端点接続見送りに加え、「同じ足の両方向更新後、両方確定・有効・未発注なら双方終了」を切替可能にした。[仕様](../validation/wave33-opposite-conflict-v200.md)、[独立レビュー](../../reports/qa/w33_opposite_conflict_20261031/independent_review.md)。

片側のTrigger内や上位Feed直後に判定すると、その足でまだ更新していない反対側を読む恐れがある。下位Feed完了後に一括処理し、生成済みSIGNALも注文計画前に遮断する。発注拒否後に未発注扱いへ戻らないよう、新ルール専用の試行履歴を保持した。旧接続条件の履歴判定は変更しない。

全数量固定1R/元SL/24hを維持し、出口を同時に変えない。旧EA/Include/presetはハッシュ保護する。[QA記録](../../reports/qa/w33_opposite_conflict_20261031/static_checks.json)、[deployment](../../reports/qa/w33_opposite_conflict_20261031/deployment.json)と[年間PLAN](../../reports/backtest/runs/wave33_opposite_conflict_2025/PLAN.md)を接続する。

現段階は実装・コンパイル・静的確認。native自己テスト・年間成績・視覚確認は完了ログを確認するまで未判定。EA開始後はユーザーの指示どおり停止し、終了連絡後に元候補との対応と費用後期待値を評価する。改善や採用はまだ結論しない。

起動前に旧準備時の銘柄フォルダ全体SHA不一致で停止した。旧OFF/ONを独立照合すると銘柄DB2件は一致し、両者の差は選択キャッシュだけだった。履歴15件と実行バイナリ2件の旧SHA照合は維持し、銘柄は保存済み旧OFFの現在の全フォルダを新しい比較の双方へ同じSHAで凍結する。[復旧監査](../../reports/backtest/runs/wave33_opposite_conflict_2025/symbol_snapshot_recovery_evidence.json)に限定を残し、旧準備時の全体一致や旧native成績の再現を済んだものと扱わない。この段階でEAは起動していない。

準備batch：`20261031_035821_UTC_83f4aca4`。以後の実際の起動状態とPIDは[status.json](../../reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4/status.json)を正とする。凍結した両側の78入力は追加条件とタグのみ異なる。EA起動後は終了連絡まで作業を止める。

## 年間比較完了

ユーザーの終了連絡後に回収した。[結果](../../reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4/analysis/README.md)、[完了照合](../../reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4/analysis/completion_audit.json)。双方のnative76項目・失敗0、旧OFF356件の個別取引を完全再現。データ・実装の独立照合と、別実装の原約定会計を突合した。

ONは−15.5309R→−12.0364R、+$119.10。取引は356→347。従来11件（7敗4勝）を取消し、新規2件（1勝1敗）が発生。残存345件の入口・元SL・出口は同一。最大8連敗は変わらず、1月の大幅赤字も残る。小幅改善の実装確認と、安定した正の期待値の証明を分け、標準採用は保留して固定比較を終了した。

生成ティック・不整合、休場時の24h超、直接記録されないprivate状態、この年に発生しなかったSIGNAL遮断分岐を限定として記録。結果を見たEA/設定変更・再テスト・閾値/月の救済探索はない。既存119資産のハッシュを再確認した。
