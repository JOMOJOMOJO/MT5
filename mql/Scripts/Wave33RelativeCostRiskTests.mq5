#property strict
#property script_show_inputs
#include "../Include/Wave33Visual/RewardRatioTests.mqh"
#include "../Include/Wave33Visual/Wave1CapTests.mqh"
#include "../Include/Wave33Visual/RelativeCostRiskTests.mqh"
void OnStart()
  {
   int failures=W33RunRewardRatioTests()+W33RunWave1CapTests()+W33RunRelativeCostRiskTests();
   Print(failures==0?"RELATIVE_COST_RISK_NATIVE_TESTS_PASS":"RELATIVE_COST_RISK_NATIVE_TESTS_FAIL");
  }
