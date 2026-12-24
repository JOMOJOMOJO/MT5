#ifndef WAVE33_CONTINUATION_PATH_TESTS_MQH
#define WAVE33_CONTINUATION_PATH_TESTS_MQH
#include "ContinuationPath.mqh"

int W33RunContinuationPathTests()
  {
   int count=0,failures=0;bool ok[36];
   ok[0]=!W33ContinuationMayStart(100,100);
   ok[1]=W33ContinuationMayStart(100,101);
   ok[2]=!W33ContinuationMayStart(100,99);
   MqlTick tick;ZeroMemory(tick);tick.time_msc=101;tick.bid=99;tick.ask=100;
   ok[3]=W33ContinuationValidQuote(tick);
   ok[4]=W33ContinuationQuote(1,tick)==99;
   ok[5]=W33ContinuationQuote(-1,tick)==100;
   tick.ask=98;ok[6]=!W33ContinuationValidQuote(tick);tick.ask=100;
   tick.bid=0;ok[7]=!W33ContinuationValidQuote(tick);tick.bid=99;
   tick.time_msc=0;ok[8]=!W33ContinuationValidQuote(tick);tick.time_msc=101;
   ok[9]=W33ContinuationWithin(99,100);
   ok[10]=W33ContinuationWithin(100,100);
   ok[11]=!W33ContinuationWithin(101,100);
   ok[12]=W33ContinuationEndpoint(1,99,99,99,100)==1;
   ok[13]=W33ContinuationEndpoint(-1,101,101,99,100)==1;
   ok[14]=W33ContinuationEndpoint(1,98,99,101,100)==2;
   ok[15]=W33ContinuationEndpoint(-1,102,101,101,100)==2;
   ok[16]=W33ContinuationEndpoint(1,99,99,100,100)==1;
   ok[17]=W33ContinuationEndpoint(-1,101,101,100,100)==1;
   ok[18]=W33ContinuationEndpoint(1,100,99,100,100)==3;
   ok[19]=W33ContinuationEndpoint(-1,100,101,100,100)==3;
   ok[20]=W33ContinuationEndpoint(1,100,99,99,100)==0;
   ok[21]=W33ContinuationEndpoint(-1,100,101,99,100)==0;
   ok[22]=W33ContinuationEndpoint(0,100,99,99,100)==-1;
   double peak=1.0,dd=0;
   // Early low precedes a later high: global max-min would incorrectly say2R.
   double path[4]={1.0,0.5,2.5,2.0};
   for(int i=0;i<4;i++){peak=MathMax(peak,path[i]);dd=W33ContinuationGiveback(dd,peak,path[i]);}
   ok[23]=MathAbs(dd-.5)<1e-12;
   dd=W33ContinuationGiveback(dd,peak,-1.2);ok[24]=MathAbs(dd-3.7)<1e-12;
   double value=0;
   ok[25]=W33ContinuationNumber("-1.25e+2",value) && MathAbs(value+125)<1e-12;
   ok[26]=!W33ContinuationNumber("1.2garbage",value);
   ok[27]=!W33ContinuationNumber("nan",value);
   ok[28]=!W33ContinuationNumber("1e",value);
   long stamp=0;ok[29]=W33ContinuationMSC("1735689600000",stamp) && stamp==1735689600000;
   ok[30]=!W33ContinuationMSC("100.0",stamp);
   ok[31]=!W33ContinuationMSC("0",stamp);
   double target=0;
   ok[32]=W33RewardTarget(100,99,1,1.25,.01,2,target) && MathAbs(target-101.25)<1e-9;
   ok[33]=W33RewardTarget(100,101,-1,1.25,.01,2,target) && MathAbs(target-98.75)<1e-9;
   ok[34]=W33RewardTargetReached(1,101.25,101.25);
   ok[35]=W33RewardTargetReached(-1,98.75,98.75);
   for(int i=0;i<ArraySize(ok);i++){count++;if(!ok[i]){failures++;Print("CONTINUATION_TEST_FAILED case=",i);}}
   Print("CONTINUATION_TEST_SUMMARY tests=",count," failures=",failures);return failures;
  }
#endif
