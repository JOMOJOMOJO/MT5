#property strict
#property version "1.00"
#property description "Synthetic closed-bar higher-timeframe boundary crossing tests; no orders or history queries."
#include "../../Include/Wave33Visual/HTFBreakoutPolicyTests.mqh"

void OnStart()
  {
   int failures=W33HTFRunBreakoutPolicyTests();
   Print(failures==0?"WAVE33_HTF_BREAKOUT_POLICY_TESTS_PASS":"WAVE33_HTF_BREAKOUT_POLICY_TESTS_FAIL");
  }
