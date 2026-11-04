# Wave33 v1.94 HTF breakthrough readability QA

Status: BUILD_PASS / STATIC_REVIEW_PASS / NATIVE_RUNTIME_PENDING / NATIVE_VISUAL_PENDING.

依頼はM1で上位足のトレンドライン突破を見やすくすること。原因は、旧版が突破をCSVだけへ記録し、線を同じ細さで最大12本描いたこと。別EAと別observerを追加し、旧v1.93の資産は維持する。売買条件は追加しない。

証拠：[bundle](../../reports/qa/w33_htf_breakout_20261028/)、[手順と表示仕様](../../docs/validation/wave33-htf-breakout-v194.md)。

## 実施

- canonical compile.ps1でEA・合成Scriptとも0 errors / 0 warnings。EX5のSHA256を保存。
- 既存ソース・EX5・presetの作業前後ハッシュを比較。[source_audit.json](../../reports/qa/w33_htf_breakout_20261028/source_audit.json)。
- 売買Plan・HandleSignal・HTF側のRetests/Snapshotを旧版と静的比較。HTFの終値突破ロジックは描画呼出し追加以外同じ。
- M1閉足判定→HTF Feedの順序、known_at条件、起動時の除外、履歴・観測ギャップの除外を静的確認。
- 別担当によるread-only review。重大な因果・売買ゲートの所見なし。指摘されたCSV時間足の混同は、判定時間足・終了時刻の専用列追加で解消。Focus時の水平印省略を仕様へ明記。
- 架空データの表示説明図を描画し目視確認。これはネイティブ描画PASSの代わりではない。

## 実行待ち

共有fixtureは43チェック。合成MQL関数はテスターOnInitとScriptで共有。ネイティブ実行PASSはまだない。

|ケース|期待する観測|
|---|---|
|M1上抜け→H1上抜け終値|小さい水色印と大きい緑印が別時刻に出る|
|M1上抜け→H1終値は戻る|M1の印だけ。H1確定印を偽造しない|
|線の出現時点で既に上側|位置表示のみ。過去の突破を作らない|
|M1/H1同時更新|新H1線を直前M1の判定に使わない|
|移動する斜線|足の開始・終了それぞれの線価格を使う|
|線の差し替え|過去印と凍結線のID・時刻・形状は動かない|
|週末・欠損・起動|ギャップ／初回の偽突破なし|
|下抜け|上抜けと対称の小印／大印|
|同じ時刻の複数ライン|印をグループ化、全線IDはCSVに残る|
|8組超、同じslotの再利用|古い順に削除し、共通文字配置を強制更新|
|縮尺・スクロール・密集|文字が参照点を指す。実機目視で重なりを確認|

MT5/EA/Scriptは本作業で起動していない。ユーザーの「EA/テスト起動後は停止し、声掛けを待つ」運用を継続する。
