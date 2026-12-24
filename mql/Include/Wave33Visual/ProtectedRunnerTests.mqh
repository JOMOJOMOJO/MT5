#ifndef WAVE33_PROTECTED_RUNNER_TESTS_MQH
#define WAVE33_PROTECTED_RUNNER_TESTS_MQH
#include "ProtectedRunner.mqh"
int W33RunProtectedRunnerTests()
  {
   bool ok[48];W33ProtectedRunnerState a,b,bad;ZeroMemory(a);ZeroMemory(b);ZeroMemory(bad);
   ok[0]=W33ProtectedInit(a,1,1000,100,90,107.5);
   ok[1]=W33ProtectedInit(b,-1,1000,100,110,92.5);
   ok[2]=!W33ProtectedInit(bad,0,1000,100,90,107.5);
   ok[3]=!W33ProtectedInit(bad,1,0,100,90,107.5);
   ok[4]=!W33ProtectedInit(bad,1,1000,100,100,107.5);
   ok[5]=!W33ProtectedInit(bad,1,1000,100,90,99);
   ok[6]=!W33ProtectedInit(a,1,1000,100,90,107.5);
   ok[7]=!W33ProtectedObserve(a,999,108,108.1);
   ok[8]=!a.armed;
   ok[9]=!W33ProtectedObserve(a,1000,107.49,107.6);
   ok[10]=!a.armed;
   ok[11]=W33ProtectedObserve(a,1001,107.5,107.6) && a.armed && a.stage==0 && a.desired_sl_r==0;
   ok[12]=a.armed_msc==1001 && MathAbs(a.trigger_r-.75)<1e-12;
   ok[13]=!W33ProtectedObserve(a,1002,112.49,112.6) && a.stage==0;
   ok[14]=W33ProtectedObserve(a,1003,112.5,112.6) && a.stage==1 && a.desired_sl_r==.5;
   ok[15]=W33ProtectedObserve(a,1004,117.5,117.6) && a.stage==2 && a.desired_sl_r==1;
   ok[16]=!W33ProtectedObserve(a,1005,109,109.1) && a.desired_sl_r==1;
   ok[17]=W33ProtectedObserve(a,1006,137.5,137.6) && a.stage==6 && a.desired_sl_r==3;
   ok[18]=!W33ProtectedObserve(b,1000,92.4,92.51) && !b.armed;
   ok[19]=W33ProtectedObserve(b,1001,92.4,92.5) && b.armed && b.desired_sl_r==0;
   ok[20]=W33ProtectedObserve(b,1002,87.4,87.5) && b.stage==1 && b.desired_sl_r==.5;
   ok[21]=W33ProtectedObserve(b,1003,82.4,82.5) && b.stage==2 && b.desired_sl_r==1;
   ok[22]=!W33ProtectedObserve(b,1004,99,98) && b.stage==2;
   ok[23]=!W33ProtectedDeadlineDue(a,86400999);
   ok[24]=W33ProtectedDeadlineDue(a,86401000);
   ok[25]=W33ProtectedDeadlineDue(a,90000000);
   ok[26]=W33ProtectedEntryAllowed((datetime)99,(datetime)100);
   ok[27]=!W33ProtectedEntryAllowed((datetime)100,(datetime)100);
   ok[28]=!W33ProtectedEntryAllowed((datetime)101,(datetime)100);
   ok[29]=!W33ProtectedEntryAllowed((datetime)99,(datetime)0);
   W33ProtectedRunnerState p;ZeroMemory(p);W33ProtectedInit(p,1,1000,100,90,105);W33ProtectedObserve(p,1001,105,105.1);
   W33ProtectedRunnerSLPlan sl=W33ProtectedStopPlan(p,90,105,105.1,.01,.01,2,0,0);
   ok[30]=sl.valid && sl.can_modify && sl.target_sl==100 && !sl.floor_crossed;
   sl=W33ProtectedStopPlan(p,90,100,100.1,.01,.01,2,0,0);
   ok[31]=sl.valid && sl.floor_crossed && !sl.can_modify;
   sl=W33ProtectedStopPlan(p,100,99.9,100,.01,.01,2,0,0);
   ok[32]=sl.already_protected && !sl.floor_crossed && !sl.can_modify;
   sl=W33ProtectedStopPlan(p,90,100.1,100.2,.01,.01,2,20,0);
   ok[33]=sl.valid && !sl.can_modify && !sl.floor_crossed;
   sl=W33ProtectedStopPlan(p,90,100.1,100.2,.01,.01,2,0,20);
   ok[34]=sl.valid && !sl.can_modify;
   sl=W33ProtectedStopPlan(p,101,105,105.1,.01,.01,2,0,0);
   ok[35]=sl.already_protected && !sl.can_modify;
   sl=W33ProtectedStopPlan(p,90,105,104,.01,.01,2,0,0);
   ok[36]=!sl.valid;
   sl=W33ProtectedStopPlan(p,90,105,105.1,0,.01,2,0,0);
   ok[37]=!sl.valid;
   sl=W33ProtectedStopPlan(p,90,105,105.1,.01,0,2,0,0);
   ok[38]=!sl.valid;
   W33ProtectedRunnerState q;ZeroMemory(q);W33ProtectedInit(q,-1,1000,100,110,95);W33ProtectedObserve(q,1001,94.9,95);
   sl=W33ProtectedStopPlan(q,110,94.9,95,.01,.01,2,0,0);
   ok[39]=sl.can_modify && sl.target_sl==100;
   sl=W33ProtectedStopPlan(q,110,99.9,100,.01,.01,2,0,0);
   ok[40]=sl.floor_crossed && !sl.can_modify;
   sl=W33ProtectedStopPlan(q,100,100,100.1,.01,.01,2,0,0);
   ok[41]=sl.already_protected && !sl.floor_crossed;
   W33ProtectedRunnerState offgrid;ZeroMemory(offgrid);W33ProtectedInit(offgrid,1,1000,100.001,90.001,105);W33ProtectedObserve(offgrid,1001,105,105.1);
   sl=W33ProtectedStopPlan(offgrid,90.001,105,105.1,.01,.01,2,0,0);
   ok[42]=sl.can_modify && MathAbs(sl.target_sl-100.01)<1e-9;
   ZeroMemory(offgrid);W33ProtectedInit(offgrid,-1,1000,100.001,110.001,95);W33ProtectedObserve(offgrid,1001,94.9,95);
   sl=W33ProtectedStopPlan(offgrid,110.001,94.9,95,.01,.01,2,0,0);
   ok[43]=sl.can_modify && MathAbs(sl.target_sl-100.00)<1e-9;
   ok[44]=a.entry==100 && a.original_sl==90 && a.risk_price==10;
   ok[45]=b.entry==100 && b.original_sl==110 && b.risk_price==10;
   W33ProtectedRunnerState unarmed;ZeroMemory(unarmed);W33ProtectedInit(unarmed,1,1000,100,90,105);
   sl=W33ProtectedStopPlan(unarmed,90,101,101.1,.01,.01,2,0,0);
   ok[46]=!sl.valid && !sl.can_modify;
   ok[47]=!W33ProtectedObserve(unarmed,1001,0,1) && !unarmed.armed;
   int failures=0;for(int i=0;i<48;i++)if(!ok[i]){failures++;Print("PROTECTED_RUNNER_TEST_FAILED case=",i);}
   Print("PROTECTED_RUNNER_TEST_SUMMARY tests=48 failures=",failures);return failures;
  }
#endif
