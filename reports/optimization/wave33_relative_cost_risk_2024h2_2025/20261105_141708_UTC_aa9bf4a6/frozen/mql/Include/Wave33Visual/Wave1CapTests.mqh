#ifndef WAVE33_WAVE1_CAP_TESTS_MQH
#define WAVE33_WAVE1_CAP_TESTS_MQH
#include "Wave1Cap.mqh"
void W33CapCheck(const bool ok,const string name,int &checks,int &failures)
  {checks++;if(!ok){failures++;Print("WAVE1_CAP_TEST_FAIL ",name);}}
bool W33CapNear(const double a,const double b){return MathIsValidNumber(a) && MathAbs(a-b)<1e-8;}
int W33RunWave1CapTests()
  {
   int checks=0,failures=0;
   for(int d=-1;d<=1;d+=2)
     {
      double entry=100,sl=100-d*10,base=100+d*10,peak=100+d*6;
      W33Wave1CapResult frozen=W33FreezeWave1Cap(d,entry,true,peak,.01,.01,2,20,10);
      W33CapCheck(frozen.valid && W33CapNear(frozen.frozen_target,100+d*5.8),"spread buffer direction"+(string)d,checks,failures);
      W33CapCheck(W33CapNear(frozen.minimum_buffer_points,20) && W33CapNear(frozen.effective_buffer_points,20),"effective buffer direction"+(string)d,checks,failures);
      W33Wave1CapResult chosen=W33SelectFrozenWave1Cap(true,d,entry,base,frozen.frozen_target,.01);
      W33CapCheck(chosen.valid && chosen.applied && !chosen.fill_crossed && W33CapNear(chosen.final_tp,frozen.frozen_target),"shorter cap applied direction"+(string)d,checks,failures);
      chosen=W33SelectFrozenWave1Cap(true,d,entry,base,100+d*15,.01);
      W33CapCheck(chosen.valid && !chosen.applied && chosen.final_tp==base,"far W1 never extends direction"+(string)d,checks,failures);
      chosen=W33SelectFrozenWave1Cap(true,d,entry,base,base,.01);
      W33CapCheck(chosen.valid && !chosen.applied && chosen.final_tp==base,"same target preserves bits direction"+(string)d,checks,failures);
      chosen=W33SelectFrozenWave1Cap(false,d,entry,base,0,0);
      W33CapCheck(chosen.valid && !chosen.applied && !chosen.fill_crossed && chosen.final_tp==base,"off exact despite invalid unused geometry direction"+(string)d,checks,failures);
      frozen=W33FreezeWave1Cap(d,entry,true,peak,.01,.25,2,0,0);
      W33CapCheck(frozen.valid && W33CapNear(frozen.frozen_target,100+d*5.75),"at least one quarter tick buffer direction"+(string)d,checks,failures);
      frozen=W33FreezeWave1Cap(d,entry,true,peak+d*.12,.01,.25,2,0,10);
      W33CapCheck(frozen.valid && W33CapNear(frozen.frozen_target,100+d*5.75) && frozen.effective_buffer_points>=25,"inside quarter rounding direction"+(string)d,checks,failures);
      frozen=W33FreezeWave1Cap(d,entry,true,peak,.01,.01,2,1,30);
      W33CapCheck(frozen.valid && W33CapNear(frozen.frozen_target,100+d*5.7),"extra buffer dominates direction"+(string)d,checks,failures);
      // W1 target stays fixed across weighted fill changes. Base RR is rebased
      // with the original SL, while selection cannot re-anchor the endpoint.
      double immutable=100+d*5.8,fill=100+d*.2,fillbase=0;
      bool valid=W33RewardTarget(fill,sl,d,1,.01,2,fillbase);
      chosen=W33SelectFrozenWave1Cap(true,d,fill,fillbase,immutable,.01);
      W33CapCheck(valid && chosen.final_tp==immutable && chosen.frozen_target==immutable && sl==100-d*10,"fill rebase retains cap and SL direction"+(string)d,checks,failures);
      fill=100+d*6;valid=W33RewardTarget(fill,sl,d,1,.01,2,fillbase);
      chosen=W33SelectFrozenWave1Cap(true,d,fill,fillbase,immutable,.01);
      W33CapCheck(valid && chosen.valid && chosen.fill_crossed && chosen.final_tp==immutable,"crossed fill retains immutable target direction"+(string)d,checks,failures);
      W33CapCheck(!W33RewardTargetReached(d,immutable-d*.01,chosen.final_tp),"fill crossing alone cannot force quote exit direction"+(string)d,checks,failures);
      W33CapCheck(W33RewardTargetReached(d,immutable,chosen.final_tp),"actual executable quote reaching frozen cap permits close direction"+(string)d,checks,failures);
      chosen=W33SelectFrozenWave1Cap(true,d,immutable,base,immutable,.01);
      W33CapCheck(chosen.valid && chosen.fill_crossed,"fill equal cap retains immutable target direction"+(string)d,checks,failures);
      frozen=W33FreezeWave1Cap(d,entry,true,entry+d*.1,.01,.01,2,20,10);
      W33CapCheck(!frozen.valid && frozen.reason=="W1_CAP_NOT_PROFITABLE_AT_ORDER","nonprofit cap before order no fallback direction"+(string)d,checks,failures);
      double oldcap=100+d*15;fill=100-d*4;valid=W33RewardTarget(fill,sl,d,1,.01,2,fillbase);
      chosen=W33SelectFrozenWave1Cap(true,d,fill,fillbase,oldcap,.01);
      W33CapCheck(valid && chosen.final_tp==fillbase && !chosen.applied,"favorable fill never forces far old cap direction"+(string)d,checks,failures);
     }
   for(int variant=0;variant<10;variant++)
     {
      int d=1,digits=2;double entry=100,peak=106,point=.01,tick=.01,spread=20,extra=10;bool fixed=true;
      switch(variant)
        {case 0:d=0;break;case 1:fixed=false;break;case 2:point=0;break;case 3:tick=0;break;case 4:digits=-1;break;case 5:digits=9;break;case 6:spread=-1;break;case 7:extra=-1;break;case 8:entry=0;break;case 9:tick=.005;break;}
      W33Wave1CapResult r=W33FreezeWave1Cap(d,entry,fixed,peak,point,tick,digits,spread,extra);
      W33CapCheck(!r.valid,"invalid freeze input"+(string)variant,checks,failures);
     }
   double outside=2,nan=MathArcsin(outside);
   W33Wave1CapResult r=W33FreezeWave1Cap(1,100,true,nan,.01,.01,2,20,10);
   W33CapCheck(!r.valid,"nonfinite peak",checks,failures);
   r=W33SelectFrozenWave1Cap(true,1,100,110,nan,.01);W33CapCheck(!r.valid,"nonfinite frozen target",checks,failures);
   r=W33SelectFrozenWave1Cap(true,1,100,110,0,.01);W33CapCheck(!r.valid,"zero frozen target no fallback",checks,failures);
   r=W33SelectFrozenWave1Cap(false,0,0,110.123456789,0,0);W33CapCheck(r.valid && r.final_tp==110.123456789,"OFF unmodified bits",checks,failures);
   Print("WAVE1_CAP_TEST_SUMMARY checks=",checks," failures=",failures);return failures;
  }
#endif
