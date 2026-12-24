# Independent protected-runner native accounting

Status: **PASS_INDEPENDENT_NATIVE_ACCOUNTING**. No adoption claim.

| Window | Mode | N | W/L | Net USD | Own-risk R | Position PF | Max losses | Native equity DD | Gross-zero net losers |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| year2025 | off | 347 | 204/143 | +266.11 | +0.865662 | 1.047194 | 7 | 14.7925% | 0 |
| year2025 | on | 348 | 112/236 | -406.38 | -17.267503 | 0.925953 | 17 | 20.9185% | 15 |
| year2024h2 | off | 188 | 108/80 | -551.00 | -17.004524 | 0.807555 | 5 | 13.0223% | 0 |
| year2024h2 | on | 188 | 65/123 | -779.10 | -21.741318 | 0.734358 | 11 | 17.7358% | 17 |

Checks=22526, errors=0. Native IN/OUT costs are grouped by position, risk anchored to actual filled original SL. Config-only free-text delimiter overflow is repaired in memory; original CSV bytes are untouched.

All native profit+commission+swap+fee grouped by original POSITION. Native XML deal PF reproduced separately.

Legacy ORDER.tp_price is named planned_tp here. In ON it is a virtual trigger; broker_initial_tp=0 is independently observed at native FILL, and every protected sidecar broker_tp is zero. OFF places its normal capped TP. Shared entries and original SL match; actual TP policies intentionally differ. No intentional partial exit is used.

- year2025: common=347, removed=0, added=1, same actual entry=347; net delta=-672.49.
  - ADDED_ON_POSITION: n=1, delta USD=-1.00, delta own-risk R=-0.023529, ON gross-zero net losses=0.
  - L_TO_L: n=143, delta USD=+283.80, delta own-risk R=-0.000131, ON gross-zero net losses=0.
  - W_TO_L: n=92, delta USD=-2672.17, delta own-risk R=-67.336390, ON gross-zero net losses=15.
  - W_TO_W: n=112, delta USD=+1716.88, delta own-risk R=+49.226886, ON gross-zero net losses=0.
- year2024h2: common=188, removed=0, added=0, same actual entry=188; net delta=-228.10.
  - L_TO_L: n=80, delta USD=+115.91, delta own-risk R=-0.000141, ON gross-zero net losses=0.
  - W_TO_L: n=43, delta USD=-999.52, delta own-risk R=-31.827943, ON gross-zero net losses=17.
  - W_TO_W: n=65, delta USD=+655.51, delta own-risk R=+27.091290, ON gross-zero net losses=0.

Cash migration includes changed position sizes from compounding. The retained-loss own-risk R is essentially unchanged; its cash improvement is not evidence of a better exit.

- year2025 ON: armed net losers=93 (negative gross=77); exact zero-gross net losers=15 costing -11.70 USD; nonnegative gross net losers=16 costing -21.57 USD. Holds over 24h=3; largest realized loss=-1.473808 own-risk R.
- year2024h2 ON: armed net losers=43 (negative gross=25); exact zero-gross net losers=17 costing -13.56 USD; nonnegative gross net losers=18 costing -17.60 USD. Holds over 24h=4; largest realized loss=-5.656944 own-risk R.

Recorded/confirmed stops do not guarantee fill price during gaps. The 24h policy acts on executable quotes, so a closed market or data gap can delay closure. Tail records, including positions over 24h, are preserved in JSON without removing them from results. All four end snapshots have zero open/unsettled/pending/forced/censored records.

New OFF exactly reproduces parent v2.04 ON deal times, prices, quantities, all cost fields and initial observed cost payload in both windows. The older historical control failure is not reclassified.

Both periods deteriorate in cash and native equity drawdown. This fixed protected-runner rule should not be adopted or rescued by changing its thresholds after viewing results.

See JSON for full cost decomposition, end/censor snapshots, original-entry migration, fee-loss counts and input hashes. No new native execution was performed.
