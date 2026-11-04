# Wave33 v2.00 確定逆①の競合を双方見送る

ユーザーが2026-10-31に[固定比較案](../../knowledge/experiments/2026-10-30-wave33-opposite-conflict-proposal.md)の実施を指定。v1.99と共有Engineを変更せず、`Wave33OppositeConflictVerifier` / `OppositeConflictEngine.mqh`へ分離する。

## 条件と時点

`InpSkipBothConfirmedOpposite=true`なら、同じ銘柄・同じ上位/下位足ペアで、LONG/SHORTの①終点がどちらも確定し、両方有効、両方未発注である時に双方を終了する。①の延長追跡中、頂点未確定、失効済み、発注試行済み、約定済みは対象外。注文拒否後も「発注試行済み」を候補ごとに保持する。新ルールに線の交差や価格帯の重複率は使わない。

判定は受理した下位足の`Feed`で、両方向のTriggerとLowerStructureをすべて更新した後、Drain/注文の前に一括実施する。上位足更新直後には判定しない。同じ確定足の下位側で失効する候補を先に競合扱いしないためである。ここでいう有効性は、この更新完了時点の状態である。

同じFeedでSIGNALが先に生成されていても、競合で失効した候補はHandleSignal冒頭で遮断する。元のSIGNAL観測は台帳へ残し、`SIGNAL_CONFLICT_BLOCKED`を追記し、注文計画・発注へ進めない。未来に生じた逆①で過去注文を取り消したことにはしない。

既存の端点接続除外は従来のタイミングと条件のままON。こちらは逆側が頂点未確定でも働くことがあり、新ルールの「確定した双方」を条件に置き換えない。旧接続用の共有点メタデータを新ルールで捏造しない。

## 証跡

双方の`OPPOSITE_W1_CONFLICT`には相手を含む両IDと判定フェーズ、各snapshotには①の元点・終点・確定known時刻を保存する。双方に同じ理由`OPPOSITE_CONFIRMED_W1_CONFLICT`の`INVALIDATE`を残す。CSVの行順が観測順であり、時刻が同一でも行順を捨てない。未発注候補を終了して両方向のレーンを空け、次の新しい構造から再開する。

## 固定比較

[年間PLAN](../../reports/backtest/runs/wave33_opposite_conflict_2025/PLAN.md)を先に凍結する。XAUUSD+、2025年、M5→M1、全数量固定1R/元SL/24h。OFF/ONは新入力だけを変更し、部分利確・SL追従・逆①後の利益決済・TP延長等はOFFを維持する。H1/H4の観測はv1.99を継承し、新しいトレンドライン条件を混ぜない。

旧年次データと同じ履歴・ティック・terminal/metatesterのSHAを要求する。銘柄フォルダは前回実行で選択キャッシュが更新されていたため、旧準備時のフォルダ全体一致を主張しない。[復旧監査](../../reports/backtest/runs/wave33_opposite_conflict_2025/symbol_snapshot_recovery_evidence.json)で完了済み旧OFF/ON双方の銘柄DB2件の一致を確認し、保存済み旧OFFの現時点の全フォルダを新OFF/ONへ同じハッシュで凍結する。旧実行の契約値とnative OFF成績の一致は完了後の別監査とする。

費用、残存/除外/新規取引、失った勝ち、除いた負け、R/DD/連敗、元候補への帰属を完了後に照合する。2025年は既検討期間であり、新OOSとは呼ばない。現行の休場をまたぐ24h決済例外も固定する。

コンパイル・静的検査とnative実行を区別する。76項目の純粋MQL自己テストはテスターOnInitで実行し、失敗時は起動を拒否する。実行ログを読むまで成功と記録しない。起動後はユーザーの終了連絡までポーリング・収集・解析しない。
