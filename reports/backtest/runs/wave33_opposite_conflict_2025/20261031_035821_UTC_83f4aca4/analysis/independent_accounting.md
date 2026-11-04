# v2.00 年間独立ポジション会計

PASS_INDEPENDENT_ACCOUNTING

|項目|OFF|ON|
|---|---:|---:|
|positions|356|347|
|wins|174|171|
|losses|182|176|
|net_cash|-791.9299999999998|-672.8299999999998|
|net_r|-15.530945257151682|-12.036374828935664|
|mean_r|-0.04362625072233619|-0.03468695916119788|
|pf_position_cash|0.8928413885303088|0.9077100127702359|
|longest_loss_streak_close_order|8|8|
|raw_deal_balance_dd_pct|28.44879999999999|27.2092|

原本raw_dealsをposition_idで集約し、全費用と初期リスクからRを再計算。EXIT/FILL/全数量/元SL/1R TP/24h deadline/native HTMLを照合。

## 元候補による帰属

元点・終点・方向・revision・break/Signal knownで対応付け、変化し得るsetupIDのserialは対応キーにしない。
- retained: {"n": 345, "off_wins": 170, "off_losses": 175, "on_wins": 170, "on_losses": 175, "off_r": -11.964624649248075, "on_r": -11.964667874882577, "delta_r": -4.322563450298578e-05, "off_cash": -649.0199999999999, "on_cash": -666.7099999999999, "delta_cash": -17.690000000000005}
- removed: {"n": 11, "off_wins": 4, "off_losses": 7, "on_wins": 0, "on_losses": 0, "off_r": -3.5663206079036085, "on_r": 0.0, "delta_r": 3.5663206079036085, "off_cash": -142.91, "on_cash": 0.0, "delta_cash": 142.91}
- new: {"n": 2, "off_wins": 0, "off_losses": 0, "on_wins": 1, "on_losses": 1, "off_r": 0.0, "on_r": -0.07170695405308547, "delta_r": -0.07170695405308547, "off_cash": 0.0, "on_cash": -6.119999999999997, "delta_cash": -6.119999999999997}
- delta_r: 3.494570428216019
- delta_cash: 119.10000000000004
- retained_changed_entry: 0
- retained_changed_exit: 0
- retained_changed_volume: 80
- decomposition_r_matches: true
- decomposition_cash_matches: true

## 旧OFF再現

{"same_economic_candidates": true, "same_entry_and_original_sl": true, "same_exit_price_time_reason": true, "same_volume": true, "same_each_cash_r": true, "same_contract_fields": true}

## 限定

24h超は休場をまたぐ実行可能時刻の制約を含む。部分利確はなく、原約定単位で収支を数える。nativeの証拠金DDと、raw-dealから再計算した残高DDを混同しない。2025年は既検討期間。
