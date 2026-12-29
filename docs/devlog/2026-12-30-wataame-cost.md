# 2026-12-30 Wave33　費用負担と比較用データの確認

- ec06896d の目視待ちの間に、[既存3条件](../../reports/backtest/analysis/wave33_wataame_cost_03/README.md)の費用後損益を再構成。daytradeの引用符なしの区切りによる列ずれを修正し、延べ1,554往復と既存集計が一致。再現は python -B tools/wave33_continuation/wataame_cost.py --verify で行う。
- 条件3は524件、追加0.04Rで平均+0.00034R。A＋Bとの差の区間はゼロを含む。回数改善だけで本採用しない。費用で数量や後続約定が変わる影響は未計測。新規テスト、履歴取得、EA変更なし。
- [使用台帳](../../knowledge/experiments/2026-12-30-wataame-coverage.md)に保護期間と既利用歴を記録。3通貨は過去の補完警告と履歴品質が課題。[次の案](../../reports/backtest/analysis/wave33_wataame_cost_03/FX_PLAN.md)は相談待ち。人間の目視と独立期間の確保も残る。
