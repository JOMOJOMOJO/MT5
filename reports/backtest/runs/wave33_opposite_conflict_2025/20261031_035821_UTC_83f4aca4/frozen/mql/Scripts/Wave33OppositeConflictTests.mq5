#property strict
#property script_show_inputs
#include "../Include/Wave33Visual/OppositeConflictTests.mqh"

void OnStart()
  {
   int failures=W33RunOppositeConflictTests();
   Print(failures==0?"OPPOSITE_CONFLICT_NATIVE_TESTS_PASS":"OPPOSITE_CONFLICT_NATIVE_TESTS_FAIL");
  }
