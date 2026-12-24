# 現行のWave33

**Wave33Current v2.07** は構造足の安値・高値更新を作った波の起点を突破したときに①候補を認識する。標準設定では②の調整中に下位足の山2点・谷2点を確認し、転換を示す終値突破を待つ。発注時に①終点まで1R以上あれば、元のSLと同じ値幅のTPで全量を取引する。

MT5で `dev\mql\Experts\Wave33Current` を選ぶ。ファイル名に `v205` を含む既存の3プリセットを v2.07 用に更新した。動画の判定を追うときはビジュアルモードを有効にし、下位足を表示する。旧設定の `InpLowerRecognition=2` で起動すると、EAは有効値に `1` を使い、その旨をログに記録する。

- M5で①を判定し、M1で入る設定。[ビジュアル表示あり](Wave33Current_v205_B_M5_M1_VISUAL.set)・[描画なし](Wave33Current_v205_B_M5_M1_TEST.set)
- M15で①を判定し、M5で入る設定。[ビジュアル表示あり](Wave33Current_v205_A_M15_M5_VISUAL.set)

標準の `InpFixedOneRWithWave1Room=true` では、初期SL幅を1Rとし、買いは①高値まで、売りは①安値まで1Rちょうどでも発注対象になる。TPは約定価格を基準に1R。spread/元SLが3.05%を超えた場合のrisk予算は0.5倍。元SL固定・全量決済・24hの保有上限を使用する。発注はテスター内で行う。

旧ロジックの運用成績と新仕様での約定は個別に評価する。[仕様と確認範囲](../../docs/validation/wave33-current-v205.md)

## 別のWindows PCで再開する

Git LFSを導入し、MT5の「ファイル → データフォルダを開く」から `MQL5\Experts` に移動する。新規環境では以下のコマンドで研究ブランチを取得する。過去の大きなLFS資料は必要になった時点で取得できる。

```powershell
git lfs install
git -c filter.lfs.smudge= -c filter.lfs.required=false -c filter.lfs.process= clone -c core.longpaths=true --single-branch --branch research/wave33/2026-10-28-wave2-line-snapshot https://github.com/JOMOJOMOJO/MT5.git dev
Set-Location dev
```

既に取得済みのPCでは、作業をコミットした状態で `dev` から次を実行する。

```powershell
git config core.longpaths true
git fetch origin
git switch research/wave33/2026-10-28-wave2-line-snapshot
git pull --ff-only
```

MetaEditorで [Wave33Current.mq5](../../mql/Experts/Wave33Current.mq5) を開き、F7でコンパイルする。MT5のストラテジーテスターで上記のプリセットを読み込む。ブローカーの口座設定と相場履歴は各PCのMT5で用意する。

## 分析を再現する

[3年間の集計](../../reports/backtest/runs/wave33_current_v207_3y/w33_3y_20261206_045802_d01a2/result.json)と[部分利確の検証条件](../../docs/devlog/2026-12-24-wave33-apex-after-one-r.md)を参照。Python 3.11とpandas 3.0.1で、リポジトリ直下から `python tools/wave33_continuation/apex_after_one_r.py` を実行すると、保存した1分足と約定データから試算を再生成できる。

保存済みのティック観測を集計するには `python tools/wave33_continuation/apex_after_one_r.py --collect` を実行する。MT5を起動せずに[比較結果](../../reports/backtest/runs/wave33_current_v207_3y/w33_3y_20261206_045802_d01a2/apex_after_1r/native_summary.json)を再計算できる。部分利確は観測用の試算で、現行EAは全量を固定1Rで決済する。

過去の最適化で使用したCSVが必要な場合は `python tools/restore_wave33_inputs.py` で114ファイルを元の場所に復元する。約7GBの空き容量を使い、既存ファイルと展開データのSHA-256を照合する。古い記録の絶対パスは実行当時のPCのもの。口座別キャッシュのファイル名は一部の記録で `ACCOUNT` に置換した。過去のLFS資料は `git lfs pull` で取得できる。
