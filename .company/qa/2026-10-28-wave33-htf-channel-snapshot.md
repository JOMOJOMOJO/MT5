# Wave33 v1.97と線・勝敗診断のQA

Status: BUILD_STATIC_PASS / OFFLINE_ANALYSIS_CHECK_PASS / NATIVE_VISUAL_PENDING / NO_FILTER_PROMOTION.

依頼はH1/H4平行線を含む表示、およびエントリーからの値動きと線の位置の分析。v1.97を別EAとして追加し、②SIGNAL時の固定表示に注目線＋成立した平行チャネルの両側を含めた。

## 実装

[ビルドと静的監査](../../reports/qa/w33_htf_channel_snapshot_20261028/build/source_audit.json)は18項目PASS。旧ソース・バイナリ・設定67ファイルの変更0、売買4区間の完全同一、全線シグナルcontext保持、29/15列、注文OFF・ペアONのA/B設定を確認。EAと選択runnerは各エラー0・警告0。14合成チェックはコンパイルと呼出し配線のみで、native実行はしていない。

rootが選択policy・observer・displayを読んで、因果時刻、最大3本、同形TLのalias、ペア両側の元足照合、A/B/C共通説明の重複抑制を確認した。実機で文字の可読性と境界ペアが見えることは未検証。MetaEditor実行とMT5テスター実行を混同しない。

## 分析

[全結果](../../reports/backtest/analysis/wave33_htf_channels_20261028/README.md)。USDJPYネイティブ17件と、XAUUSD+のM1経路100件を別々に扱った。ネイティブ38約定→17ポジションの会計、991再構成線、117チャネルペア、30ポジションの53経路を別計算で照合しPASS。[照合JSON](../../reports/backtest/analysis/wave33_htf_channels_20261028/independent_audit.json)。

H1チャネル内42件が11勝31敗・平均−0.456R、売買方向側の外21件が12勝9敗・＋0.352R。H4は同じ傾向ではない。14比較の勝率検定をHolm補正すると有意な条件0。H1内を除いた単純除外集計も、勝ち11件を除き残り平均＋0.012Rに留まる。診断から売買禁止へ昇格させない。

再構成のネイティブ比較は262/266線で形状・既知時刻一致。残り4線は輸出前の元点または左側履歴不足。H4欠測58件、OHLC接触候補、Bid/Ask差、30分生存者の偏り、生成ティックの制約を明示した。最初のoffline経路集計でpandasのmicrosecond整数をnanosecondとして扱う不具合を検出し、明示的ns正規化へ修正して全経路を再集計した。修正後、別のPython calendar計算による53経路照合で一致した。

30事例のPNGと集計図を生成。比較図と勝ち・負け・長時間保有の3例を開いて表示を確認し、画面外の線の入口価格とR距離を右欄へ追加。MT5のスクリーンショットとは表現しない。

次のnative確認：②SIGNAL時にペア同時描画、元点照合失敗時の抑止、alias、固定文字、false設定で旧表示、表示有無と発注履歴の一致。今回はEA/MT5/テスターを起動していない。

[操作・線の定義](../../docs/validation/wave33-htf-channel-snapshot-v197.md)
