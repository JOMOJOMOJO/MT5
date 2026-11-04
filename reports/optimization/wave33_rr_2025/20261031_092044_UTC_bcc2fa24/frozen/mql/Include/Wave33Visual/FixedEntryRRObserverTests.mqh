#ifndef WAVE33_FIXED_ENTRY_RR_OBSERVER_TESTS_MQH
#define WAVE33_FIXED_ENTRY_RR_OBSERVER_TESTS_MQH
#include "FixedEntryRRObserver.mqh"

void W33FixedRRTestCheck(const bool ok,const string name,int &checks,int &failures)
  {checks++;if(!ok){failures++;Print("FIXED_ENTRY_RR_TEST_FAIL ",name);}}

int W33RunFixedEntryRRObserverTests()
  {
   int checks=0,failures=0;double value=0;
   string good[8]={"1","-1.25",".25","1.","+1.2","1e2","-1.2E-3","0"};
   for(int i=0;i<ArraySize(good);i++)
      W33FixedRRTestCheck(W33FixedRRNumber(good[i],value),"strict numeric accepts "+good[i],checks,failures);
   string bad[12]={""," ","NaN","inf","1x","1;2","1e","1e+","--1",".","+","1.2.3"};
   for(int i=0;i<ArraySize(bad);i++)
      W33FixedRRTestCheck(!W33FixedRRNumber(bad[i],value),"strict numeric rejects "+bad[i],checks,failures);
   long time=0;
   W33FixedRRTestCheck(W33FixedRRMilliseconds("1735807800017",time) && time==1735807800017,
      "millisecond timestamp preserved exactly",checks,failures);
   string badTime[5]={"0","-1","1735807800017.0","1735807800017x","99999999999999999"};
   for(int i=0;i<ArraySize(badTime);i++)
      W33FixedRRTestCheck(!W33FixedRRMilliseconds(badTime[i],time),"malformed milliseconds rejected",checks,failures);
   for(int direction=-1;direction<=1;direction+=2)
     {
      double sl=100-direction*10,expected=100+direction*12;
      W33FixedRRTestCheck(MathAbs(W33FixedRRTarget(100,sl,direction,1.2,0.01,2)-expected)<1e-8,
         "observer target delegates shared reward core",checks,failures);
      double nativeTarget=0;
      W33FixedRRTestCheck(W33RewardTarget(100,sl,direction,1.2,0.01,2,nativeTarget) &&
         nativeTarget==W33FixedRRTarget(100,sl,direction,1.2,0.01,2),
         "native and observer target identical",checks,failures);
      W33FixedRRTestCheck(W33FixedRRHit(direction,sl,sl,expected,100,200)=="SL",
         "executable stop boundary",checks,failures);
      W33FixedRRTestCheck(W33FixedRRHit(direction,expected,sl,expected,100,200)=="TP",
         "executable target boundary",checks,failures);
      W33FixedRRTestCheck(W33FixedRRHit(direction,100,sl,expected,200,200)=="TIME_LIMIT_24H",
         "first executable quote at deadline closes",checks,failures);
      W33FixedRRTestCheck(W33FixedRRHit(direction,100,sl,expected,199,200)=="",
         "no time close before deadline",checks,failures);
      W33FixedRRTestCheck(W33FixedRRHit(direction,sl-direction,sl,expected,201,200)=="SL",
         "broker stop precedence on first quote after gap",checks,failures);
      W33FixedRRTestCheck(W33FixedRRHit(direction,expected+direction,sl,expected,201,200)=="TP",
         "broker target precedence before EA time close",checks,failures);
     }
   W33FixedRRTestCheck(W33FixedRRTarget(100,110,1,1.2,0.01,2)==0,
      "wrong structural stop fails",checks,failures);
   W33FixedRRTestCheck(W33FixedRRHit(0,100,90,112,100,200)=="",
      "invalid direction never claims a stop",checks,failures);
   W33FixedRRTestCheck(W33FixedRRHit(1,0,90,112,100,200)=="",
      "invalid quote never claims a stop",checks,failures);
   W33FixedRRTestCheck(W33FixedRRHit(1,100,90,112,0,200)=="",
      "invalid time never claims a result",checks,failures);
   PrintFormat("FIXED_ENTRY_RR_TEST_SUMMARY checks=%d failures=%d",checks,failures);
   return failures;
  }
#endif
