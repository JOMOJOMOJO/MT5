# Wave33：①が近い場合だけTPを短縮するnative比較

ユーザーの「続けて」を受け、[前回の結果](../../reports/backtest/runs/wave33_w1_target_2025/20261104_072803_UTC_4d1acd7f/analysis/README.md)から「遠い①へ延長しない」という次の仮説を検証する。[固定PLAN](../../reports/optimization/wave33_w1_cap_2025/PLAN.md)、[仮説](../../knowledge/experiments/2026-11-04-wave33-wave1-cap-native-plan.md)。

同じ347件のquote再実行は既存結果の再結合と等しいため、別版v2.03で通常の注文経路を検証する。OFFの前回1R再現を対照にし、ONでは実費用・保有期間による後続入口の変化を記録する。合計Rが正でも異なるrisk金額によってcashが正とは限らず、両方を主判定にする。

元EA・共有include・結果は保持し、新規helper・execution adapter・preset・runnerを隔離する。起動前の保存欠落を防ぐため、必要source・ビルドログ・QAは新batchへ全件保存し、ハッシュを照合してから起動する。起動後はユーザー再開まで作業を停止する。

最終sourceのEAと検査scriptは各0 errors/0 warnings。Planだけでなく発注直前・fill後再調整へcapを通し、SL/risk分母を保持する。独立コードレビューで判明したPlan拒否後の未発注lane残存をONだけ終了するよう修正した。fill通過・broker TP一致時もquote到達を処理し、全DEAL_INへ受動的な目標監査行を追加した。[QA](../../.company/qa/2026-11-04-wave33-wave1-cap-native.md)。native動作・対照347件の再現・収益性は終了後の別確認に残す。

準備batchは`20261104_120143_UTC_84d859fa`。静的31項目PASS、旧211資産のSHA不変、依存51ファイルを含む凍結72ファイルをコピー先でも全SHA照合した。既存と同じ15HCC/TKC・バイナリ・PRE-v2.00銘柄DBで準備。最新の起動状態は[latest.json](../../reports/optimization/wave33_w1_cap_2025/latest.json)を正とする。起動後の検査・監視・回収・分析はユーザー再開まで実施しない。

## 終了確認：途中停止

ユーザーの終了確認依頼と「続けて」により照合。21:20:58のtesterログに `optimization finished, total passes 0` と `stopped by user`、両active agentに `tester forced to stop` が記録され、正常な年次完了ではなかった。誰が停止操作をしたかはログから断定しない。terminalのexit code0も比較完了の証明にはならない。

両条件の最終観測イベントは2025年12月8日途中。cap46・RR54のOnInit検査は失敗0だが、完了passは0/2で、収益性・OFF347件再現・全期間TP整合は未検証。batchをINTERRUPTED_USER_STOPとして保存し、[中断確認と元ログSHA](../../reports/optimization/wave33_w1_cap_2025/20261104_120143_UTC_84d859fa/termination_check.json)へ根拠を残した。凍結資料と元CSVを変更せず、通常の年次結果回収・損益比較・再起動はしていない。年次比較には新batchで最後まで再実行する必要がある。
