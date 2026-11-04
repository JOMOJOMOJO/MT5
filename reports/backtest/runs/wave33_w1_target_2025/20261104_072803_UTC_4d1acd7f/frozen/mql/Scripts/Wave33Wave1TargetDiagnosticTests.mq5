#property strict
#include "../Include/Wave33Visual/RewardRatioTests.mqh"
#include "../Include/Wave33Visual/FixedEntryWave1ObserverTests.mqh"
void OnStart()
  {
   int failures=W33RunRewardRatioTests();failures+=W33RunFixedEntryWave1Tests();
   Print(failures==0?"W1_DIAGNOSTIC_PURE_TESTS_PASS":"W1_DIAGNOSTIC_PURE_TESTS_FAIL");
  }
