#property strict
#property version "1.00"
#property description "Pure synthetic HTF snapshot timing tests; no orders or history queries."
#include "../../Include/Wave33Visual/HTFSnapshotTimingTests.mqh"

void OnStart()
  {
   int failures=W33HTFRunSnapshotTimingTests();
   Print(failures==0?"WAVE33_HTF_SNAPSHOT_TIMING_TESTS_PASS":"WAVE33_HTF_SNAPSHOT_TIMING_TESTS_FAIL");
  }
