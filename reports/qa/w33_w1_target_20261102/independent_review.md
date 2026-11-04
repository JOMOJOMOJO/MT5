# Wave33 v2.02 固定347入口・①手前TPの独立静的レビュー

2026-11-04に、新規 `FixedEntryWave1Observer.mqh`、`FixedEntryWave1ObserverTests.mqh`、`Wave33Wave1TargetDiagnostic.mq5` と凍結cohortを読取確認した。レビュー担当はEA・MT5テスターを起動せず、旧ファイルも変更していない。

判定：**STATIC_WIRING_PASS / NATIVE_PENDING**。静的確認上の阻害事項は見つからなかった。nativeの全数経路、自己テスト実行成功、損益改善はこのレビューで保証しない。

## 目標式と分母

- mode0は同じ実約定入口と元SLを使う全数量1R。mode1はLONGの①高値−buffer、SHORTの①安値＋bufferで、延長と短縮を両方行う。既存の延長専用関数をONにしただけではない。
- bufferは凍結された追加10points・注文時spread・1tickの最大。LONGはfloor、SHORTはceilで①の内側へ丸める。浮動小数点境界の小さな許容だけを適用し、後のquoteで目標を引き直さない。
- 延長/短縮/SAMEは、①目標とtick丸め後の基準1R目標との差を半tickで判定する。実現RRと価格Rの分母は実約定から元SLまで、金額Rの分母は凍結された初期リスク金額として区別されている。
- 347行の独立Python算術ではEXTEND156、SHORTEN190、SAME1。利益側配置・①内側余裕の違反は0。損益ラベルを条件選択へ使っていない。この算術照合はMQL実行そのものではない。

## 因果時刻と入力

- 23列を厳密に読み、ID重複・入力順・非有限値・元SL方向・元native金額/R参照・銘柄point/tick/digits一致を確認する。
- ①known<=SIGNAL known<=実約定millisecondを要求する。旧イベント全347件を独立に照合すると、SIGNAL/ORDER/FILL間で①価格と記録spreadがすべて一致し、①knownはSIGNAL以前だった。従って今回のFILL参照値は、この集団では注文時点に既知の元点・余裕と同値だった。
- ①・bufferを後の相場から選び直さない。未開始・未決着・利益側へ置けない目標は明示的な行/件数として残し、低RRの新規除外、勝手な1R fallback、コホート削除を加えていない。

## EA配線

- 入力はrun tag、cohort file、24hの3つ。テスター内・非最適化・XAUUSD+・M1・24hを起動条件にしている。
- RR54項目と新W1の59項目をOnInitから呼び、失敗時は起動拒否。59はソース上のcheck呼出数であり、native実行済みという意味ではない。
- 同じcohortを `_rr1` mode0と `_w1` mode1へ読み、同じOnTickのSymbolInfoTickを両者へ渡す。観測モジュールにOrderSendや通常Engineへの介入はない。
- 2つ目のOpen失敗・config失敗・OnInit途中の終了でもCloseが呼ばれ、OnDeinitも双方を閉じる。正常終了時は未決着・未開始を残す。
- 旧 `FixedEntryRRObserver.mqh` のSHAはv2.01凍結deploymentと一致していた。

## 残る限定

- 純粋59項目は目標・数値parser・known時刻・到達判定を検査する。CSV全読込、ファイルI/O、全tick経路、最終summary、同一millisecond内の実約定順序まで証明したとは扱わない。
- quoteの存在はbrokerがその時刻・価格で約定できる保証ではない。旧基準1Rの4件は休場明け付近でnative時刻/価格と違った。今回のmode0も旧quote基準との一致と、その4件のnative残差を別々に照合する必要がある。
- `net_cost_proxy` は歴史的費用を据え置く。出口の違うswap/feeは未再推定で、`CHANGED_EXIT_COSTS_UNVERIFIED` と明記している。価格経路差やproxyを実際の全EA費用後損益として採用しない。
- 固定347入口・数量の比較から、変更後の保有時間による後続入口/複利数量を含む通常EAの成績は分からない。既検討2025年と既知の生成/不整合tickの制約も保持する。

helperの古いコメントにある「first executable」は実装上「first observed valid quote」を意味するため、ユーザー向け説明・結果では後者を使う。機能変更を要する阻害事項ではない。
