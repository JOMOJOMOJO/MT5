# Wave33の固定1R群を除く比較

再テスト完了。集計時の実行ファイル照合を検証版ごとに修正し、v2.09実行時のハッシュと242約定を検証した。[月次の比較](../../reports/backtest/runs/wave33_ema5r_20261228/monthly.csv)で5R未到達月の損失を確認した。

[v2.08の照合結果と仮説](../../reports/backtest/runs/wave33_ema5r_20261228/README.md)に基づき、[ショート限定の検証用EA](../../mql/Experts/Wave33EmaShortOnly.mq5)を分離した。未発注候補を終了し、除外理由をログに記録。EMAの方向、同値、履歴不足を起動時に検査する。[再集計](../../tools/wave33_continuation/ema_concentration.py)では年度と決済方式を分ける。
