# Independent continuation output audit

Status: **PASS_WITH_PRICE_PATH_AND_DATA_LIMITATIONS**. Checks=28,606; errors=0.

| Window | Rows | Target rows | Current TP within strict24h | Exact native price/time probes | Native tests |
|---|---:|---:|---:|---:|---:|
| year2025 | 347 | 2429 | 203 | 347 | 36 |
| year2024h2 | 188 | 1316 | 108 | 188 | 36 |

Protected assets=203, frozen assets=25, runtime caches=26; all hashes checked without reading2026payload.

The one2025 native TP not crossed within strict24h is the weekend position LONG_1738363200_116: native+$4.13 at49.17h. It remains a native winner while being outside strict24h path reachability. No cohort is removed.

All535 native exit probes match the exact native time/price; same-ms execution order remains explicitly unresolved. All535 same-fill timestamp quotes were conservatively excluded. No invalid/nonmonotonic quotes, unstarted/censored rows, unprobed native exits, or schema errors occurred.

This is consistency evidence for the recorded quote-path outputs and native endpoints. The full per-tick stream was not independently exported and re-aggregated. No new exit costs, portfolio overlaps, real-tick purity, profitability or OOS are certified.

[Full audit](integrity_audit.json). No EA, source, preset, original CSV, runtime, or execution status was changed.

## Native data-quality gate

**PURE_REAL_TICK_GATE: FAIL in both windows.** Engineering/output consistency remains PASS_WITH_PRICE_PATH_AND_DATA_LIMITATIONS; this does not certify real-tick paths.

| Window | Period minute bars | Absent real-tick minutes | Discarded minutes | Discarded whole days | Volume mismatch bars | Price mismatch ticks / bars | Last absent: Bid fallback bars |
|---|---:|---:|---:|---:|---:|---:|---:|
| year2025 | 353655 | 6 | 14 | 0 | 5 | 1297 / 14 | 2741 |
| year2024h2 | 180916 | 3 | 29472 | 9 | 1157 | 4113971 / 29472 | 1768 |

Both native period summaries explicitly say every-tick generation was used for absent/discarded intervals. Daily quality events are2025-02-27/03-27 and2024-07-01 through07-30 trading days. Period totals above are copied as reported. Daily tick mismatch counters are not summed:2025 daily169 and1297 are not treated as an authoritative1466 total when the native period summary says1297.

Tester/Core duplicates are deduplicated by the full XAUUSD+ payload. The collector broad-regex warnings are not a complete quality inventory and include a non-error generation-mode banner. Exact native endpoint matching and SHA preservation cannot prove the paths between endpoints are genuine market ticks. No affected trades are dropped and no threshold is retuned.
