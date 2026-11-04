# v2.01 RR1/1.2 独立原約定会計

PASS_INDEPENDENT_ACCOUNTING

|指標|RR1.0|RR1.2|
|---|---:|---:|
|positions|347|346|
|wins|171|155|
|losses|176|191|
|win_rate|0.49279538904899134|0.4479768786127168|
|net_cash|-672.8299999999998|-707.7099999999997|
|net_r|-12.036374828935664|-12.646948417023944|
|mean_r|-0.03468695916119788|-0.03655187403764146|
|pf_position_cash|0.9077100127702359|0.911482918458371|
|longest_loss_streak_close_order|8|8|
|raw_deal_balance_dd_pct|27.2092|25.95327415810052|

## 監査

原約定をposition単位へ合算し、全費用・元riskからRを再計算。FILL/EXIT、全数量、元SL、要求RRのTP確認、24h締切、nativeXMLの2pass損益・件数・PFを照合。
- rr1_0: {"unique_deal_tickets": true, "no_inout_reverse_deals": true, "all_fill_exit_positions_reconciled": true, "full_volume_closed": true, "raw_cash_matches_exit_snapshot": true, "raw_r_matches_exit_snapshot": true, "original_sl_preserved": true, "requested_rr_tp_confirmed_with_tick_rounding": true, "risk_contract_matches_config": true, "deadline24h_from_first_fill": true, "native_report_net_cash_matches": true, "native_report_positions_matches": true, "native_report_pf_matches_deal_signs": true}
- rr1_2: {"unique_deal_tickets": true, "no_inout_reverse_deals": true, "all_fill_exit_positions_reconciled": true, "full_volume_closed": true, "raw_cash_matches_exit_snapshot": true, "raw_r_matches_exit_snapshot": true, "original_sl_preserved": true, "requested_rr_tp_confirmed_with_tick_rounding": true, "risk_contract_matches_config": true, "deadline24h_from_first_fill": true, "native_report_net_cash_matches": true, "native_report_positions_matches": true, "native_report_pf_matches_deal_signs": true}

## 対応と寄与

候補の方向・元点/終点・revision・break/signalknownで対応。直列setupIDには依存しない。
{
  "retained": {
    "n": 346,
    "off_wins": 171,
    "off_losses": 175,
    "on_wins": 155,
    "on_losses": 191,
    "off_r": -10.961468461894464,
    "on_r": -12.64694841702394,
    "delta_r": -1.6854799551294737,
    "off_cash": -624.0399999999998,
    "on_cash": -707.71,
    "delta_cash": -83.66999999999996
  },
  "removed": {
    "n": 1,
    "off_wins": 0,
    "off_losses": 1,
    "on_wins": 0,
    "on_losses": 0,
    "off_r": -1.0749063670411987,
    "on_r": 0.0,
    "delta_r": 1.0749063670411987,
    "off_cash": -48.790000000000006,
    "on_cash": 0.0,
    "delta_cash": 48.790000000000006
  },
  "new": {
    "n": 0,
    "off_wins": 0,
    "off_losses": 0,
    "on_wins": 0,
    "on_losses": 0,
    "off_r": 0.0,
    "on_r": 0.0,
    "delta_r": 0.0,
    "off_cash": 0.0,
    "on_cash": 0.0,
    "delta_cash": 0.0
  },
  "delta_r": -0.6105735880882759,
  "delta_cash": -34.87999999999997,
  "retained_changed_entry": 0,
  "retained_changed_exit": 168,
  "retained_changed_volume": 108,
  "decomposition_r_matches": true,
  "decomposition_cash_matches": true,
  "retained_wins_to_losses": 16,
  "retained_losses_to_wins": 0
}

## 元RR1再現

{"same_economic_candidates": true, "same_entry_and_original_sl": true, "same_exit_price_time_reason": true, "same_volume": true, "same_each_cash_r": true, "same_contract_fields": true}

## 限定

期間は既検討2025年。nativeXMLのequityDDと、原約定から再構成する残高DDを混ぜない。固定347入口の価格経路proxyは本会計に混ぜない。閉場中は24hを超える場合がある。
