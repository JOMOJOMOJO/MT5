#property strict
#property version "1.00"
#property description "Pure synthetic higher timeframe structure core tests; no orders or history queries."
#include "../../Include/Wave33Visual/HTFStructureCoreTests.mqh"

void OnStart()
  {
   int failures=W33HTFRunCoreTests();
   Print(failures==0?"WAVE33_HTF_STRUCTURE_TESTS_PASS":"WAVE33_HTF_STRUCTURE_TESTS_FAIL");
  }
