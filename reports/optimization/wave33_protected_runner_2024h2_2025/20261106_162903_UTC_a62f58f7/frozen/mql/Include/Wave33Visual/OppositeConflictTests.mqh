#ifndef WAVE33_VISUAL_OPPOSITE_CONFLICT_TESTS_MQH
#define WAVE33_VISUAL_OPPOSITE_CONFLICT_TESTS_MQH
#include "OppositeConflict.mqh"
#include "ConnectedPair.mqh"

void W33ConflictTestCheck(const bool ok,const string name,int &checks,int &failures)
  {checks++;if(!ok){failures++;Print("OPPOSITE_CONFLICT_TEST_FAIL ",name);}}

W33Setup W33ConflictTestLeg(const int direction)
  {
   W33Setup s;ZeroMemory(s);s.setup_id=direction>0?"LONG":"SHORT";s.symbol="TEST";
   s.upper_tf=PERIOD_M5;s.lower_tf=PERIOD_M1;s.direction=direction;s.active=true;
   s.wave1_peak_fixed=true;s.state=WAVE2_RETRACEMENT;
   s.candidate_detected_at=1600;s.upper_break_confirmed_at=1500;
   s.wave1_start_time=1000;s.wave1_start_known_at=1300;
   s.wave1_peak_time=2000;s.wave1_peak_known_at=2300;s.last_updated_at=2400;
   s.wave1_start_price=direction>0?100:114;s.wave1_peak_price=direction>0?110:104;
   s.entry_status="CANDIDATE";s.skip_reason="PREEXISTING_NOTE";
   // Non-empty provenance sentinels verify that the new rule never overwrites
   // fields reserved for the older shared-endpoint policy.
   s.connected_opposite_setup_id="KEEP";s.connected_opposite_known_at=900;
   s.connected_shared_time=800;s.connected_shared_price=99;
   return s;
  }

bool W33ConflictTestUnchanged(const W33Setup &s,const W33Setup &before)
  {
   return s.active==before.active && s.entry_status==before.entry_status &&
      s.skip_reason==before.skip_reason && s.last_updated_at==before.last_updated_at &&
      s.setup_id==before.setup_id && s.symbol==before.symbol && s.direction==before.direction &&
      s.wave1_peak_fixed==before.wave1_peak_fixed &&
      s.wave1_peak_time==before.wave1_peak_time && s.wave1_peak_price==before.wave1_peak_price &&
      s.connected_opposite_cancelled==before.connected_opposite_cancelled &&
      s.connected_opposite_setup_id==before.connected_opposite_setup_id &&
      s.connected_opposite_known_at==before.connected_opposite_known_at &&
      s.connected_shared_time==before.connected_shared_time &&
      s.connected_shared_price==before.connected_shared_price;
  }

void W33ConflictTestBadLeg(W33Setup &s,const int variant,const datetime at)
  {
   switch(variant)
     {
      case 0:s.active=false;break;
      case 1:s.wave1_peak_fixed=false;break;
      case 2:s.wave1_extension_pending=true;break;
      case 3:s.position_open=true;break;
      case 4:s.order_sent_at=at-1;break;
      case 5:s.fill_at=at-1;break;
      case 6:s.connected_opposite_cancelled=true;break;
      case 7:s.setup_id="";break;
      case 8:s.direction=0;break;
      case 9:s.direction=2;break;
      case 10:s.symbol="";break;
      case 11:s.symbol="OTHER";break;
      case 12:s.upper_tf=PERIOD_M15;break;
      case 13:s.lower_tf=PERIOD_M5;break;
      case 14:s.candidate_detected_at=0;break;
      case 15:s.candidate_detected_at=at+1;break;
      case 16:s.upper_break_confirmed_at=0;break;
      case 17:s.upper_break_confirmed_at=at+1;break;
      case 18:s.wave1_start_known_at=0;break;
      case 19:s.wave1_start_known_at=at+1;break;
      case 20:s.wave1_peak_known_at=0;break;
      case 21:s.wave1_peak_known_at=at+1;break;
      case 22:s.last_updated_at=at+1;break;
      case 23:s.wave1_start_time=0;break;
      case 24:s.wave1_peak_time=0;break;
      case 25:s.wave1_start_time=s.wave1_start_known_at+1;break;
      case 26:s.wave1_peak_time=s.wave1_peak_known_at+1;break;
      case 27:s.wave1_peak_time=s.wave1_start_time;break;
      case 28:s.wave1_peak_price=s.wave1_start_price;break;
      case 29:s.wave1_peak_price=s.wave1_start_price-s.direction;break;
     }
  }

int W33RunOppositeConflictTests()
  {
   int checks=0,failures=0;datetime at=2500;
   W33Setup a=W33ConflictTestLeg(1),b=W33ConflictTestLeg(-1),beforeA=a,beforeB=b;
   bool accepted=W33InvalidateConfirmedOppositePair(a,b,false,false,at);
   W33ConflictTestCheck(accepted && !a.active && !b.active,"both excluded atomically",checks,failures);
   W33ConflictTestCheck(a.entry_status=="INVALIDATED" && b.entry_status=="INVALIDATED" &&
      a.skip_reason=="OPPOSITE_CONFIRMED_W1_CONFLICT" && b.skip_reason==a.skip_reason &&
      a.last_updated_at==at && b.last_updated_at==at,"canonical reason and observation time",checks,failures);
   W33ConflictTestCheck(!a.connected_opposite_cancelled && !b.connected_opposite_cancelled &&
      a.connected_opposite_setup_id==beforeA.connected_opposite_setup_id &&
      b.connected_opposite_setup_id==beforeB.connected_opposite_setup_id &&
      a.connected_shared_time==beforeA.connected_shared_time && b.connected_shared_time==beforeB.connected_shared_time &&
      a.connected_shared_price==beforeA.connected_shared_price && b.connected_shared_price==beforeB.connected_shared_price &&
      a.connected_opposite_known_at==beforeA.connected_opposite_known_at &&
      b.connected_opposite_known_at==beforeB.connected_opposite_known_at,"no fabricated endpoint connection",checks,failures);
   W33ConflictTestCheck(a.state==beforeA.state && b.state==beforeB.state &&
      a.wave1_peak_price==beforeA.wave1_peak_price && b.wave1_peak_price==beforeB.wave1_peak_price &&
      a.wave1_peak_known_at==beforeA.wave1_peak_known_at && b.wave1_peak_known_at==beforeB.wave1_peak_known_at,
      "wave anchors and lifecycle observations retained",checks,failures);
   W33Setup reverseA=W33ConflictTestLeg(1),reverseB=W33ConflictTestLeg(-1);
   W33ConflictTestCheck(W33InvalidateConfirmedOppositePair(reverseB,reverseA,false,false,at) &&
      W33ConflictTestUnchanged(reverseA,a) && W33ConflictTestUnchanged(reverseB,b),
      "argument and direction order symmetric",checks,failures);
   beforeA=a;beforeB=b;
   W33ConflictTestCheck(!W33InvalidateConfirmedOppositePair(a,b,false,false,at+1) &&
      W33ConflictTestUnchanged(a,beforeA) && W33ConflictTestUnchanged(b,beforeB),"idempotent",checks,failures);
   a=W33ConflictTestLeg(1);b=W33ConflictTestLeg(-1);
   a.candidate_detected_at=at;b.candidate_detected_at=at;
   a.wave1_peak_known_at=at;b.wave1_peak_known_at=at;
   W33ConflictTestCheck(W33InvalidateConfirmedOppositePair(a,b,false,false,at),
      "same knowledge time needs no artificial older candidate",checks,failures);
   a=W33ConflictTestLeg(1);b=W33ConflictTestLeg(-1);
   a.signal_emitted=true;b.signal_emitted=true;a.entry_status="SIGNAL";b.entry_status="SIGNAL";
   W33ConflictTestCheck(W33InvalidateConfirmedOppositePair(a,b,false,false,at),
      "diagnostic signals remain unsubmitted",checks,failures);
   a=W33ConflictTestLeg(1);b=W33ConflictTestLeg(-1);
   // Disjoint spans make clear that price overlap is not an implicit threshold.
   b.wave1_start_price=314;b.wave1_peak_price=304;
   W33ConflictTestCheck(W33InvalidateConfirmedOppositePair(a,b,false,false,at),
      "no price-overlap or shared-endpoint requirement",checks,failures);
   for(int side=0;side<2;side++)
     {
      for(int variant=0;variant<30;variant++)
        {
         a=W33ConflictTestLeg(1);b=W33ConflictTestLeg(-1);
         if(side==0)W33ConflictTestBadLeg(a,variant,at);else W33ConflictTestBadLeg(b,variant,at);
         beforeA=a;beforeB=b;
         bool rejected=!W33InvalidateConfirmedOppositePair(a,b,false,false,at);
         W33ConflictTestCheck(rejected && W33ConflictTestUnchanged(a,beforeA) && W33ConflictTestUnchanged(b,beforeB),
            StringFormat("guard %d side %d is atomic",variant,side),checks,failures);
        }
      a=W33ConflictTestLeg(1);b=W33ConflictTestLeg(-1);beforeA=a;beforeB=b;
      W33ConflictTestCheck(!W33InvalidateConfirmedOppositePair(a,b,side==0,side==1,at) &&
         W33ConflictTestUnchanged(a,beforeA) && W33ConflictTestUnchanged(b,beforeB),
         StringFormat("private submission guard side %d",side),checks,failures);
     }
   a=W33ConflictTestLeg(1);b=W33ConflictTestLeg(-1);b.setup_id=a.setup_id;beforeA=a;beforeB=b;
   W33ConflictTestCheck(!W33InvalidateConfirmedOppositePair(a,b,false,false,at) &&
      W33ConflictTestUnchanged(a,beforeA) && W33ConflictTestUnchanged(b,beforeB),"distinct IDs required",checks,failures);
   a=W33ConflictTestLeg(1);b=W33ConflictTestLeg(1);b.setup_id="OTHER_LONG";beforeA=a;beforeB=b;
   W33ConflictTestCheck(!W33InvalidateConfirmedOppositePair(a,b,false,false,at) &&
      W33ConflictTestUnchanged(a,beforeA) && W33ConflictTestUnchanged(b,beforeB),"same direction rejected",checks,failures);
   a=W33ConflictTestLeg(1);b=W33ConflictTestLeg(-1);beforeA=a;beforeB=b;
   W33ConflictTestCheck(!W33InvalidateConfirmedOppositePair(a,b,false,false,0) &&
      W33ConflictTestUnchanged(a,beforeA) && W33ConflictTestUnchanged(b,beforeB),"invalid decision clock rejected",checks,failures);
   // The old endpoint rule may still exclude a provisional reverse wave. The
   // new confirmed-pair rule must neither replace nor broaden that old rule.
   a=W33ConflictTestLeg(1);b=W33ConflictTestLeg(-1);
   b.wave1_start_time=a.wave1_peak_time;b.wave1_start_price=a.wave1_peak_price;
   b.wave1_start_known_at=a.wave1_peak_known_at;b.candidate_detected_at=2400;
   b.wave1_peak_fixed=false;beforeA=a;beforeB=b;
   W33ConflictTestCheck(!W33InvalidateConfirmedOppositePair(a,b,false,false,at) &&
      W33ConflictTestUnchanged(a,beforeA) && W33ConflictTestUnchanged(b,beforeB),
      "provisional connected reverse wave stays outside new rule",checks,failures);
   W33ConflictTestCheck(W33InvalidateConnectedPairUnordered(a,b,false,false,at,0.01) &&
      a.connected_opposite_cancelled && b.connected_opposite_cancelled &&
      a.skip_reason=="CONNECTED_OPPOSITE_W1_BOTH" && b.skip_reason==a.skip_reason,
      "existing endpoint exclusion remains independent",checks,failures);
   PrintFormat("OPPOSITE_CONFLICT_TEST_SUMMARY checks=%d failures=%d",checks,failures);
   return failures;
  }
#endif
