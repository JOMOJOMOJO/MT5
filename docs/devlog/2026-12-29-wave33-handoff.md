# Wave33 v2.11 の引き継ぎ

**現在地**　売買共通の全量1Rで、改善前、A、A＋Bの3条件を比較済み。A＋Bを次の比較基準として保存した。標準化は保留。テスター専用で、実運用への移行や未使用期間での再現確認は行っていない。

## ここまでの作業

| コミット | 作業と判断 |
|---|---|
| `87ed47b1` | [売りだけ8分制限した中断分](../../reports/backtest/runs/wave33_both_1r_20261228/README.md)を626約定から復元。売買の違いを調べるため、次のテストでは両方向とも時間制限を解除した。 |
| `603f6ef5` | [高速化前後の照合](../../reports/backtest/runs/wave33_symmetric_20261229/README.md)で1,480約定が一致。2回の実行を同じ740件として扱う。 |
| `3c654290` | [①と②の分析](../../reports/backtest/analysis/wave33_maturity_20261229/README.md)から2条件を実装。[MT5での比較と差額の内訳](../../reports/backtest/runs/wave33_maturity_20261229/README.md)を保存した。 |

## 別のPCで結果を確認する

リポジトリのルートで以下を実行する。検証環境は Python 3.11、pandas 3.0.1、NumPy 2.4.4。MT5と元端末のログは不要。保存済みの約定と判定から `arm_summary.csv` と `a_to_ab.csv` を再生成する。

```powershell
python -B reports/backtest/runs/wave33_maturity_20261229/compare.py
```

MT5で再実行する場合は [Wave33MaturityOneR.mq5](../../mql/Experts/Wave33MaturityOneR.mq5) をビルドする。既定値はA。[Aの設定](../../presets/wave33/Wave33MaturityOneR_A.set) と [A＋Bの設定](../../presets/wave33/Wave33MaturityOneR_AB.set) は別ファイル。新しい実行には固有の `InpRunTag` と出力先を使う。保存済みの `job.json` の端末パスは検証機固有で、`--collect-maturity` は元のMT5レポート・バイナリ・共通フォルダのログを使う回収用。

## 次に調べること

1. [Aの判定](../../reports/backtest/runs/wave33_maturity_20261229/a_checks.csv)の `setup` と [Aの取引差分](../../reports/backtest/runs/wave33_maturity_20261229/a_to_ab.csv)の `setup_a` を結び、Bに該当した113件を抽出する。発注時の判定価格と約定価格は区別する。
2. ①起点で確定していたH1の過去24本の高値・安値を固定し、発注判断時に買いなら高値より上、売りなら安値より下にいるかを調べる。発注後の値動きは分類に使わない。年別・方向別に件数、TP率、費用後平均Rを比較する。直近期に除外された36件は合計黒字だった。
3. [判断記録](../../knowledge/experiments/2026-12-29-wave33-maturity.md)に沿って、同じ3期で閾値を調整し続けない。毎期150件以上、理想240件、固定1Rの勝率目安55%に加え、費用後の期待値とDDを未使用期間で確認する。
