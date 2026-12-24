# Independent continuation analysis

Status: **DESCRIPTIVE_FIXED535_PRICE_PATH_ANALYSIS_COMPLETE**. Quote reachability only; no native exit-profit or adoption claim.

| Window | All entries | Native winners | Strict current TP | 1R | 1.25R | 1.5R | 2R | 3R | 5R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| year2025 | 347 | 204 | 203 | 170 | 148 | 124 | 100 | 75 | 50 |
| year2024h2 | 188 | 108 | 108 | 90 | 82 | 76 | 62 | 50 | 26 |

| Window | Current TP crossers | Median max absolute R | Max R | Later back to entry | Later original SL |
|---|---:|---:|---:|---:|---:|
| year2025 | 203 | 1.972 | 23.485 | 184 | 162 |
| year2024h2 | 108 | 2.588 | 31.551 | 99 | 85 |

All535 entries and312 native winners remain the original denominators. Strict current-TP crossers are311, because one Jan31 native winner exited at TP only after49.17hours; the strict24h replay correctly excludes that later win. There are no newly observed current-TP hits among native losers. No rows were censored or unstarted.

Fixed-level hits show material geometric headroom. However, about79% of current-TP crossers eventually reach the original SL before the strict horizon, and roughly91% revisit entry or worse. This is not a claim that those declines happen immediately; the metric follows each path until original SL or24hours.

A larger fixed target reduces reachability and can sacrifice current wins. Unreached targets are separated into original-SL endpoints and positive/nonpositive last strict quotes in the JSON; an unreached target is not automatically a realized loss.

The two periods support investigating one fixed profit-protection policy rather than unconditional TP extension. These extrema and ladder timestamps cannot independently reconstruct an arbitrary trailing-stop path or its native fee-inclusive result.

Checks: 60 passed. [Detailed independent JSON](independent_analysis.json) contains all original/crossover denominators, native quote residuals, activation/censoring/gap qualifications and input SHA fingerprints. No EA, preset or original source data was changed.
