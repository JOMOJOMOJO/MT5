# Wave33の早期利確比較

過年度のMT5検証を完了。[244約定の照合・比較結果](../../reports/backtest/runs/wave33_ema5r_20261228_prior/README.md)が見送り条件を満たしたため、v2.09の採用を見送る。[再集計スクリプト](../../tools/wave33_continuation/ema_prior.py)で同一設定を確認し、1R到達率と到達後の平均利益の影響を分けた。EAの変更なし。

[入口固定の再計算](../../reports/backtest/analysis/wave33_take_profit_20261228/README.md)で5案を比較し、2R半分利確の採用を見送った。EAは変更せず、[過年度テスト](../../reports/backtest/runs/wave33_ema5r_20261228_prior/README.md)を別フォルダで扱えるよう集計スクリプトのバッチ名に _prior を許可した。
