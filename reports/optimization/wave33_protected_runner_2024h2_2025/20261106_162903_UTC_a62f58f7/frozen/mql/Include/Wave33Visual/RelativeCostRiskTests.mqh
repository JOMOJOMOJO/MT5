#ifndef WAVE33_RELATIVE_COST_RISK_TESTS_MQH
#define WAVE33_RELATIVE_COST_RISK_TESTS_MQH
#include "RelativeCostRisk.mqh"
void W33RelativeRiskCheck(const bool ok,const string name,int &checks,int &failures)
  {checks++;if(!ok){failures++;Print("RELATIVE_COST_RISK_TEST_FAIL ",name);}}
bool W33RelativeRiskNear(const double a,const double b)
  {return MathIsValidNumber(a) && MathIsValidNumber(b) && MathAbs(a-b)<1e-10;}
int W33RunRelativeCostRiskTests()
  {
   int checks=0,failures=0;
   for(int d=-1;d<=1;d+=2)
     {
      double entry=100,sl=100-d*10,point=.001,budget=49.687154321;
      W33RelativeCostRiskResult r=W33RelativeCostRiskPlan(false,d,entry,sl,point,400,budget,.0305,.5);
      W33RelativeRiskCheck(r.valid && !r.applied && r.scale==1 && r.effective_budget==budget,"OFF exact budget direction"+(string)d,checks,failures);
      W33RelativeRiskCheck(r.ratio_known && W33RelativeRiskNear(r.risk_points,10000) && W33RelativeRiskNear(r.ratio,.04),"request geometry direction"+(string)d,checks,failures);
      r=W33RelativeCostRiskPlan(true,d,entry,sl,point,304,50,.0305,.5);
      W33RelativeRiskCheck(r.valid && !r.applied && r.effective_budget==50,"below threshold direction"+(string)d,checks,failures);
      r=W33RelativeCostRiskPlan(true,d,entry,sl,point,305,50,.0305,.5);
      W33RelativeRiskCheck(r.valid && !r.applied && r.effective_budget==50 && W33RelativeRiskNear(r.ratio,.0305),"equal threshold direction"+(string)d,checks,failures);
      r=W33RelativeCostRiskPlan(true,d,entry,sl,point,306,50,.0305,.5);
      W33RelativeRiskCheck(r.valid && r.applied && r.scale==.5 && r.effective_budget==25,"above threshold direction"+(string)d,checks,failures);
      r=W33RelativeCostRiskPlan(true,d,entry,sl,point,0,50,.0305,.5);
      W33RelativeRiskCheck(r.valid && !r.applied && r.ratio==0,"zero spread direction"+(string)d,checks,failures);
      r=W33RelativeCostRiskPlan(true,d,entry,sl,point,306,50,.0305,1);
      W33RelativeRiskCheck(r.valid && !r.applied && r.effective_budget==50,"unit multiplier no increase direction"+(string)d,checks,failures);
     }
   for(int variant=0;variant<12;variant++)
     {
      int d=1;double entry=100,sl=90,point=.01,spread=7,budget=50,threshold=.0305,mult=.5;
      switch(variant)
        {case 0:d=0;break;case 1:entry=0;break;case 2:sl=110;break;case 3:sl=100;break;case 4:point=0;break;
         case 5:spread=-1;break;case 6:budget=0;break;case 7:threshold=0;break;case 8:threshold=1;break;
         case 9:mult=0;break;case 10:mult=1.1;break;case 11:sl=0;break;}
      W33RelativeCostRiskResult r=W33RelativeCostRiskPlan(true,d,entry,sl,point,spread,budget,threshold,mult);
      W33RelativeRiskCheck(!r.valid,"invalid decision input"+(string)variant,checks,failures);
     }
   double outside=2,nan=MathArcsin(outside);
   W33RelativeCostRiskResult r=W33RelativeCostRiskPlan(true,1,100,90,.01,nan,50,.0305,.5);
   W33RelativeRiskCheck(!r.valid,"nonfinite spread",checks,failures);
   r=W33RelativeCostRiskPlan(true,1,100,90,.01,7,nan,.0305,.5);
   W33RelativeRiskCheck(!r.valid,"nonfinite base budget",checks,failures);
   r=W33RelativeCostRiskPlan(true,1,100,90,.01,7,50,nan,.5);
   W33RelativeRiskCheck(!r.valid,"nonfinite threshold",checks,failures);
   r=W33RelativeCostRiskPlan(true,1,100,90,.01,7,50,.0305,nan);
   W33RelativeRiskCheck(!r.valid,"nonfinite multiplier",checks,failures);
   r=W33RelativeCostRiskPlan(false,0,0,0,0,nan,49.687154321,nan,nan);
   W33RelativeRiskCheck(r.valid && r.effective_budget==49.687154321 && r.scale==1,"OFF unused policy does not normalize budget",checks,failures);
   double raw=0,capped=0,volume=0;string reason="";
   bool ok=W33RelativeCostRiskVolume(50,100,.01,.01,100,raw,capped,volume,reason);
   W33RelativeRiskCheck(ok && volume==.5 && raw==.5,"base volume",checks,failures);
   ok=W33RelativeCostRiskVolume(25,100,.01,.01,100,raw,capped,volume,reason);
   W33RelativeRiskCheck(ok && volume==.25,"half volume after budget",checks,failures);
   ok=W33RelativeCostRiskVolume(49.99,100,.01,.01,100,raw,capped,volume,reason);
   W33RelativeRiskCheck(ok && volume==.49,"floor native lot step",checks,failures);
   ok=W33RelativeCostRiskVolume(25,10000,.01,.01,100,raw,capped,volume,reason);
   W33RelativeRiskCheck(!ok && volume==0 && reason=="RISK_SIZE_BELOW_MIN_LOT","below min never increased",checks,failures);
   ok=W33RelativeCostRiskVolume(500,100,.01,.01,2,raw,capped,volume,reason);
   W33RelativeRiskCheck(ok && raw==5 && capped==2 && volume==2,"maximum volume cap",checks,failures);
   ok=W33RelativeCostRiskVolume(1.5,100,.01,.01,100,raw,capped,volume,reason);
   W33RelativeRiskCheck(ok && volume==.01,"round only downward near minimum",checks,failures);
   for(int variant=0;variant<6;variant++)
     {
      double budget=50,loss=100,minimum=.01,step=.01,maximum=100;
      switch(variant){case 0:budget=0;break;case 1:loss=0;break;case 2:minimum=0;break;case 3:step=0;break;case 4:maximum=.001;break;case 5:loss=nan;break;}
      ok=W33RelativeCostRiskVolume(budget,loss,minimum,step,maximum,raw,capped,volume,reason);
      W33RelativeRiskCheck(!ok,"invalid volume input"+(string)variant,checks,failures);
     }
   // Direct equivalence to the legacy arithmetic at both representable and
   // non-even-lot requests. The disabled rule changes neither budget nor size.
   double budgets[]={1.5,25.0,49.99,50.0,500.0};
   for(int i=0;i<ArraySize(budgets);i++)
     {
      double legacy=NormalizeDouble(MathFloor(MathMin(budgets[i]/100.0,2.0)/.01+1e-9)*.01,8);
      ok=W33RelativeCostRiskVolume(budgets[i],100,.01,.01,2,raw,capped,volume,reason);
      W33RelativeRiskCheck(ok && volume==legacy,"legacy OFF native lot expression"+(string)i,checks,failures);
     }
   Print("RELATIVE_COST_RISK_TEST_SUMMARY checks=",checks," failures=",failures);return failures;
  }
#endif
