# Independent review

- Result: `PASS_OFFLINE_WITH_MEASUREMENT_LIMITS`. No MT5/EA launch or strategy changes.
- All 12,050 saved line rows: projected level, known-at cutoff, real A/B source prices, and C/source shift checked.
- 1,517 parallel lines retain genuine base A/B and pass through genuine opposite C after translation.
- Thirty original positions (15 fixed1R TP / 15 fixed1R SL across 2020/2023/2024/2025) independently reconstructed from saved native source OHLC and raw M1 availability for both H1/H4. All 360 primary flags agree. This sample audits code, not profitability.
- All 1,127 full-position fixed1R primary barrier sets independently agree; original partial/trailing exits are ignored. Ambiguous and censored cases remain unresolved; they are not relabeled as losses.
- Statistical export recount: `PASS`.

The geometry is a deterministic latest-pivot construction, not every possible discretionary line. Current-history revisions, reconstructed source availability, bootstrap history, broker-clock assumptions, entry-policy selection, fixed-spread Ask proxy, and OHLC timing prevent a native execution/profitability claim. A line formed after a Wave1 candle can be projected backward for shape comparison, but was not available at that earlier candle. Post-entry relations must not be used as entry-known predictors.

Native-source sensitivity uses partial-session bars. Raw source timestamps and all overlapping OHLC values match saved complete aggregates; this is not proof of historical native availability or untouched OOS.
