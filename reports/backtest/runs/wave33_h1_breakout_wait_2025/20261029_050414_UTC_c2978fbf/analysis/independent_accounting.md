# Independent native accounting audit

Status: PASS_ACCOUNTING_WITH_DATA_LIMITATIONS

No tester/terminal launch; reads collected evidence only.

| arm | positions | wins | losses | net cash USD | net R | PF cash | longest losing streak |
|---|---:|---:|---:|---:|---:|---:|---:|
| off | 356 | 174 | 182 | -791.93 | -15.530945 | 0.892841 | 8 |
| on | 341 | 166 | 175 | -785.68 | -16.197860 | 0.887020 | 7 |

## off

All checks: PASS_POSITION_ACCOUNTING

```json
{
  "checks": {
    "unique_deal_ticket": true,
    "only_in_out_no_reverse": true,
    "all_positions_closed_volume_reconciled": true,
    "all_position_net_cash_and_r_match_exit_ledger": true,
    "no_partial_exit_ledger": true,
    "one_entry_and_exit_deal_per_position": true,
    "every_fill_risk_has_original_sl_100oz_contract": true,
    "every_position_has_1r_tp_confirmed": true,
    "original_sl_preserved": true,
    "html_net_profit_matches_raw_deals": true,
    "html_gross_profit_matches_positive_deal_cash": true,
    "html_gross_loss_matches_negative_deal_cash": true,
    "html_trade_count_matches_positions": true,
    "html_profit_factor_rounding_matches": true,
    "html_balance_drawdown_matches_raw_deal_curve": true,
    "one_daytrade_risk_freeze_per_position": true,
    "24h_deadlines_from_first_fill": true,
    "partial_log_has_no_execution": true
  },
  "html_totals": {
    "総損益:": "-791.93",
    "総利益:": "6 721.75",
    "総損失:": "-7 513.68",
    "プロフィットファクター:": "0.89",
    "期待利得:": "-2.22",
    "取引数:": "356",
    "残高最大ドローダウン:": "1 422.44 (28.45%)",
    "証拠金最大ドローダウン:": "1 459.22 (29.02%)",
    "残高相対ドローダウン:": "28.45% (1 422.44)",
    "証拠金相対ドローダウン:": "29.02% (1 459.22)"
  },
  "exit_reason_counts": {
    "DEAL_REASON_SL": 181,
    "DEAL_REASON_TP": 173,
    "TIME_LIMIT_24H": 2
  },
  "event_counts_relevant": {
    "FILL": 356,
    "FIXED_1R_TP_CONFIRMED": 356,
    "EXIT": 356,
    "DAYTRADE_CLOSE_REQUEST": 58,
    "DAYTRADE_CLOSE_REJECTED": 56,
    "DAYTRADE_CLOSE_ACCEPTED": 2
  },
  "time_exit": {
    "at_or_after_24h_positions": 2,
    "time_exit_reason_positions": 2,
    "forced_test_end_positions": 0,
    "unclosed_positions": 0,
    "time_close_request_events": 58,
    "time_close_rejected_events": 56,
    "time_close_accepted_events": 2,
    "over_24h_details": [
      {
        "position_id": 58,
        "setup_id": "W33_XAUUSD+_5_1_LONG_1738363200_116",
        "entry_at": "2025-01-31 23:51:00.015000",
        "exit_at": "2025-02-03 01:01:01.018000",
        "exit_reason": "TIME_LIMIT_24H",
        "hold_hours": 49.16694527777778,
        "net_cash": 3.8199999999999994,
        "realized_r": 0.09121298949379177,
        "first_time_close_request_msc": 1738544403050.0,
        "deadline_msc": 1738453860015
      },
      {
        "position_id": 612,
        "setup_id": "W33_XAUUSD+_5_1_LONG_1762556100_1189",
        "entry_at": "2025-11-07 23:51:00.056000",
        "exit_at": "2025-11-10 01:01:01.122000",
        "exit_reason": "TIME_LIMIT_24H",
        "hold_hours": 49.166962777777776,
        "net_cash": -25.35,
        "realized_r": -0.7156973461321288,
        "first_time_close_request_msc": 1762736404716.0,
        "deadline_msc": 1762645860056
      }
    ],
    "close_request_reasons": [
      {
        "at": "2025.02.03 01:00:03",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:03",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:05",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:05",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:07",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:07",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:09",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:09",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:11",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:11",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:13",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:13",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:15",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:15",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:17",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:17",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:19",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:19",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:21",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:21",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:23",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:23",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:25",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:25",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:27",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:27",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:29",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:29",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:31",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:31",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:33",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:33",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:35",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:35",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:37",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:37",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:39",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:39",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:41",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:41",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:43",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:43",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:45",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:45",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:47",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:47",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:49",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:49",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:51",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:51",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:53",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:53",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:55",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:55",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:57",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:57",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:59",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:59",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:01:01",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:01:01",
        "position_id": 58,
        "event": "DAYTRADE_CLOSE_ACCEPTED",
        "reason": "Request executed"
      },
      {
        "at": "2025.11.10 01:00:04",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:04",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:06",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:06",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:08",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:08",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:10",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:10",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:13",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:13",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:15",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:15",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:17",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:17",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:19",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:19",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:21",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:21",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:23",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:23",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:26",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:26",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:28",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:28",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:30",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:30",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:33",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:33",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:35",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:35",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:37",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:37",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:39",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:39",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:41",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:41",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:43",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:43",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:45",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:45",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:47",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:47",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:49",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:49",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:51",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:51",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:53",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:53",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:55",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:55",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:57",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:57",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:59",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:59",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:01:01",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:01:01",
        "position_id": 612,
        "event": "DAYTRADE_CLOSE_ACCEPTED",
        "reason": "Request executed"
      }
    ]
  }
}
```

## on

All checks: PASS_POSITION_ACCOUNTING

```json
{
  "checks": {
    "unique_deal_ticket": true,
    "only_in_out_no_reverse": true,
    "all_positions_closed_volume_reconciled": true,
    "all_position_net_cash_and_r_match_exit_ledger": true,
    "no_partial_exit_ledger": true,
    "one_entry_and_exit_deal_per_position": true,
    "every_fill_risk_has_original_sl_100oz_contract": true,
    "every_position_has_1r_tp_confirmed": true,
    "original_sl_preserved": true,
    "html_net_profit_matches_raw_deals": true,
    "html_gross_profit_matches_positive_deal_cash": true,
    "html_gross_loss_matches_negative_deal_cash": true,
    "html_trade_count_matches_positions": true,
    "html_profit_factor_rounding_matches": true,
    "html_balance_drawdown_matches_raw_deal_curve": true,
    "one_daytrade_risk_freeze_per_position": true,
    "24h_deadlines_from_first_fill": true,
    "partial_log_has_no_execution": true
  },
  "html_totals": {
    "総損益:": "-785.68",
    "総利益:": "6 284.40",
    "総損失:": "-7 070.08",
    "プロフィットファクター:": "0.89",
    "期待利得:": "-2.30",
    "取引数:": "341",
    "残高最大ドローダウン:": "1 547.02 (30.94%)",
    "証拠金最大ドローダウン:": "1 603.14 (31.88%)",
    "残高相対ドローダウン:": "30.94% (1 547.02)",
    "証拠金相対ドローダウン:": "31.88% (1 603.14)"
  },
  "exit_reason_counts": {
    "DEAL_REASON_SL": 174,
    "DEAL_REASON_TP": 165,
    "TIME_LIMIT_24H": 2
  },
  "event_counts_relevant": {
    "FILL": 341,
    "FIXED_1R_TP_CONFIRMED": 341,
    "EXIT": 341,
    "DAYTRADE_CLOSE_REQUEST": 58,
    "DAYTRADE_CLOSE_REJECTED": 56,
    "FILL_ROOM_DRIFT": 13,
    "DAYTRADE_CLOSE_ACCEPTED": 2
  },
  "time_exit": {
    "at_or_after_24h_positions": 2,
    "time_exit_reason_positions": 2,
    "forced_test_end_positions": 0,
    "unclosed_positions": 0,
    "time_close_request_events": 58,
    "time_close_rejected_events": 56,
    "time_close_accepted_events": 2,
    "over_24h_details": [
      {
        "position_id": 56,
        "setup_id": "W33_XAUUSD+_5_1_LONG_1738363200_116",
        "entry_at": "2025-01-31 23:51:00.015000",
        "exit_at": "2025-02-03 01:01:01.018000",
        "exit_reason": "TIME_LIMIT_24H",
        "hold_hours": 49.16694527777778,
        "net_cash": 3.8199999999999994,
        "realized_r": 0.09121298949379177,
        "first_time_close_request_msc": 1738544403050.0,
        "deadline_msc": 1738453860015
      },
      {
        "position_id": 584,
        "setup_id": "W33_XAUUSD+_5_1_LONG_1762556100_1189",
        "entry_at": "2025-11-07 23:51:00.056000",
        "exit_at": "2025-11-10 01:01:01.122000",
        "exit_reason": "TIME_LIMIT_24H",
        "hold_hours": 49.166962777777776,
        "net_cash": -25.35,
        "realized_r": -0.7156973461321288,
        "first_time_close_request_msc": 1762736404716.0,
        "deadline_msc": 1762645860056
      }
    ],
    "close_request_reasons": [
      {
        "at": "2025.02.03 01:00:03",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:03",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:05",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:05",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:07",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:07",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:09",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:09",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:11",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:11",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:13",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:13",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:15",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:15",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:17",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:17",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:19",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:19",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:21",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:21",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:23",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:23",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:25",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:25",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:27",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:27",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:29",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:29",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:31",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:31",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:33",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:33",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:35",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:35",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:37",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:37",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:39",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:39",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:41",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:41",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:43",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:43",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:45",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:45",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:47",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:47",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:49",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:49",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:51",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:51",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:53",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:53",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:55",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:55",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:57",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:57",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:00:59",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:00:59",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.02.03 01:01:01",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.02.03 01:01:01",
        "position_id": 56,
        "event": "DAYTRADE_CLOSE_ACCEPTED",
        "reason": "Request executed"
      },
      {
        "at": "2025.11.10 01:00:04",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:04",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:06",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:06",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:08",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:08",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:10",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:10",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:13",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:13",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:15",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:15",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:17",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:17",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:19",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:19",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:21",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:21",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:23",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:23",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:26",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:26",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:28",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:28",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:30",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:30",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:33",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:33",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:35",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:35",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:37",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:37",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:39",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:39",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:41",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:41",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:43",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:43",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:45",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:45",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:47",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:47",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:49",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:49",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:51",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:51",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:53",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:53",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:55",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:55",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:57",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:57",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:00:59",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:00:59",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REJECTED",
        "reason": "Market closed"
      },
      {
        "at": "2025.11.10 01:01:01",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_REQUEST",
        "reason": "TIME_LIMIT_24H"
      },
      {
        "at": "2025.11.10 01:01:01",
        "position_id": 584,
        "event": "DAYTRADE_CLOSE_ACCEPTED",
        "reason": "Request executed"
      }
    ]
  }
}
```

## Limits

- Accounting pass is separate from profitability, data quality, OOS or live readiness.
- Model4 includes generated ticks for 6 missing minutes and 1466 price mismatches across 14 minute bars; see batch data_quality_warnings.json.
- Net realised R includes fees, swap and fill slippage, so price TP=1R is not net cash=1R.
- Native HTML gross totals/PF sign each deal separately; position-level gross totals/PF allocate entry commission to its eventual complete position. Net total is identical.
- Balance drawdown calculated after completed positions excludes entry commission timing, concurrent open P&L and intratrade equity. Native HTML equity DD is retained separately.
- Elapsed 24h can expire outside executable sessions; rejected requests and first executable exits are retained, not silently truncated.
- 2025 reused data, one symbol, current entry policy; not pristine holdout or universal-currency evidence.
