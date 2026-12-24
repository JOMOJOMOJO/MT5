# Wave33：入口の相対costが大きい場合だけriskを半減するnative比較

ユーザーの「検証してみて」「続けて」を受け、[元仮説](../../knowledge/experiments/2026-11-05-wave33-relative-cost-risk-hypothesis.md)を[固定PLAN](../../reports/optimization/wave33_relative_cost_risk_2024h2_2025/PLAN.md)へ落とす。SLTPは維持し、ORDERのspread/SL比率>3.05%でrisk予算だけ0.5倍にする。2025実装確認と2024年7〜12月の固定条件比較を用意し、2026は開かない。

既存EAと結果は保持し、v2.04を別名で作る。旧対照のswap再現FAILを合格に変えず、新しい実行時contractの共通性と不変を記録する。commissionは実dealの別ゲートとし、SymbolInfoだけで全費用契約を固定できたとは扱わない。

サブエージェントの使用上限で未完成になった作業を親が引き継いだ。作成済みrisk純粋helper/testsは保持し、隔離EA・費用記録・runner・QAを完成させる。独立native動作の成功は起動後の別確認に残す。起動後はユーザー再開まで停止する。

準備batchは`20261105_141708_UTC_aa9bf4a6`。EAと検査scriptを各0 errors/0 warningsでコンパイルし、静的44項目PASS。旧221資産は不変、依存55ファイルを含む76資料を凍結した。Plan・FeedClosed・OnTickは元cap版と同じ本文であることも照合。[起動前監査](../../reports/optimization/wave33_relative_cost_risk_2024h2_2025/20261105_141708_UTC_aa9bf4a6/prelaunch_audit.json)。

2025は旧15cache/binary/PRE-v2.00 DBを厳密一致、2024H2は保存済み9cache（2023/2024 HCC＋6〜12月TKC）をコピー前後でSHA一致。初期費用guardは排他FILE_COMMONで同一payloadを要求し、Sleepなし・OS時計250ms内に限定。実IO同時起動・cost共通性・148項目の主要native helper検査は実行後に確認する。独立最終レビューは未完として残し、親自己レビュー/静的検査を独立監査と呼ばない。

起動前のdry-runはREADY。実際の起動状態は[latest.json](../../reports/optimization/wave33_relative_cost_risk_2024h2_2025/latest.json)を正とする。2期間のHidden起動後は作業を止め、ユーザー再開まで監視・回収・追加修正を行わない。
