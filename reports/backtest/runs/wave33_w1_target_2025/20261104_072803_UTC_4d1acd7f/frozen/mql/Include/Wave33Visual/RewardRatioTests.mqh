#ifndef WAVE33_REWARD_RATIO_TESTS_MQH
#define WAVE33_REWARD_RATIO_TESTS_MQH
#include "RewardRatio.mqh"

void W33RewardTestCheck(const bool ok,const string name,int &checks,int &failures)
  {checks++;if(!ok){failures++;Print("REWARD_RATIO_TEST_FAIL ",name);}}
bool W33RewardTestNear(const double a,const double b)
  {return MathIsValidNumber(a) && MathAbs(a-b)<1e-8;}

int W33RunRewardRatioTests()
  {
   int checks=0,failures=0;double target=0;
   double rr[3]={1,1.2,2};
   for(int d=-1;d<=1;d+=2)
     {
      double entry=100,sl=entry-d*10;
      for(int j=0;j<3;j++)
        {
         bool ok=W33RewardTarget(entry,sl,d,rr[j],0.01,2,target);
         W33RewardTestCheck(ok && W33RewardTestNear(target,entry+d*10*rr[j]),
            StringFormat("direction%d requestedRR%.1f target",d,rr[j]),checks,failures);
         W33RewardTestCheck(W33RewardTestNear(d*(target-entry)/(d*(entry-sl)),rr[j]),
            StringFormat("direction%d requestedRR%.1f realized price ratio",d,rr[j]),checks,failures);
         W33RewardTestCheck(W33RewardTargetReached(d,target,target) &&
            !W33RewardTargetReached(d,target-d*0.01,target) &&
            W33RewardTargetReached(d,target+d*0.01,target),
            StringFormat("direction%d requestedRR%.1f executable target boundary",d,rr[j]),checks,failures);
        }
      // A fresh quote and a weighted native fill must feed the SAME pure target
      // calculation. The fixed structural SL is never re-centered on the fill.
      double weighted=(100.0*0.2+100.3*0.1)/0.3;
      bool ok=W33RewardTarget(weighted,sl,d,1.2,0.01,2,target);
      double expected=d>0?112.22:88.22;
      W33RewardTestCheck(ok && W33RewardTestNear(weighted,100.1) && W33RewardTestNear(target,expected),
         StringFormat("direction%d weighted fill target uses original SL",d),checks,failures);
      double requestTarget=0,fillTarget=0;
      W33RewardTestCheck(W33RewardTarget(100,sl,d,1.2,0.01,2,requestTarget) &&
         W33RewardTarget(weighted,sl,d,1.2,0.01,2,fillTarget) &&
         !W33RewardTestNear(requestTarget,fillTarget) && sl==100-d*10,
         StringFormat("direction%d quote drift changes target not original stop",d),checks,failures);
      W33RewardTestCheck(W33RewardTarget(100,sl,d,1.23,0.25,2,target) &&
         W33RewardTestNear(target,d>0?112.5:87.5),
         StringFormat("direction%d quarter tick rounds away",d),checks,failures);
      W33RewardTestCheck(W33RewardTarget(100,sl,d,1.2,0.25,2,target) &&
         W33RewardTestNear(target,d>0?112:88),
         StringFormat("direction%d exact tick does not add tick",d),checks,failures);
      W33RewardTestCheck(!W33RewardTarget(entry,entry+d*10,d,1.2,0.01,2,target) && target==0,
         StringFormat("direction%d wrong side original SL rejected",d),checks,failures);
     }
   W33RewardTestCheck(W33RewardTarget(1.23456,1.23056,1,1.2,0.00001,5,target) &&
      W33RewardTestNear(target,1.23936),"five digit symbol",checks,failures);
   W33RewardTestCheck(W33RewardTarget(84994.68251,84994.58251,1,1.2,0.00001,5,target) &&
      W33RewardTestNear(target,84994.80251),"high-price five-digit tick representation",checks,failures);
   W33RewardTestCheck(W33RewardTarget(167142.40756221,167142.30756221,1,1.2,0.00000001,8,target) &&
      W33RewardTestNear(target,167142.52756221),"high-price eight-digit tick representation",checks,failures);
   W33RewardTestCheck(W33RewardTarget(100,90,1,0.1,0.01,2,target) && target==101,
      "positive RR below1 allowed",checks,failures);
   for(int variant=0;variant<13;variant++)
     {
      double entry=100,sl=90,reward=1.2,tick=0.01;int direction=1,digits=2;
      switch(variant)
        {
         case 0:reward=0;break;
         case 1:reward=-1;break;
         case 2:entry=0;break;
         case 3:sl=0;break;
         case 4:entry=-1;break;
         case 5:sl=-1;break;
         case 6:tick=0;break;
         case 7:tick=-0.01;break;
         case 8:direction=0;break;
         case 9:direction=2;break;
         case 10:digits=-1;break;
         case 11:digits=9;break;
         case 12:sl=entry;break;
        }
      target=999;
      W33RewardTestCheck(!W33RewardTarget(entry,sl,direction,reward,tick,digits,target) && target==0,
         StringFormat("invalid input%d rejected without stale target",variant),checks,failures);
     }
   W33RewardTestCheck(!W33RewardTarget(100,90,1,1.2,0.005,2,target),
      "tick incompatible with quoted precision rejected",checks,failures);
   double outside=2,nan=MathArcsin(outside);
   W33RewardTestCheck(!MathIsValidNumber(nan),"nonfinite fixture",checks,failures);
   W33RewardTestCheck(!W33RewardTarget(100,90,1,nan,0.01,2,target),"NaN RR rejected",checks,failures);
   W33RewardTestCheck(!W33RewardTarget(nan,90,1,1.2,0.01,2,target),"NaN entry rejected",checks,failures);
   W33RewardTestCheck(!W33RewardTarget(100,nan,1,1.2,0.01,2,target),"NaN original SL rejected",checks,failures);
   W33RewardTestCheck(!W33RewardTarget(100,90,1,1.2,nan,2,target),"NaN tick rejected",checks,failures);
   W33RewardTestCheck(!W33RewardTarget(100,90,1,1e308,0.01,2,target),"overflow target rejected",checks,failures);
   W33RewardTestCheck(!W33RewardTarget(100,110,-1,20,0.01,2,target),"nonpositive short target rejected",checks,failures);
   W33RewardTestCheck(!W33RewardTargetReached(0,100,100) && !W33RewardTargetReached(1,nan,100) &&
      !W33RewardTargetReached(-1,100,nan) && !W33RewardTargetReached(1,0,100),
      "target reach invalid direction or quote rejected",checks,failures);
   Print("REWARD_RATIO_TEST_SUMMARY checks=",checks," failures=",failures);return failures;
  }
#endif
