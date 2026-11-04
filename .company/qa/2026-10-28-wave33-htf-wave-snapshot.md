# Wave33 v1.95 固定環境線・元点のQA

Status: BUILD_PASS / STATIC_CSV_PASS / HISTORICAL_PROVENANCE_PASS / NATIVE_VISUAL_PENDING / PERFORMANCE_NOT_MEASURED.

依頼は①出現時点の線、静止文字への変更、H1安値TLの本当の元2点の確認。既存EAを保護して新規EA/observer/display/CSV quote helperを追加した。売買ルールの採用・損益最適化は行わない。

## 根拠

- [画像の対応ログと固定抽出](../../reports/qa/w33_htf_wave_snapshot_20261028/provenance/証拠.md)。線ID34503E62B0595B98、A=2025.01.13 15:00/156.911、B=20:00/157.295。2点既知23:00。
- M15各4本の完全な集計10時間で左右2本比較・線の価格を独立照合。H1独立エクスポートではないため、照合の限界は証拠に記す。
- [図](../../reports/qa/w33_htf_wave_snapshot_20261028/h1_low_source_case.png)は上記データからの照合図。MT5の実画面ではない。
- [source_audit.json](../../reports/qa/w33_htf_wave_snapshot_20261028/source_audit.json)に保護44件、Plan/HandleSignal/FeedClosed/逆①処理の一致、①フック、静止描画、元点照合、29/15列、CSV往復、ビルドSHA256を保存。
- fresh MetaEditor compile 0 errors / 0 warnings。最初のlong→datetime警告2件は明示castで解消して再build。
- 独立read-only review：重大な修正必須所見なし。固定窓の期限を明示する指摘を仕様・ツールチップへ反映。

CSVは旧raw行の30/32/30列問題を保存。新引用方式について7種の文字列と実例3行をoffline往復。これはnative MQLのファイル出力実行PASSではない。

## 実行待ち

- 両パターンの①確定/延長で同時刻に描画し、後から元点が動かないこと。
- A/BのH1足開始時刻・価格がH1画面と一致し、M1の瞬間の安値時刻と誤認されないこと。
- 片方の元足が未取得なら、嘘の線を描かずUNAVAILABLEとなること。
- 同方向の新しい①、改訂、失効、EXIT、固定窓終了で監視が止まること。過去線は歴史表示として残ること。
- H1/H4の元点・チャネルC・固定の3/4行文字がM1で読めること。
- 静止文字OFF/ON、描画OFF/ONで取引履歴が一致すること。
- 実際のCSVで29/15列を再確認し、同一区間の処理時間を比較すること。

今回は既存実行ログの読み取り・抽出とMetaEditor buildのみ。新EA/テスターは起動していない。ユーザーの起動後停止の運用を継続する。

[仕様・設定](../../docs/validation/wave33-htf-wave-snapshot-v195.md)
