# Wave33 HTF structure observer QA

Status: BUILD_PASS / STATIC_REVIEW_PASS / NATIVE_EXECUTION_PENDING / VISUAL_REVIEW_PENDING.

Scope: H1/H4水平線・斜線・平行チャネルを観測する新規v1.93。v1.92の売買条件を変更する実験ではない。ユーザーのEA/テスト起動後は停止する運用を尊重し、本作業ではMetaEditorのコンパイルだけ実施。

Evidence: [QA bundle](../../reports/qa/w33_htf_structure_20261028/)、[source patch](../../reports/qa/w33_htf_structure_20261028/instrumentation.patch)、[仕様・手順](../../docs/validation/wave33-htf-structure-v193.md)。

## 実施した確認

- 新EAとテストScriptのfresh MetaEditor build。ログの最終Resultで0 errors / 0 warningsを確認。MetaEditor processの戻り値1はcanonical compile wrapperが成功ログを確認して処理した。
- 保護manifest 30件（既存29件＋新規core1件）のSHA256一致。既存EA・共有エンジン・既存結果は編集しない。
- 元EAから15箇所の局所追加を再生成できることを確認。観測結果を使うentry/exitゲートは追加しない。比較の取引一致は実行未確認。
- CSV headerとWriteの列数27、有限描画、旧線判定→新足Feed順序、確定足のみの取得を静的検査。
- 別担当によるread-only review：チャネル要約のline_priceと基線geometryの不一致1件を修正。確認範囲で未来情報・新売買ゲートの追加所見なし。
- 気配値欠落時は上下位置を推定せずUNAVAILABLE、CSVにもsetup_idを保持。

## ネイティブ合成テスト（コンパイル済・実行待ち）

共通fixtureは[HTFStructureCoreTests.mqh](../../mql/Include/Wave33Visual/HTFStructureCoreTests.mqh)。EAのテスターOnInitと[テストScript](../../mql/Scripts/tests/Wave33HTFStructureTests.mq5)で共有する。テストScriptは発注・履歴問い合わせをしない。

|観点|確認対象|今回の結果|
|---|---|---|
|右2本の確定遅延|右1本では線なし、右2本確定でknown_atが立つ|実行待ち|
|同値・アウトサイド|同値除外、高値安値両方の確認|実行待ち|
|線形補間|水平線、上昇安値基線、下降高値基線|実行待ち|
|平行線|正の幅、3点目の価格一致、既知時刻|実行待ち|
|選択規則|区間外3点目の除外、最新第2点、同時刻選択、最大幅|実行待ち|
|壊れた入力|未確定・誤期間・重複・時刻逆行・無効OHLCの拒否|実行待ち|
|起動履歴・保持上限|同一known_atのbootstrap、古い基点の削除|実行待ち|

## MT5実行待ち

- M15×M5、M5×M1の各短区間で高安の出現時刻・線の延長・ツールチップを照合。
- 上抜け、下抜け、戻り候補、SOURCE_GAP、履歴不足の例を記録する。
- 両パターン・LONG/SHORTで元EAと同設定の発注対応を確認する。初期EA/presetは発注OFF。
- 描画ON/OFFで取引結果を比較する。ソース上の分離と実行時の完全一致は別の確認とする。
- 収益・フィルターの有効性・数年のOOSは今回の検証範囲外。
