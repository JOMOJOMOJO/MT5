# Wave33 v2.01：RR入力対応と二条件のMT5最適化

2026-10-31。ユーザーの「実施して。MT5でRRや他の入力も最適化できるか」に対し、まず[前の一条件案](../../../knowledge/experiments/2026-10-31-wave33-exit-review-next.md)を実施可能にする。RR1.2が最適と分かったわけではない。

## 固定する範囲

- 新規 `Wave33RewardRatioVerifier` v2.01。旧EA/Include/preset/結果は保持する。
- XAUUSD+、M5→M1、2025.01.01〜2026.01.01、Model4、5000USD/lev100、比較用risk1%。Bybit履歴時刻のUTC対応は未確認。
- **実際のMT5 `Optimization=1` 全探索で2passのみ**。`InpRewardR=1.0||1.0||0.2||1.2||Y`。他の79入力に最適化フラグを付けない。
- v2.00の競合見送りONを共通維持。初期SL、入口、部分利確OFF、追従OFF、逆①後利益決済OFF、TPの①への延長OFF、24h上限等を同じにする。
- `OptimizationCriterion=0`（BalanceMax）は表示上の順位付けに使うだけで、採用基準ではない。2passの全結果を残す。`ForwardMode=0`。既に見た2025年を新OOSやforwardと呼ばず、2026保護期間を開かない。

RRは発注時だけでなく、実際の加重平均約定後のTP再調整にも適用する。表示値だけRRを変えてnativeTPが1Rへ戻る実装を防ぐ。初期のR分母と元SLは変えない。

## 二つの観測を分ける

1. **EA全体のnative結果**：RRで保有時間が変わり、後続候補・数量も変わり得る。347件を固定した成績とは呼ばない。実約定の手数料・swap・feeを元positionへ合算して監査する。
2. **固定347入口の診断**：前回v2.00 ONの元入口時刻・価格・SL・数量を凍結したCSVを両passへ同一供給する。実行可能なnativeBid/Askの観測で各passのRRへ追跡し、古い実際のTP後もSL/24hまで観察する。後から元SLを越えた反発を勝ちへ戻さない。

固定入口Observerは注文を出さない価格経路の診断であり、broker約定そのものではない。元fill時刻がOnTickと一致しなければ最初の以後tickで始め、時差を記録する。quoteでの仮想決済と実brokerfillの差、変更された保有時間のswap/出口費用は未確認なので、価格PnL・既知入口commission・歴史的費用・cost proxyを分ける。1R対nativeの残差を隠さず、347件すべてを決着/未開始打切り/未決済打切りで残す。

固定CSVはXAUUSD+専用なので、このObserverを有効にして別銘柄へ適用するとOnInitで拒否する。通常EAのObserver既定OFFでは銘柄共通のRR入力機能を維持する。

## 凍結・起動

`prepare.ps1` はQA deploymentと全SHA、80入力の唯一の最適化範囲、347CSVの15列/全IDを検査する。前回v2.00のHCC/TKC集合とterminal/metatester SHAを要求する。銘柄DBの歴史的基準は**v2.00起動前に凍結されたファイル別SHA**であり、完了後のruntimeに残る現在値を基準にしない。`reference.status.symbol_snapshot_audit.database_files` と、同じbatchの元の `symbol_snapshot_audit.json` の名前/件数/SHAが一致することを先に要求し、新しいソースの `symbols-*.dat` をその凍結値と厳密照合する。選択cacheを含む現在の保存済みソース全フォルダは、新規一意runtimeへそのまま凍結する。

初回準備は新runtime作成前に、完了後のv2.00 runtime DBと保存済みソースDBの差で停止した。調べると、ソースは起動前に凍結したDBのSHAと一致し、完了後のruntime側のDBが変わっていた。現在の旧OFF/ON DBハッシュと差分は `preflight_reference_audit.json` とstateへ **OPERATIONAL_POSTRUN_MUTATION_UNEXPLAINED** として記録する。選択cacheだけの更新や契約値への影響がないとは断言しない。初期native契約項目とRR1の個別経済取引の再現は、実行後の別監査まで未確認とする。HCC/TKC・バイナリと凍結PRE-v2.00 DBの厳密一致は緩めない。

専用runtimeは `D:\CodexMT5Wave33RR`、基準port39760。localのみ、remote/cloudはOFF。private口座設定は専用runtimeへだけコピーし、repoには公開用iniと入力・ハッシュを保存する。固定347CSVは一意なFILE_COMMON名へコピーし、既存同名を上書きしない。

`scripts/optimize.ps1` は通常の同期実行と待機を行うため、「EA起動したら停止」というユーザー指示に合わせ、この専用 `launch.ps1 -Execute` でHidden起動し、PID/開始状態を書いてすぐ戻す。起動後はポーリング・収集・解析・追加起動をしない。

## 終了連絡後の回収

`collect_results.ps1` は専用terminalが終了した後だけ手動実行する。全Agentログを探索し、optimization終了、RR/既存自己テスト、RR1.0/1.2の2つだけのconfig、各passのM1/M5全系列SHAと前回年次baselineの一致、固定347全ID・終了summaryを確認してから両方を回収する。HTML単発reportを必須にせず、nativeXMLやoptimization cacheの存在も確認する。binary cacheはprivateに保持し、公開はハッシュのみ。ログ/テキストreportの口座情報を除去する。

費用後R、PF、DD、月/方向、最大連敗、1Rで勝ったのに1.2Rで失う取引、新しい/残る/消えるnative入口、固定cohortとEA全体の差を照合する。少数の大勝・年次最良の一値だけで採用しない。生成tickや不整合の既知制約を保持する。1.2Rが悪ければこの比較を閉じ、既検討月を救済する追加RR探索や複数入力最適化へ自動拡大しない。

仕様確認の一次資料：[MT5最適化](https://www.metatrader5.com/en/terminal/help/algotrading/strategy_optimization)、[起動設定](https://www.metatrader5.com/en/terminal/help/start_advanced/start)。他の入力も技術的に最適化できるが、追加する場合は別の少数固定範囲と検証期間を先に定める。
