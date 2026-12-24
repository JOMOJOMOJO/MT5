#ifndef WAVE33_HTF_CHANNEL_SELECTION_TESTS_MQH
#define WAVE33_HTF_CHANNEL_SELECTION_TESTS_MQH
#include "HTFChannelSelection.mqh"
void W33HTFChannelCheck(const bool ok,const string name,int &checks,int &failures)
  {checks++;if(!ok){failures++;Print("HTF_CHANNEL_SELECTION_TEST_FAIL ",name);}}
W33HTFLine W33HTFChannelFixture(const string kind,const double p1,const double p2)
  {
   W33HTFLine line;ZeroMemory(line);line.id=kind;line.kind=kind;line.tf=PERIOD_H1;
   line.t1=D'2026.01.01 01:00';line.t2=D'2026.01.01 05:00';line.p1=p1;line.p2=p2;
   line.known_at=D'2026.01.01 08:00';line.origin1_known_at=D'2026.01.01 04:00';
   line.origin2_known_at=D'2026.01.01 08:00';line.third_time=D'2026.01.01 03:00';
   line.third_known_at=D'2026.01.01 06:00';line.third_price=157;
   line.channel_width=5;line.channel_direction=1;line.channel_parallel=kind=="CHANNEL_PARALLEL";return line;
  }
int W33HTFRunChannelSelectionTests()
  {
   int checks=0,failures=0;datetime at=D'2026.01.01 09:00';int chosen[],nearest=-1,merged=-1;
   W33HTFLine lines[];ArrayResize(lines,3);
   lines[0]=W33HTFChannelFixture("TREND_LOW",150,154);
   lines[1]=W33HTFChannelFixture("CHANNEL_BASE",150,154);
   lines[2]=W33HTFChannelFixture("CHANNEL_PARALLEL",155,159);
   W33HTFChannelCheck(W33HTFChannelPair(lines[1],lines[2],at,0.001),"valid rising pair",checks,failures);
   int count=W33HTFSelectChannelSnapshot(lines,158,at,0.001,true,true,chosen,nearest,merged);
   W33HTFChannelCheck(count==2 && nearest==0 && merged==1 && chosen[0]==1 && chosen[1]==2,"focus TL alias merged into base; both boundaries kept",checks,failures);
   count=W33HTFSelectChannelSnapshot(lines,158,at,0.001,true,false,chosen,nearest,merged);
   W33HTFChannelCheck(count==1 && chosen[0]==0 && merged==-1,"pairs OFF retains old nearest",checks,failures);
   count=W33HTFSelectChannelSnapshot(lines,158,at,0.001,false,true,chosen,nearest,merged);
   W33HTFChannelCheck(count==3 && merged==-1,"full view retains every line",checks,failures);
   lines[0].p1=151;lines[0].p2=155;
   count=W33HTFSelectChannelSnapshot(lines,159,at,0.001,true,true,chosen,nearest,merged);
   W33HTFChannelCheck(count==3 && nearest==0 && merged==-1,"distinct nearest plus pair gives three",checks,failures);
   count=W33HTFSelectChannelSnapshot(lines,163,at,0.001,true,true,chosen,nearest,merged);
   W33HTFChannelCheck(count==2 && nearest==2,"nearest parallel never duplicated",checks,failures);
   W33HTFLine saved=lines[2];lines[2].known_at=at+1;
   count=W33HTFSelectChannelSnapshot(lines,159,at,0.001,true,true,chosen,nearest,merged);
   W33HTFChannelCheck(count==1 && chosen[0]==0,"future parallel cannot complete pair",checks,failures);
   lines[2]=saved;lines[2].third_time++;
   W33HTFChannelCheck(!W33HTFChannelPair(lines[1],lines[2],at,0.001),"different C lineage rejected",checks,failures);
   lines[2]=saved;lines[2].p1+=0.01;
   W33HTFChannelCheck(!W33HTFChannelPair(lines[1],lines[2],at,0.001),"nonparallel offset rejected",checks,failures);
   lines[2]=saved;lines[2].tf=PERIOD_H4;
   W33HTFChannelCheck(!W33HTFChannelPair(lines[1],lines[2],at,0.001),"cross timeframe pair rejected",checks,failures);
   lines[2]=saved;lines[1].third_known_at=at+1;lines[2].third_known_at=at+1;
   W33HTFChannelCheck(!W33HTFChannelPair(lines[1],lines[2],at,0.001),"future C cannot establish pair",checks,failures);
   lines[1]=W33HTFChannelFixture("CHANNEL_BASE",159,155);lines[1].channel_direction=-1;
   lines[2]=W33HTFChannelFixture("CHANNEL_PARALLEL",154,150);lines[2].channel_direction=-1;
   lines[1].third_price=152;lines[2].third_price=152;
   W33HTFChannelCheck(W33HTFChannelPair(lines[1],lines[2],at,0.001),"falling pair symmetric",checks,failures);
   W33HTFLine empty[];count=W33HTFSelectChannelSnapshot(empty,159,at,0.001,true,true,chosen,nearest,merged);
   W33HTFChannelCheck(count==0 && nearest==-1 && ArraySize(chosen)==0,"no lines invents nothing",checks,failures);
   ArrayResize(lines,1);lines[0]=W33HTFChannelFixture("TREND_LOW",150,154);
   count=W33HTFSelectChannelSnapshot(lines,158,at,0.001,true,true,chosen,nearest,merged);
   W33HTFChannelCheck(count==1 && chosen[0]==0,"no channel keeps focus",checks,failures);
   Print("HTF_CHANNEL_SELECTION_TEST_RESULT checks=",checks," failures=",failures);return failures;
  }
#endif
