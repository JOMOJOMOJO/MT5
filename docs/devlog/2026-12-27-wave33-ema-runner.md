# Wave33EmaRunnerの提出前確認

[検証用EA](../../mql/Experts/Wave33EmaRunner.mq5)に確定EMAの判定と1RでのSL変更を加え、初期の1R余地判定と発注TPの倍率を分離した。約定後に1Rへ戻らないことを検証した。[監査コード](../../tools/wave33_continuation/native_ema.py)で3案の約定、EMA、数量、SL、TP、残高を照合した。[結果と再現方法](../../reports/backtest/runs/wave33_ema5r_20261226/README.md)・[採用保留の理由](../../knowledge/experiments/2026-12-27-wave33-ema-runner.md)
