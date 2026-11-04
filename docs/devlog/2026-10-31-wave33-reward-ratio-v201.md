# Wave33 RR入力を実際の注文に反映し、2条件のMT5全探索へ

ユーザーの実施指示を受け、v2.01を分離。[仕様](../validation/wave33-reward-ratio-v201.md)、[固定PLAN](../../reports/optimization/wave33_rr_2025/PLAN.md)、[独立レビュー](../../reports/qa/w33_rr_20261031/independent_review.md)。

`InpRewardR`は旧版にもあったが、発注直前Refreshと加重平均約定後の再調整が1R固定だった。単にInitの1R制約を外すだけでは、最適化しても実注文が1Rへ戻る。新しい共通目標関数で3か所を統一し、初期SL・リスク量は維持した。

今回の実行はRR1.0対1.2のみ。多パラメータ探索やrisk量の最大化を混ぜず、2025年既検討期間の比較と明記する。MT5全探索/Balance順位は採用判定ではない。標準最適化スクリプトの監視待機を避け、Hidden起動後停止の専用runnerへ接続する。

同じ347入口の価格経路観測を通常EAへ非介入で追加した。元約定とのtick時刻差・出口残差、変更出口の費用不明、打切りを記録し、観測損益proxyを実約定損益と混ぜない。旧EA/Include/presetは[保護記録](../../reports/qa/w33_rr_20261031/protected_before.json)で照合する。

EAと100項目スクリプトのコンパイルは0 errors/0 warnings。native自己テスト・最適化結果・1Rの経済的一致は実行後に確認する。起動した時点でユーザーの指示どおり作業を止める。

準備の最初の照合で、実行後v2.00 runtimeの銘柄DBが実行前と異なり停止した。保存済みseedはv2.00実行前のファイル別SHAと一致するため、現在の実行後DBではなく、元statusと元audit JSONへ二重記録した実行前の名前・件数・SHA・メタデータ全体を基準にするよう新runnerを訂正した。実行後の変化は原因未解明の運用時変更として記録し、仕様に無害とは推測しない。履歴・tick・実行バイナリの厳密照合を維持し、native RR1の元347件再現も完了後のゲートとする。この修正段階でMT5は起動していない。

準備batch：`20261031_092044_UTC_bcc2fa24`。全66静的検査PASS、旧130資産SHA一致。以後の実際の開始状態は[status.json](../../reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24/status.json)を正とする。今回の2条件に加えて他の入力や値を探索しない。起動後はユーザー終了連絡まで停止する。

## 2pass完了後の結果

ユーザー終了連絡後に回収・独立監査した。[結果](../../reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24/analysis/README.md)、[完了照合](../../reports/optimization/wave33_rr_2025/20261031_092044_UTC_bcc2fa24/analysis/completion_audit.json)。RR1.0は旧347件を個別取引まで再現。1.2Rも実加重平均約定/元SLからのTPがbroker確認に一致した。

RR1.2は勝率49.28%→44.80%、純R−12.0364→−12.6469、現金−$672.83→−$707.71。16勝が負けへ転落し、残存346件で−1.6855R。POSITION_BUSYで従来の負け1件が消え+1.0749R、合計−0.6106R。DDは低下したが最大8連敗は同じ。固定2点の比較を終了し、RR1.2不採用とした。

回収時、H1テスト名が銘柄tagの`+`を`_`へ変換する既存規則に追従していなかったためcollectorだけ訂正した。元CSV・凍結collectorを保持し、[変更記録](../../reports/qa/w33_rr_20261031/collection_revision.json)と[レビュー](../../reports/qa/w33_rr_20261031/collection_review.md)を保存した。自己テストは存在し失敗0、EA再実行は不要だった。

固定347観測は全数決着し16TP→SLを確認したが、基準1Rに4件の実約定時刻/価格残差があった。観測quoteがbroker取引可能とは限らず、変更swap/feeも未再推定なので価格経路proxyへ限定。native成績との区別を維持した。結果を見た新RR/他入力の追加探索・設定変更・テスター起動はない。
