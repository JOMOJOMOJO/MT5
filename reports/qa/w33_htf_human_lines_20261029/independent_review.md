# v1.99 H1/H4 Human Lines 独立レビュー

判定：**PASS_STATIC_AND_OFFLINE_REFERENCE / NATIVE_PENDING**。

本レビュー担当は MetaTrader、EA、テスター、注文を起動していない。新しい MQL 実装の実行結果、ネイティブチャートの見え方、取引結果の一致、収益性は未確認である。

## 一般的な線の引き方との整合

[StockCharts Trend Lines](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/trend-lines) は、上昇線を切り上がる安値、下降線を切り下がる高値で引き、2点を候補・3点を確認として扱う。また点の間隔、急すぎる傾き、無理に線を作らないこと、スパイクを除く内部線という別方式も説明している。

[Charles Schwab](https://www.schwab.com/learn/story/filtering-market-using-technical-analysis) も上昇の安値・下降の高値と、値動きを囲うチャネルを説明している。

新しい外側TLの方式は、このうち「山谷のヒゲ先を使う外側線」の再現可能な一方式として妥当。裁量トレーダーの唯一の正解や、上記資料が保証する利益条件ではない。strict 2/2、直近12点、既定5本、5% ATR は本実装の固定仮定であり、一般に一意に定まる標準値ではない。

## 確認した実装契約

- 旧 v1.98 と新 v1.99 の `Plan`、`HandleSignal`、`SubmitFixedOrder`、`OnTradeTransaction` など、16個の実行・注文経路関数のソースが一致。新規 observer に注文・エンジン変更呼び出しがないことも確認した。これは静的な経路一致であり、同一tickのネイティブ売買結果一致を実行確認したものではない。
- v1.99 の起動条件は W2 capture のみ、H1 breakout wait=false のみ。`WaveEvent` は `SIGNAL` かつ W2の確定・known条件を満たす時だけ固定描画を作る。①イベントだけでは新たな線を描かない。
- A/Bはネイティブ足の開始座標と実際の高安。起点の時点にヒゲ先が発生したとは主張しない。実体保持は open を bar.time、close を closed_at の線と比較する片側条件であり、実体の完全に反対側に浮く線を通さない。
- 右側の足が閉じるまで pivot は使わない。第三接触も別の確定同側pivotと5本以上の間隔が必要。突破認識以降に初めてknownになった点は、突破前の第三接触にしない。
- 突破は終値とその終値時刻の線で判定する。認識時間 `broken_at` と元足 `break_source_time` を分け、遅いbootstrapから昔の認識時刻を捏造しない。初めて認識した突破状態はregistryに保持する。
- ATR14は **14本のTrue Rangeの単純平均**。一般のWilder再帰ATRと同一とはしない。許容幅は `max(tick_size, 0.05 * current ATR14)` で、Feed時点の既知prefixで過去形状・接触を再評価し、②でその時点の結果を固定する。
- トレンド線は現役、3点以上、接触数、A/B間隔、Bの新しさで選ぶ。両方向を観測するので、ロング表示時にも下降抵抗線が残る。
- チャネルのCはA/B間の外側反対pivot。平行側のA/B値は移動後の架空市場値として扱わず、実際の基線A/BとCを記録する。接触・突破品質は基線からの継承であり、平行側独自の3接触確認とはしない。
- 線・出典ラベルは②の固定スナップショット。専用displayに毎tickのObjectMoveやラベルLayout呼び出しがない。既存の突破マーカーは別の観測処理として残る。

根拠コード：

- [HTFHumanCore.mqh](../../../mql/Include/Wave33Visual/HTFHumanCore.mqh)
- [HTFHumanObserver.mqh](../../../mql/Include/Wave33Visual/HTFHumanObserver.mqh)
- [HTFHumanDisplay.mqh](../../../mql/Include/Wave33Visual/HTFHumanDisplay.mqh)
- [HTFHumanSelection.mqh](../../../mql/Include/Wave33Visual/HTFHumanSelection.mqh)
- [Wave33HTFHumanLinesVerifier.mq5](../../../mql/Experts/Wave33HTFHumanLinesVerifier.mq5)

## 独立した保存足参照

[verify_htf_human_lines.py](../../../tools/wave33_visual/verify_htf_human_lines.py) を実行した。入力は保存済みネイティブH1/H4足であり、新しいv1.99の出力ではない。時点は broker-clock 2025-01-20 19:30 と 2025-03-12 10:08 の2つ。各時点・各足で支持/抵抗を1本ずつ、計8本の参照選択を保存した。

**42検査 PASS**：20個の静的契約、4時点のデータcoverage・未来prefix不変・価格平行移動・ロング/ショート反転対称・出典の時間利用可能性20検査、H1/H4それぞれのcoverage外データ拒否2検査。

最初に選んだ2025-04-29は元足の末尾2025-04-01を超えていた。検査準備中にこの問題を発見し、古い足からの外挿を正常なスナップショットとして扱わないcoverage gateを追加した。最新のclosed_atからTF1本より離れた観測はUNAVAILABLEとして線を返さない。入力CSVは変更していない。

- [独立参照JSON・42検査と入力ハッシュ](independent_reference.json)
- [8本の参照選択CSV](independent_reference_selected.csv)

この参照モデルは **現在の許容幅で一括評価した幾何モデル**。MQLのFeedごとの変動ATR、最初の認識時刻、不可逆の突破registryを完全に再演していない。したがって同モデルと新MQLの線選択・突破状態の完全一致を主張しない。保存足のclosed_atはavailabilityの代理であり、新EAが実際に観測したknown_atではない。UTC変換も未検証。

## 残る限界と次の確認対象

1. 人が選ぶ主要な山谷はstrict2/2とは限らない。急角度、極端に長い間隔、内部線、価格帯としての水平抵抗、ニュース由来のスパイクは今回すべてを再現していない。条件を満たす線がなければ水平線へfallbackし、無理にTLを捏造しない。
2. A/B最小間隔はコード上 `left+right+1` で、既定2/2なら5本。追加接触の最小間隔は固定5本。入力を変えた時も全条件が同じ数字になるわけではない。
3. チャネルは両方向のTLからBが新しい側を1組選ぶ。このため突破済み基線の旧チャネルが残ることがある。旧線は灰色破線と基線由来の状態で区別する。平行側単独の接触・突破は今後の別仮説。
4. 約定条件を変えない観測変更なので、この段階で収益改善やバックテスト上の優位性は主張しない。ネイティブselftest、元点の実足一致、②で初めて描くこと、M1/H1/H4でA/B/Cが見えること、同条件の注文結果一致は、ユーザーが次にテスターを起動した後の未完了QAである。

今回の独立レビュー担当によるEA/テスター起動：**なし**。
