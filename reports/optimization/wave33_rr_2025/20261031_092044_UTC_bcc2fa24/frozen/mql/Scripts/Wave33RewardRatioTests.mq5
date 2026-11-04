#property strict
#property script_show_inputs
#include "../Include/Wave33Visual/RewardRatioTests.mqh"
#include "../Include/Wave33Visual/FixedEntryRRObserverTests.mqh"
void OnStart()
  {
   int failures=W33RunRewardRatioTests();
   failures+=W33RunFixedEntryRRObserverTests();
   Print(failures==0?"REWARD_RATIO_NATIVE_TESTS_PASS":"REWARD_RATIO_NATIVE_TESTS_FAIL");
  }
