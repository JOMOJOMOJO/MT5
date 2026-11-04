#property strict
#property script_show_inputs
#include "../../Include/Wave33Visual/HTFHumanCoreTests.mqh"

void OnStart()
  {
   int failures=W33HTFRunHumanCoreTests();
   Print("WAVE33_HTF_HUMAN_CORE_TEST_SCRIPT failures=",failures);
  }
