# Wave33 v2.04：SLTPを保持した条件付きrisk縮小

[固定PLAN](../../reports/optimization/wave33_relative_cost_risk_2024h2_2025/PLAN.md)を正とする。v2.03を保持する別版。ユーザーはrisk半減案の検証を指定したが、通常EAへの採用を意味しない。

## 入口と数量

`InpReduceHighRelativeCostRisk`だけをOFF/ON比較する。両群ともcap ON・RR1・元SL固定・全量決済・24h、他の入口/出口入力は元cap ONへ一致。最終発注前のRefreshFixedEntryで確定したquoteのspread_pointsを、元SLまでのrisk_pointsで割る。

比率>0.0305なら通常のequity×risk率のbudgetを0.5倍、それ以外は同じbudget。budget変更後に元版と同じlot-floorを適用する。最小lot未満のriskを増やすfallbackはなく、理由付き未発注を残す。発注後のspreadや結果で倍率を引き直さない。SLTPの価格計算は元版と同じ。

`*_relative_cost_risk.csv`はrequest-time比率・基準/effective budget・scale・native1lot損失・raw/最終lot・最小/step/最大lot・fill/exitの実risk金額・数量を記録する。ENTRYとEXITの実dealを元positionへ合算し、勝率だけでなくrisk量・lot丸め・未発注・新規/消失入口を照合する。

## 同じ観測費用契約の確認

native broker symbolのswap値を勝手に書き換えない。INIT/preOrder/deal/ENDで、swap mode/long/short/3days/曜日倍率、point/tick/contract/currency/lotとtrade sessionをfingerprint化し、payloadも保存する。同じ期間の2passは元run prefixの排他的FILE_COMMON guardで初期payloadを共有し、一致しなければ初期化失敗にする。guardはOS時計250ms以内、Sleepなし。最初の書き込みもreadbackし、完了前のpartial payloadを受け入れない。

途中のpayload変化はstickyで記録し、新規入口を止める。既存positionのSLTPは変更せず、collectorで比較を拒否する。これは同じ観測契約の確認で、歴史的swap料金の完全再現ではない。commission tierはSymbolInfoで取得できないので、実dealについて、この固定実験で仮定したUSD6/entry lot・exit0・fee0・cent丸めのprofileを別に照合する。不一致は料金体系一般の誤りではなく、今回の比較ゲート未達とする。

## 期間・QA・停止

2025年の2passと、2024年7〜12月の2passを各専用runtimeで実施。別期間でも条件を変えないが、両年は既検討で未検討OOSではない。2024は保存済み月cacheの存在を確認した段階で、実coverage・生成tick等は終了後のjournalで判定する。2026保護期間は開かない。

risk48・cap46・RR54の純粋検査をコンパイルし、EAのOnInitで実行する構成。コンパイル/静的検査とnative成功は分ける。cost guardの実IO/同時起動はnative pending。サブエージェントの使用上限後は親がsource・compile・静的チェックを引き継ぎ、完成版の独立コードレビューが済んだとは表記しない。

必要source・依存include閉包・元compileログ・preset・runner・PLAN/QAを凍結し、旧221資産のSHAを確認する。launcherは2つのHidden terminalを起動してPID/状態を書き、直ちに戻す。ユーザー再開まで監視・回収・解析をしない。

公式仕様参照：[MT5 testerの銘柄・account設定](https://www.metatrader5.com/en/terminal/help/algotrading/testing)、[CustomSymbolSetDoubleはcustom symbol用](https://www.mql5.com/en/docs/customsymbols/customsymbolsetdouble)。今回custom symbolへの移行やGUI設定の非公開format編集は行わない。
