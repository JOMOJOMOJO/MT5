# Independent protected runner native audit

Status: **PASS_WITH_NATIVE_DATA_AND_EXECUTION_LIMITATIONS**. 69,288 checks, 0 errors.

| Window | Arm | Positions | ARM | STAGE | SL confirmed | SL rejected | Floor close requests | End censored |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| year2025 | off | 347 | 0 | 0 | 0 | 0 | 0 | 0 |
| year2025 | on | 348 | 204 | 277 | 481 | 12 | 0 | 0 |
| year2024h2 | off | 188 | 0 | 0 | 0 | 0 | 0 | 0 |
| year2024h2 | on | 188 | 108 | 150 | 256 | 0 | 2 | 0 |

All4 passes completed with48 protected +148 inherited major helper checks per pass. Exact initial sizing, frozen actual-fill trigger, monotonic broker SL, causal observed Bid/Ask requests, confirmed SL, cutoff and end snapshots were checked.

The collector test-counter mismatch was a parsing defect, not native helper failure. Free-text Config semicolons are reconstructed after the first delimiter; source bytes remain unchanged.

The exact v2 collector diff is limited to2 schema fixes; every other gate remains identical. Isolated Config parser tests preserve semicolon text and reject duplicate, missing and blank keys.

The common observed contract fingerprint is `6A98E0FFABE69851`, equal to both parent v2.04 ON payloads. Flat USD6/entrylot fee profile passes in this comparison; historical cost fidelity and pure-real-tick quality remain unestablished. See [JSON](integrity_audit.json) for all errors, source hashes, event counts, parent contract equality and precise limitations.
