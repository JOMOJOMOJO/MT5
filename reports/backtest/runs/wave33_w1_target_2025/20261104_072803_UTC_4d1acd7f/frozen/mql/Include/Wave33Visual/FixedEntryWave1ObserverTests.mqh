#ifndef WAVE33_FIXED_ENTRY_WAVE1_OBSERVER_TESTS_MQH
#define WAVE33_FIXED_ENTRY_WAVE1_OBSERVER_TESTS_MQH
#include "FixedEntryWave1Observer.mqh"

void W33FixedW1TestCheck(const bool ok,const string name,int &checks,int &failures)
  {checks++;if(!ok){failures++;Print("WAVE1_TARGET_TEST_FAIL ",name);}}
bool W33FixedW1TestNear(const double a,const double b)
  {return MathIsValidNumber(a) && MathAbs(a-b)<1e-8;}

// Pure policy/parser tests. They do not claim to execute terminal file I/O,
// broker matching, or chronological tick-path replay.
int W33RunFixedEntryWave1Tests()
  {
   int checks=0,failures=0;W33FixedW1TargetResult r,s;
   r=W33FixedW1ChooseTarget(1,100,90,1,130,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(r.placeable && W33FixedW1TestNear(r.target,129.9),"LONG endpoint interior",checks,failures);
   W33FixedW1TestCheck(W33FixedW1TestNear(r.baseline_target,110) && r.group=="EXTEND","LONG extends beyond fixed1R",checks,failures);
   W33FixedW1TestCheck(W33FixedW1TestNear(r.buffer_price,0.1) && W33FixedW1TestNear(r.target_rr,2.99),"LONG buffer and resultingRR",checks,failures);
   s=W33FixedW1ChooseTarget(1,100,110,-1,70,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(s.placeable && W33FixedW1TestNear(s.target,70.1),"SHORT endpoint interior",checks,failures);
   W33FixedW1TestCheck(W33FixedW1TestNear(s.baseline_target,90) && s.group=="EXTEND","SHORT extends beyond fixed1R",checks,failures);
   W33FixedW1TestCheck(W33FixedW1TestNear(s.target_rr,r.target_rr),"direction mirrorRR symmetry",checks,failures);
   r=W33FixedW1ChooseTarget(1,100,90,1,105,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(r.placeable && W33FixedW1TestNear(r.target,104.9) && r.group=="SHORTEN","LONG caps below fixed1R",checks,failures);
   W33FixedW1TestCheck(W33FixedW1TestNear(r.target_rr,0.49),"smallRR not silently excluded",checks,failures);
   s=W33FixedW1ChooseTarget(1,100,110,-1,95,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(s.placeable && W33FixedW1TestNear(s.target,95.1) && s.group=="SHORTEN","SHORT caps below fixed1R",checks,failures);
   r=W33FixedW1ChooseTarget(1,100,90,1,110.1,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(r.placeable && W33FixedW1TestNear(r.target,110) && r.group=="SAME","exact1R target group",checks,failures);
   r=W33FixedW1ChooseTarget(0,100,90,1,105,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(r.placeable && W33FixedW1TestNear(r.target,110) && r.group=="SHORTEN","baseline stays1R with common W1 group",checks,failures);
   r=W33FixedW1ChooseTarget(0,100,110,-1,70,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(r.placeable && W33FixedW1TestNear(r.target,90) && r.group=="EXTEND","SHORT baseline stays1R",checks,failures);
   r=W33FixedW1ChooseTarget(1,100,90,1,120,0.01,0.01,2,30,10);
   W33FixedW1TestCheck(W33FixedW1TestNear(r.buffer_price,0.3) && W33FixedW1TestNear(r.target,119.7),"spread dominates buffer",checks,failures);
   r=W33FixedW1ChooseTarget(1,100,90,1,120,0.01,0.01,2,10,50);
   W33FixedW1TestCheck(W33FixedW1TestNear(r.buffer_price,0.5) && W33FixedW1TestNear(r.target,119.5),"extra margin dominates buffer",checks,failures);
   r=W33FixedW1ChooseTarget(1,100,90,1,120,0.01,0.25,2,1,1);
   W33FixedW1TestCheck(W33FixedW1TestNear(r.buffer_price,0.25) && W33FixedW1TestNear(r.target,119.75),"one tick minimum buffer",checks,failures);
   r=W33FixedW1ChooseTarget(1,100,90,1,120.13,0.01,0.05,2,5,10);
   W33FixedW1TestCheck(W33FixedW1TestNear(r.target,120.0) && 120.13-r.target>=r.buffer_price-1e-9,"LONG rounds inside not away",checks,failures);
   r=W33FixedW1ChooseTarget(1,100,110,-1,79.87,0.01,0.05,2,5,10);
   W33FixedW1TestCheck(W33FixedW1TestNear(r.target,80.0) && r.target-79.87>=r.buffer_price-1e-9,"SHORT rounds inside not away",checks,failures);
   r=W33FixedW1ChooseTarget(1,100,90,1,100.05,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(!r.placeable && r.group=="NOT_PLACEABLE" && r.reason=="W1_TARGET_NOT_PROFITABLE","nonprofitable LONG target explicit",checks,failures);
   r=W33FixedW1ChooseTarget(1,100,110,-1,99.95,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(!r.placeable && r.reason=="W1_TARGET_NOT_PROFITABLE","nonprofitable SHORT target explicit",checks,failures);
   r=W33FixedW1ChooseTarget(1,100,90,1,100.1,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(!r.placeable,"entry-equal W1 target not a gain",checks,failures);
   r=W33FixedW1ChooseTarget(0,100,90,1,100.05,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(r.placeable && W33FixedW1TestNear(r.target,110) && r.group=="NOT_PLACEABLE","baseline preserved when W1 unavailable",checks,failures);
   r=W33FixedW1ChooseTarget(1,100.03,90.01,1,110.15,0.01,0.01,2,5,10);
   s=W33FixedW1ChooseTarget(1,101.03,90.01,1,110.15,0.01,0.01,2,5,10);
   W33FixedW1TestCheck(W33FixedW1TestNear(r.target,110.05) && W33FixedW1TestNear(s.target,r.target),"W1 price frozen across different fill reference",checks,failures);
   W33FixedW1TestCheck(s.target_rr<r.target_rr,"RR changes with actualfill while fixed target does not",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(2,100,90,1,110,0.01,0.01,2,5,10).placeable,"invalid mode",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,90,0,110,0.01,0.01,2,5,10).placeable,"invalid direction",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,110,1,120,0.01,0.01,2,5,10).placeable,"wrong side initialSL",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,90,1,0,0.01,0.01,2,5,10).placeable,"invalid W1 price",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,0,90,1,120,0.01,0.01,2,5,10).placeable,"invalid entry price",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,0,1,120,0.01,0.01,2,5,10).placeable,"invalid SL price",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,90,1,120,0,0.01,2,5,10).placeable,"invalid point",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,90,1,120,0.01,0,2,5,10).placeable,"invalid tick size",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,90,1,120,0.01,0.01,9,5,10).placeable,"invalid digits",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,90,1,120,0.01,0.001,2,5,10).placeable,"unrepresentable tick grid",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,90,1,120,0.01,0.01,2,-1,10).placeable,"negative spread",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,90,1,120,0.01,0.01,2,5,-1).placeable,"negative extra buffer",checks,failures);
   double outside=2,nan=MathArcsin(outside);
   W33FixedW1TestCheck(!MathIsValidNumber(nan),"NaN fixture",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,nan,90,1,120,0.01,0.01,2,5,10).placeable,"nonfinite entry",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,90,1,nan,0.01,0.01,2,5,10).placeable,"nonfinite endpoint",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1ChooseTarget(1,100,90,1,120,0.01,0.01,2,nan,10).placeable,"nonfinite buffer input",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Known(100,200,300),"strict past endpoint availability",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Known(100,100,100),"equal availability accepted",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1Known(201,200,300),"future endpoint rejected",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1Known(100,301,300),"future signal rejected",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1Known(0,200,300) && !W33FixedW1Known(100,0,300) && !W33FixedW1Known(100,200,0),"missing knowledge rejected",checks,failures);
   double number=0;long msc=0;
   W33FixedW1TestCheck(W33FixedW1Number("123.45",number) && W33FixedW1TestNear(number,123.45),"decimal parser",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Number("-1.2e2",number) && W33FixedW1TestNear(number,-120),"exponent parser",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1Number("",number) && !W33FixedW1Number("+",number) && !W33FixedW1Number("1e",number),"malformed numbers rejected",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1Number("NaN",number) && !W33FixedW1Number("1.2x",number) && !W33FixedW1Number(" 1.2",number),"non-numeric characters rejected",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Milliseconds("1735807800017",msc) && msc==1735807800017,"int64 timestamp parser",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1Milliseconds("1.5",msc) && !W33FixedW1Milliseconds("-100",msc) && !W33FixedW1Milliseconds("1e3",msc),"noninteger timestamps rejected",checks,failures);
   W33FixedW1TestCheck(!W33FixedW1Milliseconds("",msc) && !W33FixedW1Milliseconds("0",msc) && !W33FixedW1Milliseconds("9000000000000000",msc),"timestamp bounds",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Hit(1,112,90,112,100,200)=="TP","LONG TP quote",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Hit(-1,88,110,88,100,200)=="TP","SHORT TP quote",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Hit(1,90,90,112,200,200)=="SL","SL before time close",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Hit(1,112,90,112,200,200)=="TP","TP before time close",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Hit(-1,100,110,88,200,200)=="TIME_LIMIT_24H","time close only when neither target nor stop hit",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Hit(1,100,90,112,100,200)=="","no premature exit",checks,failures);
   W33FixedW1TestCheck(W33FixedW1Hit(1,0,90,112,100,200)=="" && W33FixedW1Hit(0,100,90,112,100,200)=="","bad quote or direction does not invent exit",checks,failures);
   W33FixedW1TestCheck(W33FixedW1ModeName(0)=="RR1_BASELINE" && W33FixedW1ModeName(1)=="W1_TARGET" && W33FixedW1ModeName(2)=="INVALID_MODE","explicit mode labels",checks,failures);
   PrintFormat("WAVE1_TARGET_TEST_SUMMARY checks=%d failures=%d",checks,failures);
   return failures;
  }
#endif
