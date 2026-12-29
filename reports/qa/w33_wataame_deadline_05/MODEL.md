# 期限判定の経路と合成イベントの範囲

## 現行経路

[Wave33MaturityOneR](../../../mql/Experts/Wave33MaturityOneR.mq5) → [BothOneR](../../../mql/Experts/Wave33BothOneR.mq5) → [Current](../../../mql/Experts/Wave33Current.mq5#L276) が取り込む **DayTradePartialStops.mqh** が対象。前回の費用資料で参照した DayTradeExecution.mqh は旧版の同種処理であり、現行版の直接の根拠は以下に訂正する。旧成果は変更していない。A・ABは3c654290、条件3はa35c992fのラッパーとCurrentを各jobのSHA256に照合（LF/CRLF差を許容）。両時点のPartialStopsとPartialExecutionは現行と改行正規化後一致。ビルドした全依存関係やバイナリの同一性までは保証しない。

| 処理 | 参照行・確認した条件 |
|---|---|
| 受理と起点 | [Current 1315–1353](../../../mql/Experts/Wave33Current.mq5#L1315) はシンボル、magic、既知dealを確認。position IDで検索し、未対応の新規は末尾のpendingへ対応。初回は最小のDEAL_TIME_MSC。複数pendingや遅延通知は実ログで未検証。 |
| Tickの順序 | [1265–1308](../../../mql/Experts/Wave33Current.mq5#L1265) は初期化済み、分更新時に上位足更新、範囲決定、DayTradeReconcile、ManageDayTradeTimeExits、確定足処理、再選択の順。分内の早期returnには保有数0が必要。期限は分更新だけに限定されない。対象経路にOnTimerなし。 |
| 所有確認 | [261–275](../../../mql/Experts/Wave33Current.mq5#L261) は0件なら走査なし、1件で識別子が一致すれば直近レコード、他は全走査。[404–420](../../../mql/Experts/Wave33Current.mq5#L404) は(symbol, magic, identifier, 方向)を照合。送信前にもticketで再選択。 |
| 時刻 | [PartialStops 170–180](../../../mql/Include/Wave33Visual/DayTradePartialStops.mqh#L170) は有効気配、所有、初回時刻が必要。気配msが初回＋86,400,000以上で期限到達。週末前決済は無効。[イベント出力](../../../mql/Include/Wave33Visual/DayTradePartialStops.mqh#L49)のmsは再取得気配、raw_dealsは約定時刻。前者はコールバックの到着順時計ではない。 |
| 取消と決済 | [181–202](../../../mql/Include/Wave33Visual/DayTradePartialStops.mqh#L181) は残注文の取消を優先。取消ログのacceptedは送信真偽だけなので取消確定に使えない。競合・pending・再試行待ちは見送り。残数量を買い保有ならBid、売り保有ならAskで反対売買。OrderCheck偽・送信偽・非受理は秒時計＋2。 |
| 応答 | [153–168](../../../mql/Include/Wave33Visual/DayTradePartialStops.mqh#L153) と [Current 1315–1327](../../../mql/Experts/Wave33Current.mq5#L1315) は要求IDで照合。DONE / DONE_PARTIAL / PLACED を受理。非受理は待機を解除して＋2。受理時にresult.orderを再代入。 |
| 照合と終了 | [124–151](../../../mql/Include/Wave33Visual/DayTradePartialStops.mqh#L124) は注文番号、未処理注文、履歴終端状態、実行済み量と通知済み量を確認し、残数量の再要求は＋1。[234–243](../../../mql/Include/Wave33Visual/DayTradePartialStops.mqh#L234) は決済イベント出力**後**に全量ならpending解除。CLOSED行のpending=trueだけで停滞としない。 |

[MQL5 TimeCurrent](https://www.mql5.com/en/docs/dateandtime/timecurrent) のテスター時計は履歴に基づく。[OnTick](https://www.mql5.com/en/docs/event_handlers/ontick) は気配ごとの完全な受信証明にはならない。[OnTradeTransaction](https://www.mql5.com/en/docs/event_handlers/ontradetransaction) の到着順は保証されない。[OrderSend](https://www.mql5.com/en/docs/trading/ordersend) のtrueだけで完了を判定できない。[MqlTradeResult](https://www.mql5.com/en/docs/constants/structures/mqltraderesult) と[応答コード](https://www.mql5.com/en/docs/constants/errorswarnings/enum_trade_return_codes)の説明からも、今回のテスターで残数量あり・受理済み・注文番号0が継続することまでは証明できない。

## 再試験した範囲

- [旧DayTrade](../w33_daytrade_20261026/README.md) では純粋判定52項目合格。[境界](../../../mql/Include/Wave33Visual/DayTradePolicyTests.mqh#L38)はD−1、D、D＋1を含む。native全体は注文fixtureの失敗を含み不合格。
- [旧部分決済QA](../w33_daypartial_20261026/README.md)の純粋判定98/98、native 41/41は[人工的に時刻を進めたfixture](../../../mql/Experts/tests/Wave33DayTradePartialHarness.mq5#L152)で拒否後の再試行と期限決済を含む。実際の長期無気配や現行高速化後の全経路を網羅しない。[条件3の旧QA](../w33_wataame_h1_01/results.txt)は入口比較が中心。
- [変換処理](../../../tools/wave33_continuation/deadline_qa/replay.py)は上記のうち7関数をソースから抽出し、参照渡し・型・初期化・変数スコープ等をC#に変換。[アダプター](../../../tools/wave33_continuation/deadline_qa/adapter.cs)がOnTickの範囲検索→照合→期限判定を模倣。API、時刻、履歴、通知順、取引数量、許容差、注文登録は代替実装。識別子は小さなテスト用整数。外側のOnTick、全取引コールバック、実ティック、ブローカー側の処理順は実行しない。
- 変換時に参照渡しのticket未初期化（CS0165）、模擬状態の既定値未代入（CS0649）で失敗。アダプターの初期値を明示し再実行。[22確認](model.csv)はモデル内の期待した状態と一致。停滞が再現した場合も確認成功に含むため、実運用合格の意味はない。

## 最小再現と反証

1. 1 lot保有でDに達し、期限要求をDONE_PARTIALとして受理。通知前の決済量0を保存する。
2. 0.4 lot決済を通知し残0.6 lot。対応する要求結果にも注文番号0を与える。送信直後に番号80があっても、その後の受理コールバックで0に置き換わる分岐も試した。
3. 2秒後、1時間後に有効気配を与えても、番号0のため履歴照合を通らず、pendingのため再送もない。これは仮定した通知列での待機継続。通知の途絶や実際の注文状態は証明していない。
4. 反証例は全量決済通知で解除、または有効番号・終端履歴・数量整合を後から与えて＋1秒後に残量だけ再送。遅延通知を無視した強制再送は二重決済を招き得るため提案しない。

実装上の別相談に移るには、対象構成で部分約定が可能であり、実際に注文番号が補完されず、既存注文が終端し、残ポジションの所有・取引可能な気配・未処理要求なしを同時に確認する必要がある。今回の受理は各条件1件で全量、ほかは拒否で再試行。番号0停滞の兆候なし。最初の執行可能時点は、期限前後の全イベント順、所有状態、取引可否、気配と要求IDの対応が不足し不明で停止。
