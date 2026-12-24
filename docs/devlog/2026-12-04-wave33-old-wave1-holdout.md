# 旧①を固定してM1の入口を2026年上半期で検証

XAUUSD+のM5で旧①を認識し、M1の簡易反応を許す場合と、山2点・谷2点の転換を待つ場合を比較する。2024年後半と2025年で使った検証用EAと同一のEX5を使用する。未使用期間の選定根拠、注文の締切、損益とDDの評価方法は[事前に固定した比較条件](../../knowledge/experiments/2026-12-04-wave33-old-wave1-m1-holdout.md)に記録した。

前回のメモリ不足を踏まえ、今回のMT5実行は隔離した端末1つで2条件のみとした。[MT5のレポートと約定ログ](../../reports/optimization/wave33_structure_entry_holdout/20261205_044906_UTC_bc567de6/year2026h1/)

12月5日の起動時、通常端末が2026年の価格履歴ファイルを使用中だったため、この年のバー履歴のみ同じBybit-Liveの保存コピーを使用した。対象銘柄はXAUUSD+で、1月から決済期間の7月まで各月1点の1分足OHLCが別の保存コピーと一致した。月別ティックは通常端末側の履歴を使用した。[入力履歴とハッシュ](../../reports/optimization/wave33_structure_entry_holdout/20261205_044906_UTC_bc567de6/year2026h1/market_manifest.json)・[起動記録](../../reports/optimization/wave33_structure_entry_holdout/20261205_044906_UTC_bc567de6/status.json)

同日13時57分（日本時間）にMT5の2パスが完走。損失額と最大DDは縮小したが、4点必須の費用後平均Rは対照を下回った。一律必須案の検証は今回で区切る。同じ①で入口が変わった取引の改善と、取引そのものを見送った影響を別々に記録した。[結果と約定の照合](../../reports/optimization/wave33_structure_entry_holdout/20261205_044906_UTC_bc567de6/analysis/README.md)
