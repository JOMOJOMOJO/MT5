# Wave33 v1.97：TLと平行チャネルを一組で表示

新規EAは [Wave33HTFChannelSnapshotVerifier.mq5](../../mql/Experts/Wave33HTFChannelSnapshotVerifier.mq5)。v1.96までの既存EAを保存し、売買Plan・HandleSignal・FeedClosed・逆①決済は同一。新しい見送り条件や決済条件は追加していない。

## 初期表示

`InpHTFChannelPairs=true`。②転換SIGNALの公開時に、その時点で使えるH1/H4の線を固定する。各時間足で従来の価格に近い斜線を残し、成立しているチャネルの基線・平行線をセットで追加する。最大3本/時間足。同じ幾何形状のTLとチャネル基線は統合し、`CH基線/TL` と説明・aliasを残す。単なる二重線・同じ説明の重なりを減らす。

H1は金色、H4は空色。チャネルの基線と平行側を区別し、A/Bは本当の元高安、Cは幅を決めた反対側の高安。ペアで共有する元点と長い説明は一度だけ表示する。平行側には短い `CH平行 C` の表示を置く。線や元点説明の位置を毎tickで動かす処理は追加していない。

チャネルは、上昇する確定安値2点または下降する確定高値2点を基線にし、その2点の間にある確定済みの反対側pivotの最大距離で幅を決める。両条件がある場合は新しい終点の側を選ぶ現行Coreの規則を維持する。人が自由に引くすべてのチャネルを再現する定義ではない。必要な点がなければ作らない。

元足をネイティブCopyRatesで確認する初期設定はON。選択したペアの片側が照合失敗した場合、Focusモードでは両側の描画を止める。片側だけを成立したチャネルとして見せない。ログには失敗を残し、売買を禁止する理由にはしない。

## 設定

|入力|初期値|意味|
|---|---|---|
|`InpHTFChannelPairs`|true|Focusの線に成立したチャネルの両側を追加|
|`InpHTFFocusView`|true|注目線＋ペア。falseでは全線表示|
|`InpHTFCaptureMoment`|1|②転換SIGNAL時。0で①確定時へ切替|
|`InpReadableLabels`|false|従来の動的文字配置OFF|
|`InpHTFVerifySourcePoints`|true|実際の元足を照合|
|`InpHTFWaveSnapshotHistory`|3|保持するセットアップ・改訂の組数|

`InpHTFChannelPairs=false` では従来のFocus選択。線が成立しない場合も元の注目線だけになる。取得イベントより前の②極値へ遡って有効線を描かない。初期480表示足の観測期限、セットアップ終了時の監視停止はv1.96と同じ。

M15→M5は [A診断設定](../../presets/wave33/Wave33HTFChannelSnapshot_v197_A_DIAGNOSTIC.set)、M5→M1は [B診断設定](../../presets/wave33/Wave33HTFChannelSnapshot_v197_B_DIAGNOSTIC.set)。両方とも注文OFF。テスターでは `dev\mql\Experts\Wave33HTFChannelSnapshotVerifier` を選ぶ。

`SIGNAL_LINE_CONTEXT` と `SIGNAL_CHANNEL_CONTEXT` はFocusに関係なく全線をCSVへ残す。描画で重なったTLを統合した場合も、固定線detailに元のfocus line IDと統合aliasを残す。

## 確認状況

EAと選択テストrunnerはfresh compileで各0 errors / 0 warnings。14個の純粋な選択チェックをtester OnInitへ接続。旧版67ファイルのSHAを保護し、売買4区間と全線context出力の本文同一性を確認。[静的・ビルド監査](../../reports/qa/w33_htf_channel_snapshot_20261028/build/source_audit.json)。テストrunner/EAの実行、実機表示・速度・発注履歴一致は未確認。

[既存ログでの勝敗分析](../../reports/backtest/analysis/wave33_htf_channels_20261028/README.md)は、入口の位置関係と保有中の横断を分離した診断。H1チャネル内に弱い群が見つかったが、別期間未検証・多重比較後の有意条件0のためフィルターは採用していない。
