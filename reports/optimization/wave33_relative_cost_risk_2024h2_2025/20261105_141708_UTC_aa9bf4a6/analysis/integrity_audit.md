# Wave33 v2.04 native independent integrity audit

**PASS_WITH_DATA_AND_EXECUTION_LIMITATIONS**. 57680 checks; 0 errors.

- Four native passes completed the requested2025 and2024H2 windows; all native helper suites passed. No compiler/tester was rerun.
- Frozen76/current76 and old221 protected assets, archived manifest hashes, and the prior blocked control gate were checked.
- One CREATED and one MATCH shared guard per window. Every INIT/PRE_ORDER/DEAL/END payload and fingerprint matches globally with no sticky drift.
- Every request obeyed strict ratio>0.0305 scaling(.5 onlyON), before lotfloor; no minimumlot riskup. Actual deals match the fixed flat6entry/0exit/fee0cent profile.
- All paired native positions have identical actual entry/exit time, price, reason, originalSL and confirmedTP. Both periods have no removed/new trades or censored positions.

|Window/mode|Closed positions|High-cost filled reduced|NetUSD|
|---|---:|---:|---:|
|year2025/off|347|0|-38.71|
|year2025/on|347|87|+266.11|
|year2024h2/off|188|0|-811.15|
|year2024h2/on|188|102|-551.00|

## Limits

- This is a new prospective paired OBSERVED native cost contract, not a historical swap override or historical fee fidelity proof. The parent v2.03 control-economic-reproduction failure remains blocked.
- Both periods were previously examined. Neither is untouched OOS. No 2026 protected-data evaluation occurred.
- Annual2025 bars match the earlier known data-limited run exactly. That source recorded6 generated minutes and14 inconsistent minute bars /1466 tick prices. Optimization journals omit these warnings; an empty warning list does not prove pure real ticks. See .company/qa/2026-10-31-wave33-opposite-conflict-results.md.
- 2024H2 native synchronization and final-day bars/END show the requested window ran. Cache existence, native sync and no warning text do not certify every source tick or historical broker cost.
- Threshold classification is strict double >0.0305.16decimal CSV serialization can lose boundary bits. Rows within1e-12 are surfaced rather than treated as independently exact; this sample has none.
- Costs are checked from actual deals as flat6USD per entry lot and0exit, fee0 within halfcent rounding. This experiment does not validate tiered, nonlinear or other-broker commission schedules.
- Sidecars lack simultaneous Bid/Ask at cap market-close requests. Rejected Market closed requests and eventual native exits must not be equated with accepted close requests or exact intratick causal proof.
- ORDER ledger initial risk cash is legacy unmerged zero. Positive cash-risk invariants are checked from first actual FILL through confirmed TP and EXIT, with originalSL checked against ORDER.
- Risk reduction changes quantity, not SLTP. With other account sizes, minimum-lot rules can skip entries; same trade count or win rate is not a general guarantee.
- No MT5/compiler execution, source/preset/status edits or parameter searches were performed by this independent audit.

Detailed check counts, native suites, anomalies, coverage and comparisons: [JSON](integrity_audit.json).
