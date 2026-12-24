#property strict
#property script_show_inputs
#include "../Include/Wave33Visual/RewardRatioTests.mqh"
#include "../Include/Wave33Visual/Wave1CapTests.mqh"
void OnStart()
  {
   int failures=W33RunRewardRatioTests()+W33RunWave1CapTests();
   Print(failures==0?"WAVE1_CAP_NATIVE_TESTS_PASS":"WAVE1_CAP_NATIVE_TESTS_FAIL");
  }
