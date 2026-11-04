# Wave33 v1.96：②時点の上位足ラインQA

Status: BUILD_PASS / STATIC_BUILD_CSV_PASS / NATIVE_VISUAL_PENDING / NATIVE_TIMING_TESTS_PENDING / PERFORMANCE_NOT_MEASURED.

依頼：①時点に固定していた環境線を②確定時点に変更し、H4高値・安値TL付近の反転例を照合する。

新規EAで `InpHTFCaptureMoment=1` を初期値とした。②の極値は暫定なので、下位足の転換でSIGNALが公開される時刻を採用する。`event.at` を使い、過去の②極値足へ遡らない。0を選ぶと①確定時取得に戻せる。文字配置は固定、注文の審査・管理ルールは変更しない。

根拠は [source_audit.json](../../reports/qa/w33_htf_wave2_snapshot_20261028/source_audit.json)、[独立レビュー](../../reports/qa/w33_htf_wave2_snapshot_20261028/semantic_review.md)、[生成差分](../../reports/qa/w33_htf_wave2_snapshot_20261028/ea.patch)。旧版ハッシュ・売買関数同一性・CSV列数・入力設定を監査する。EAとテストrunnerのfresh compileはそれぞれ0 errors / 0 warnings。MetaEditorの終了コード1に対するwrapper警告は、MQLのコンパイラー警告ではない。

静的監査は全項目PASS。保護対象51ファイルの変更0、売買4区間の完全同一、初期モード1、SIGNALを見送り審査前に観測する配線、静止表示、CSV29/15列、注文OFFのA/B設定を確認した。独立レビューでも売買の主要5区間一致と因果時刻を確認し、ブロッキング不具合なし。

[画像の3事例](../../reports/qa/w33_htf_wave2_snapshot_20261028/provenance/README.md)はユーザー実行分の元ログから固定抽出した。A54BのH4安値TLはネイティブ足のA/Bに一致。B641の高値TL上抜け後の売り、A54B/C7878の短時間の上抜け後の戻りを区別する。突破の持続性や見送り条件の優位性は未評価で、フィルターを追加していない。

次のネイティブ確認：

- 初期モードで①・暫定②・下位足準備だけでは色付き線が出ず、SIGNAL時に初めて固定される。
- 発注拒否シグナルも取得し、価格取得不能時は②極値fallbackを明示する。
- モード0では①確定イベントで取得し、①延長開始で旧線の監視を止める。
- 固定時刻以降の線・A/B/C・小印と大印が読め、過去の線の元点が後から動かない。
- 出力29/15列とタイミング25チェックの実行結果、同設定の売買履歴一致、速度を確認する。

今回はv1.96 EA、MT5、テストスクリプトを起動していない。実機結果を先取りせず、ビルド・静的監査・過去ログの価格照合を分けて報告する。

[仕様と設定](../../docs/validation/wave33-htf-wave2-snapshot-v196.md)
