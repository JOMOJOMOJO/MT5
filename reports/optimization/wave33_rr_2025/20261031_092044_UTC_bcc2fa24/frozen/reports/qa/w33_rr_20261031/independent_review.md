# Wave33 v2.01 RR可変化・固定入口観測の配線レビュー

判定：**STATIC_WIRING_PASS / NATIVE_PENDING**。EA・MT5をこのレビューでは起動していない。コンパイル、native同等性、出口の利益改善は別の確認とする。

## 対象と比較

- 新EA `mql/Experts/Wave33RewardRatioVerifier.mq5` と旧 `Wave33OppositeConflictVerifier.mq5` を比較。
- 新しい `RewardRatioExecution.mqh`、`RewardRatio.mqh`、固定入口の `FixedEntryRRObserver.mqh` と自己テストの配線を確認。
- 入力は80個。旧78個に、観測ON/OFFと凍結CSV名を追加。
- 旧EAの28個のトップレベル関数のうち20個はテキスト同一。変更は `RunInputHash`、`Plan`、`Panel`、`Config`、`OnInit`、`OnTick`、`OnTradeTransaction`、`OnDeinit`。

## 確認した内容

1. `Plan` は `W33RewardTarget` で全量TPを算出。発注直前の `RefreshFixedEntry` と、約定終了後の `ReconcileRewardRatio` も同じ純粋関数を呼ぶ。入力RRだけ変更しても発注/約定後に1Rへ戻る旧adapterの問題は新しい配線には残っていない。
2. 実約定後はPositionの加重平均entryと凍結initialSLからRを再計算。既存の約定終了待ち・SL不一致保護・broker確認・到達済み成行決済の順序を保持。RRは有限かつ正値をInitで検証する。
3. 実発注のコメント `W33_FIXED_RR_FILL_DRIFT` と取引callbackの検出が一致し、終了理由 `FIXED_RR_TP_FILL_DRIFT` へ帰属できる。
4. 直近347件の実測request entryとweighted fillの合計694点に対し、Goldのtick=.01/digits=2で旧丸めと新しいRR1丸めを独立算術比較し、差異0。ただしMQL関数やbroker発注のnative再現証明ではない。
5. OnInitは `W33RunRewardRatioTests()`（54項目）と `W33RunFixedEntryRRObserverTests()`（46項目）の失敗で停止する。既存の逆①・H1/HTF関連自己テストも維持。項目数と実行成功は区別する。
6. observerはオプションで既定OFF。OnTickで受け取ったquoteを記録するだけで、OrderSend・候補/入口条件・SL変更へ結果を渡さない。独立したCSVの過去347入口を並行追跡し、native新戦略で後続入口が変化する効果とは分ける。
7. OnDeinitはreadyの有無にかかわらずobserverをCloseする。途中Init失敗でも、既存CSVハンドルとbatch claimを解放する経路がある。
8. RunInputHashにはRRと観測設定が入り、従来のexclusive persistent claimも維持。最適化の並行passで同名CSVを上書きする設計ではない。ただし大量passのファイル量は別途制限が必要。

## 観測の限定

- 凍結CSVの15列にはsymbol列がないため、固定入口診断は保存元のXAUUSD+にrunner側で限定する。別銘柄・気配値全銘柄で同じ347入口CSVを使うことを有効な比較とは扱わない。通常の可変RR EAは観測OFFのまま別銘柄で使える。
- activationは`entry_msc`以後の最初の観測tick。同じmillisecondに複数tickがある場合、実約定との内部順序をtimestampだけでは証明できない。`activation_lag=0`だけで完全同一経路と主張せず、RR1のnative参照との時刻・価格残差も確認する。
- SL/TP到達を実行可能quoteから判定する観測であり、brokerの約定価格ではない。出口が変わった場合のswap/feeは再推定せず、`CHANGED_EXIT_COSTS_UNVERIFIED`を明記している。利益改善の採用根拠はこのproxyだけでは足りない。
- observerの合成46項目は数値parser/target/hitの検査であり、CSV全読み込み・ファイルI/O・tick全経路をnativeで実行済みという意味ではない。
- 同じ凍結入口の経路診断と、変更された保有時間・後続候補・数量を含むnative EA全体の結果を混ぜない。

この静的レビューで未解決の配線上の阻害事項は見つからなかった。native自己テストとRR1再現・固定347件の全数完了/打切り・品質は実行後に確認する。
