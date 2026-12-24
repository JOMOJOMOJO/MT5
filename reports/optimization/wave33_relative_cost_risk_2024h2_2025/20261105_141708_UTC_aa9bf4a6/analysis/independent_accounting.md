# Independent native accounting: conditional relative-cost risk

Status: **PASS_INDEPENDENT_NATIVE_ACCOUNTING**. Adoption is not established.

| Window | Mode | N | W/L | Net cash | Own-risk R | Cash PF | Max losses | Native equity DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| year2025 | off | 347 | 204/143 | -38.71 | +0.865489 | 0.994054 | 7 | 17.6058% |
| year2025 | on | 347 | 204/143 | +266.11 | +0.865662 | 1.047194 | 7 | 14.7925% |
| year2024h2 | off | 188 | 108/80 | -811.15 | -17.004347 | 0.791051 | 5 | 19.7467% |
| year2024h2 | on | 188 | 108/80 | -551.00 | -17.004524 | 0.807555 | 5 | 13.0223% |

Independent accounting checks=19304, errors=0. All native deals are grouped by original position and include profit, commission, swap and fee. Monetary R uses actual filled initial risk, checked against final EXIT and risk FILL/EXIT sidecars. Legacy zero ORDER risk is not used.

Cash PF: sum positive all-cost POSITION net cash / absolute sum negative all-cost POSITION net cash. Native XML PF reproduced independently by the same calculation on DEAL rows, which leaves entry commission as separate negative deals.

An unchanged own-risk R sum is expected for a risk-only change and is not an implementation failure. Quantities and balance paths are allowed to change.

2025 becomes positive in this sample;2024H2 remains negative. Do not claim sustained profitability from two cash improvements. Historical fee fidelity and broader market validation remain separate gates.

See [JSON](independent_accounting.json) and [position ledger](independent_positions.csv). No source CSV, EA, preset, run state, or frozen asset was changed.

- year2025: matched=347, missing/new=0/0, entry/SL/TP/exit field mismatches=0, volume changed=178, conditional risk reduced=87. Cash delta=+304.82.
  - high_ratio: n=87, OFF=-709.49, ON=-354.37, delta=+355.12; median ON/OFF actual-risk ratio=0.500000.
  - other: n=260, OFF=+670.78, ON=+620.48, delta=-50.30; median ON/OFF actual-risk ratio=1.000000.
  - Common OFF-risk unit diagnostic: OFF=+0.865489, ON=+7.188876; descriptive normalization only.
- year2024h2: matched=188, missing/new=0/0, entry/SL/TP/exit field mismatches=0, volume changed=131, conditional risk reduced=102. Cash delta=+260.15.
  - high_ratio: n=102, OFF=-499.49, ON=-248.80, delta=+250.69; median ON/OFF actual-risk ratio=0.500000.
  - other: n=86, OFF=-311.66, ON=-302.20, delta=+9.46; median ON/OFF actual-risk ratio=1.000000.
  - Common OFF-risk unit diagnostic: OFF=-17.004347, ON=-11.444778; descriptive normalization only.

All prior33 rescued2025 winners remain present and winning. Their cash changes from +581.63 to +563.91; 4 receive conditional half risk.

No minimum-lot exclusion or new position was observed. Every submitted quantity fits the recorded floor and risk budget.2025 has one shared market-closed failure (retcode10018), so348 size-ready attempts lead to347 positions; this is the only ON .01-lot order and is not filled.2024H2 has188 attempts and188 positions.

- year2025/off: closed-position cash DD=860.09; holds over24h=2.
- year2025/on: closed-position cash DD=748.33; holds over24h=2.
  - Shared hold 2025.01.31 23:51:00 to 2025.02.03 01:01:00: 49.1668h, DEAL_REASON_TP. Broker clock is not asserted to be UTC; weekend/holiday closure timing requires separate operational review.
  - Shared hold 2025.11.07 23:51:00 to 2025.11.10 01:01:01: 49.1670h, DEAL_REASON_EXPERT. Broker clock is not asserted to be UTC; weekend/holiday closure timing requires separate operational review.
- year2024h2/off: closed-position cash DD=982.56; holds over24h=2.
- year2024h2/on: closed-position cash DD=645.01; holds over24h=2.
  - Shared hold 2024.11.15 23:29:00 to 2024.11.18 01:01:00: 49.5334h, DEAL_REASON_SL. Broker clock is not asserted to be UTC; weekend/holiday closure timing requires separate operational review.
  - Shared hold 2024.12.24 20:35:00 to 2024.12.26 01:01:00: 28.4333h, DEAL_REASON_EXPERT. Broker clock is not asserted to be UTC; weekend/holiday closure timing requires separate operational review.