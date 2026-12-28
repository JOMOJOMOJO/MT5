# Wave33の1R到達後の出口を比較

注文しない[観測EA](../../mql/Experts/Wave33ShortProtectionProbe.mq5)で対象60件の売り決済の気配を取得し、[集計処理](../../tools/wave33_continuation/short_protection.py)で9案を比較した。元の約定と照合し、部分利確時の数量丸め、手数料、休日の期限超過を含めた。現行EAへの反映は保留。[結果と制約](../../reports/backtest/analysis/wave33_short_protection_20261226/README.md)・[検証候補](../../knowledge/experiments/2026-12-26-wave33-short-protection.md)

観測EAに InpFineStops を追加した。既定は従来の気配収集。追加モードで0.05R刻みの初回到達を採取し、[再計算](../../tools/wave33_continuation/fine_stops.py)で両端の条件の決済時刻・理由・金額を前回と照合した。＋0.15Rで21件の5Rを残し、＋0.25Rより純益が174.93 USD増えた。[追試と感度](../../reports/backtest/analysis/wave33_fine_stops_20261226/README.md)
