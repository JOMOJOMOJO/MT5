# Wave33 ①手前TP短縮のみ・中断した年次比較の再実行

ユーザーの「もう一度実行して」により、[固定PLAN](../../reports/optimization/wave33_w1_cap_2025/PLAN.md)の2025年・XAUUSD+・cap OFF/ONの2条件を同じ設定で再実行する。戦略source・EX5・preset・期間・dataの変更や追加探索は行わない。

前batch `20261104_120143_UTC_84d859fa` は[中断記録](../../reports/optimization/wave33_w1_cap_2025/20261104_120143_UTC_84d859fa/termination_check.json)のとおり、12月8日途中・完了0/2で停止した。元batchとCSVを保持し、正常完了へ言い換えない。

prepareに明示的な `-RetryInterrupted` を追加。既存の中断判定・batch一致・完了0/2・旧runtime停止を確認した時だけ、新しい一意batch/runtimeを準備する。通常呼出しは未回収/実行中のpointerを上書きしない。前statusと中断根拠を新batchへSHA付きで複製し、旧記録を変更しない。新たな起動状態は[latest.json](../../reports/optimization/wave33_w1_cap_2025/latest.json)を正とする。

新batchでも依存資料の保存・同じEX5と15件data・PRE-v2.00銘柄DBを照合する。起動は最後の操作とし、ユーザー再開まで監視・回収・分析を停止する。

新batchは`20261105_003849_UTC_3f62e74e`。独立担当は旧72凍結ファイル・元EX5/preset・元バイナリの一致と旧runtime停止、retry guardを確認した。構文検査と既定呼出しの中断上書き拒否、静的31項目はPASS。[再実行前照合](../../reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/retry_prelaunch_audit.json)で新旧81入力はtagだけ異なり、EX5・全15data・バイナリ・銘柄情報・比較期間/条件は同じ、前statusと中断根拠が不変であることを確認。凍結72件も保存先で全SHA一致。EAの再コンパイルや新規パラメータ探索は行っていない。

## 終了連絡後：完走と対照再現失敗を分ける

ユーザーの「終わった」を受けて回収。2条件の年次完走・347position全量決済を確認したが、通常collectorは旧RR1との経済的再現不一致で停止した。ゲートを緩めず、`preserve_quarantine.py`で両群と赤字化の根拠を[隔離39資料](../../reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/quarantine_manifest.json)へ原本SHA付きで保存した。[結果](../../reports/optimization/wave33_w1_cap_2025/20261105_003849_UTC_3f62e74e/analysis/README.md)、[結果QA](../../.company/qa/2026-11-05-wave33-wave1-cap-results.md)。

今回の記録値は固定1R −682.76ドル、①短縮−47.58ドル。全347入口・元SL共通、33負けを勝ちへ変え、勝ち→負け0。平均勝ち0.7317R／平均負け1.0389Rで、勝率58.79%でも年間cashは赤字。R合計は+0.7023でも取引ごとのrisk金額の重みが異なるので、cashとは区別する。

旧RR1との差−9.93ドルはswap−10.82、価格利益+0.71、commission+0.18。11swap差と3数量差があり、全694dealの時刻・価格・決済理由は一致した。実行時のswap契約値は記録されておらず、post-run DBのbyte差から因果を断定していない。

新しい解析・独立会計・整合監査・完了記録を `tools/wave33_w1_cap/` に追加。実装13,221照合で実装エラー0、独立会計7,648照合で計算エラー0。ORDERのlegacy risk欄0をFILL後のrisk不変と混同せず、daytrade自由文の未引用セミコロンはメモリ内復元後にEXIT/rawへ全件照合した。26成行決済要求は休場で拒否され、送信と受理・実約定を区別して記録した。比較図を表示確認した。

判定は対照再現FAIL・正式採用保留。追加テスト・再コンパイル・EA設定変更・閾値救済は行わず、次の戦略調整より先に実行時費用契約を再現可能にする課題を残した。
