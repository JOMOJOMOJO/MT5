# 反転の遅れと①のH1突破をテスターで比較

[740件の探索](../../reports/backtest/analysis/wave33_maturity_20261229/README.md)を受け、テスター専用のWave33MaturityOneRを追加した。Fast2の既存バイナリを保ち、同じ1Rの入口だけを変える。新しい除外で未発注候補の監視を終了し、後続の別候補を受けられるようにした。

[判定検査](../../reports/qa/w33_maturity_20261229/replay.ps1)ではMQLの計算部分をC#で実行して、既存のM1・シグナルを時系列で再生した。[ビルドと検査](../../reports/qa/w33_maturity_20261229/results.txt)および[実行・回収手順](../../reports/backtest/runs/wave33_maturity_20261229/README.md)を参照。

[Aの実測](../../reports/backtest/runs/wave33_maturity_20261229/README.md#Aの実測)は想定した171件を除外した。元の取引を抜き出しただけの平均+0.0011Rが、新規の2敗を含めて−0.0025Rとなったため、事後抽出だけでは損益の符号まで判断できない。比較条件を固定してA＋Bに進む。

[A＋Bの実測](../../reports/backtest/runs/wave33_maturity_20261229/README.md#a＋bの実測)を回収し、Bによる直接除外と後続取引、共通取引の数量差を分離した。平均年153件でも2期で150件を下回った。直近期の改善がなく、[標準化を保留](../../knowledge/experiments/2026-12-29-wave33-maturity.md)。結果回収後の追加の売買ロジック変更はない。
