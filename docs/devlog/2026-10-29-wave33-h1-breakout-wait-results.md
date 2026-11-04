# 2026-10-29：H1突破待ちの年間比較を完了、不採用

ユーザーの終了連絡を受け、2025年XAUUSD+ M5→M1の固定OFF/ON結果を回収した。EA・凍結仕様は変更せず、native raw dealからの元ポジション会計、候補の意味上のキーによる対応付け、独立会計、H1線・known_at・待機終結・ハッシュの監査を追加した。

[主報告・図・全件台帳](../../reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf/analysis/README.md)、[終了QA](../../.company/qa/2026-10-29-wave33-h1-breakout-wait-results.md)、[再利用する教訓](../../knowledge/experiments/2026-10-29-wave33-h1-breakout-wait-rejected.md)。

純Rは-15.53095→-16.19786、最大連敗8→7。元の負け15件を回避したが、遅延13件は12勝1敗→4勝9敗になり、元SL固定によるSL幅拡大（中央値1.79倍）とTP遠方化が勝ち8件を失わせた。標準採用を見送る。年額の+6.25 USD差は残高・数量・費用経路を含み、入口の改善とはしない。

追加した再現ツールは `analyze_h1_wait_native.py`、`audit_h1_wait_native.py`、`verify_h1_wait_native_integrity.py`、`render_h1_wait_native_cases.py`。説明図は各分類で最も早い例を採用し、統計は全件で計算した。会計697件とintegrity5,445チェックが通過。14不整合分足・6生成分、CSV13行の読取復元、週末2件/腕の49.17h保有を報告した。24h厳守は未達であり、休場前執行は別課題。

凍結前文書・元CSV・既存標準EAを保持。終了状態はRESULTS_COLLECTEDのままanalysis_statusを完了に追記する。次のEA実行、パラメータ最適化、コミット・pushは行っていない。
