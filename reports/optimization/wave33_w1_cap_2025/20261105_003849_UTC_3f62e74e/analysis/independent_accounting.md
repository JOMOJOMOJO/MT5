# Independent native accounting: cap-only diagnostic

**QUARANTINED: historical OFF economic control failed.**

Recorded native deals are reconstructed by original position, including every profit, commission, swap and fee. These are descriptive accounting totals, not a passed experiment or adoption decision.

| Arm | Trades | W/L | Net cash | Net R | Cash PF | Max loss streak |
|---|---:|---:|---:|---:|---:|---:|
| cap_off | 347 | 171/176 | -682.76 | -12.298327 | 0.906332 | 8 |
| cap_on | 347 | 204/143 | -47.58 | 0.702288 | 0.992686 | 7 |

Historical control: 17 deal records differ; component cash drift {'profit': 0.71, 'commission': 0.18, 'swap': -10.82, 'fee': 0.0, 'net_cash': -9.93}. All 694 identities, execution times, prices and reasons match. Eleven swap changes and three quantity changes remain an economic reproduction failure.

All 347 current setup IDs are common; new=0, missing=0. Current arms differ in net cash by 635.18, but the original comparison gate remains blocked.

Accounting checks=7648, errors=0. Daytrade reason text has unescaped semicolons; repaired only its free-text reason using fixed prefix and typed suffix, then cross-checked every risk and final cash against correctly escaped EXIT events and raw deals. Repair counts: {'cap_off': 347, 'cap_on': 347}.

See [JSON](independent_accounting.json) and [positions](independent_positions.csv). Inputs are the archived quarantine copies; source bytes were not modified.
