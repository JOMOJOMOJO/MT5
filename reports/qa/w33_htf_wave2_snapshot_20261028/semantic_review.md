# v1.96 HTF snapshot: independent semantic review

Review date: 2026-10-28 (Japan). Method: read-only source inspection and exact source-region comparison. No MT5, EA, tester, or native test script was started by this reviewer.

## Result

No blocking defect found in the reviewed snapshot-timing integration. This is a static implementation review, not evidence of native runtime, chart visibility, execution parity, or profitability.

## Meaning of the selected event

`WAVE2_EXTREME` records the deepest observed closed-bar price; it is provisional. `LOWER_STRUCTURE_CONFIRMED` records preparation of a countertrend/reaction structure; later W2 extremes can invalidate that preparation. The selected lower-timeframe reversal emits `SIGNAL` and freezes the entry-time W1/W2 anchors in the existing engine. Therefore the default caption "②転換確認時" accurately distinguishes the chosen observation from the earlier extreme candle.

The new observer uses `event.at` for capture. It does not draw an effective line from `wave2_extreme_time`. Grey source connectors remain retrospective provenance, separate from the effective frozen line.

## Integration checks

- The new EA defaults `InpHTFCaptureMoment` to `W33_HTF_W2_REVERSAL_CONFIRMED` (EA line 27).
- `Publish` still sends every published event to `g_htf.WaveEvent`; observer output is not an entry/exit gate (EA lines 238-242).
- `HandleSignal` publishes `SIGNAL` at line 452, before the first skip branch at line 484 and before order submission. Risk, chop, H1, and other rejection outcomes therefore do not remove the signal-time snapshot. `entry_status`, risk width, and quote availability are not eligibility gates in the pure timing helper.
- The existing early `RecordIndex` guard only suppresses a duplicate already-recorded setup, consistent with one capture per setup/revision.
- `OnInit` validates the moment enum, invokes the shared 25-case synthetic timing tests in tester mode, and passes the selected moment to the new observer `Open` call (EA lines 729-732 and 796-799). These fixtures were inspected but were not executed in this review.
- `W33HTFShouldCapture` requires W1 confirmation to be available by `event.at`. W2 mode additionally requires an emitted `SIGNAL`, nonfuture signal availability, and known W2 extreme provenance. A same-publication timestamp is allowed; future timestamps are rejected.
- The observer deduplicates captures on setup/revision, draws at the actual observation time, and selects its focus reference from the signal entry reference with a logged W2-extreme fallback if needed. It logs this reference policy.
- Frozen line monitoring requires capture to precede or equal the tested candle open. A candle that closes at the snapshot time is not replayed as a subsequent crossing. Chart observation occurs before new HTF geometry is fed.
- `WAVE1_EXTENSION_STARTED` stops old frozen monitoring; a still-pending extension cannot keep reporting crossings from the preceding revision.
- The display receives the fixed stage caption and retains static label placement. No dynamic label-layout routine was introduced in the new display.

## Trading-source comparison with v1.95

An exact text comparison of the following function regions returned `IDENTICAL`. Boundaries are from each named function to the next specified top-level function, so all statements inside the region are included.

| Region | SHA-256 of identical UTF-8 region |
| --- | --- |
| `Plan` → `PositionBusy` | `daaa5e23fa91583e0a772163f134306f8ef736c89d019fb00710fd1514bbb391` |
| `HandleSignal` → `Drain` | `bb13b061e5fc3eef249ccfaf45871e67e9b5d2ff3c72e8155380891c97c99aec` |
| `FeedClosed` → `Panel` | `66ece69529b7042b95977f5bd5f5e56e8dd627ed4c1db88db7fac3cc9f979fac` |
| `OnTick` → `OnChartEvent` | `64431382e0b8cb7a516c924e135a24f14182042645a82d607da52ffae66c9522` |
| `OnTradeTransaction` → `OnDeinit` | `e97f2d875195a1b0f536e6962247a3bd3759b84beddbf4c3db4c23717e60bd52` |

The whole-EA diff contains observation integration, defaults identifying the new EA, configuration metadata, and tester initialization checks. Shared engine and trade modules are unchanged. Actual native trade parity remains untested; adding file/chart work can affect elapsed runtime, so source identity alone is not a performance claim.

## Reviewed source identity

| File | SHA-256 |
| --- | --- |
| [Wave33HTFWave2SnapshotVerifier.mq5](../../../mql/Experts/Wave33HTFWave2SnapshotVerifier.mq5) | `4991d5ef198387f5c7e42dffcfc5575f131bc98e6b4c6c82daf06d840be603ae` |
| [HTFWave2SnapshotObserver.mqh](../../../mql/Include/Wave33Visual/HTFWave2SnapshotObserver.mqh) | `0e545e624766fd0e2d577218a3328bba0755f309ffcf4c4c509fe3f2037d4bc4` |
| [HTFWave2SnapshotDisplay.mqh](../../../mql/Include/Wave33Visual/HTFWave2SnapshotDisplay.mqh) | `5e660e32581ab434b5573f170905a01a5bc2d56ab9666a99d221922f7af8a714` |
| [HTFSnapshotTiming.mqh](../../../mql/Include/Wave33Visual/HTFSnapshotTiming.mqh) | `39ff137bf054ab520e2c4f63c8091ce311f213dc545306891938475e57ed6a53` |

Later source edits require refreshing the affected review evidence. Chart readability, point-by-point agreement with the supplied screenshots, and which line a human would treat as significant remain separate visual-review questions.
