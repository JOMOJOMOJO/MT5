#ifndef WAVE33_HTF_HUMAN_CORE_TESTS_MQH
#define WAVE33_HTF_HUMAN_CORE_TESTS_MQH
#include "HTFHumanCore.mqh"

// Pure synthetic observed-prefix tests. No terminal history, chart or orders.
void W33HTFHumanTestCheck(const bool ok,const string name,int &checks,int &failures)
  {checks++;if(!ok){failures++;Print("HTF_HUMAN_TEST_FAIL ",name);}}
datetime W33HTFHumanTestTime(const int index)
  {return D'2026.01.01 00:00'+index*3600;}
bool W33HTFHumanTestNear(const double a,const double b)
  {return MathIsValidNumber(a) && MathAbs(a-b)<1e-8;}
W33HTFBar W33HTFHumanTestBar(const int index)
  {
   W33HTFBar bar;ZeroMemory(bar);bar.time=W33HTFHumanTestTime(index);
   bar.closed_at=bar.time+3600;bar.known_at=bar.closed_at;
   bar.high=115;bar.low=109;bar.open=112;bar.close=112;return bar;
  }
// Fixture modes modify prices, never inject fabricated pivots.
// 0: rising A18=100 B26=104 C22=120; 1: decreasing lows;
// 2: body cuts A/B; 3: no opposite pivot; 4: anchors too close;
// 5: independent third contact; 6: near contact only four bars after B;
// 7: break after confirmed third; 8: break before third can be confirmed;
// 9: wick crosses while the body stays on the correct side;
// 10/11: close endpoint cuts a rising line even though close > open-time line;
// 13: older interior high has a larger residual than the more recent high.
W33HTFBar W33HTFHumanTestFixture(const int index,const int mode,const bool mirror=false,
                               const datetime bootstrap=0)
  {
   W33HTFBar bar=W33HTFHumanTestBar(index);
   if(index==18)bar.low=mode==1?105:100;
   if(index==26 && mode!=4)bar.low=mode==1?100:104;
   if(index==22 && mode!=3 && mode!=4)bar.high=120;
   if(mode==4){if(index==22)bar.low=104;if(index==20)bar.high=120;}
   if(mode==2 && index==22){bar.open=101;bar.close=101;bar.low=100.5;}
   if(mode==9 && index==22)bar.low=101;
   if(mode==10 && index==22){bar.close=102.05;bar.low=102;}
   if(mode==11 && index==26)bar.close=104.05;
   if(mode==13)
     {
      if(index==26){bar.low=109;bar.high=125;}
      if(index==22)bar.high=130;
      if(index==30)bar.low=106;
     }
   if((mode==5 || mode==7 || mode==8) && index==34)bar.low=108;
   if(mode==6 && index==30)bar.low=106;
   if(mode==7 && index==40){bar.close=105;bar.low=104;}
   if(mode==8 && index==35){bar.close=108.25;bar.low=108.2;}
   if(mirror)
     {
      double high=220-bar.low,low=220-bar.high;
      bar.high=high;bar.low=low;bar.open=220-bar.open;bar.close=220-bar.close;
     }
   if(bootstrap>0)bar.known_at=bootstrap;return bar;
  }
bool W33HTFHumanTestFeed(CWave33HTFHumanCore &core,const int count,const int mode=0,
                        const bool mirror=false,const datetime bootstrap=0)
  {
   for(int i=0;i<count;i++)if(!core.Feed(W33HTFHumanTestFixture(i,mode,mirror,bootstrap)))return false;
   return true;
  }
bool W33HTFHumanTestFind(const CWave33HTFHumanCore &core,const string kind,W33HTFLine &line)
  {
   ZeroMemory(line);W33HTFLine lines[];core.Lines(lines);
   for(int i=0;i<ArraySize(lines);i++)if(lines[i].kind==kind){line=lines[i];return true;}return false;
  }
int W33HTFRunHumanCoreTests()
  {
   int checks=0,failures=0;CWave33HTFHumanCore core;
   W33HTFLine line,base,parallel;W33HTFHumanQuality q,parallel_q;W33HTFPivot points[];W33HTFBar bars[];
   double value=0,value2=0;
   W33HTFHumanTestCheck(!core.Feed(W33HTFHumanTestBar(0)),"unconfigured feed rejected",checks,failures);
   W33HTFHumanTestCheck(!core.Configure(PERIOD_CURRENT,2,2,256),"native explicit timeframe required",checks,failures);
   W33HTFHumanTestCheck(!core.Configure(PERIOD_H1,2,2,4),"complete pivot window required",checks,failures);
   W33HTFHumanTestCheck(!core.Configure(PERIOD_H1,2,2,256,-0.01),"negative tick tolerance rejected",checks,failures);
   W33HTFHumanTestCheck(core.Configure(PERIOD_H1,2,2,256,0.05),"valid H1 configuration",checks,failures);
   W33HTFHumanTestCheck(W33HTFHumanTestFeed(core,14),"short ATR prefix accepted",checks,failures);
   W33HTFHumanTestCheck(!W33HTFHumanTestFind(core,"TREND_LOW",line),"ATR or anchor shortage cannot fabricate TL",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);
   for(int i=0;i<13;i++)
     {
      W33HTFBar short_bar=W33HTFHumanTestBar(i);
      if(i==2)short_bar.low=100;if(i==8)short_bar.low=104;if(i==5)short_bar.high=120;
      core.Feed(short_bar);
     }
   W33HTFHumanTestCheck(core.Pivots(points)>=3 && W33HTFHumanTestFind(core,"HORIZONTAL_LOW",line) &&
                       core.Quality(line,q) && !q.atr_ready && !W33HTFHumanTestFind(core,"TREND_LOW",line),
                       "confirmed separated anchors still require fifteen bars for causal ATR14",checks,failures);

   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,28);
   W33HTFHumanTestCheck(!W33HTFHumanTestFind(core,"TREND_LOW",line),"second anchor waits for both right candles",checks,failures);
   W33HTFHumanTestCheck(core.Feed(W33HTFHumanTestFixture(28,0)),"confirming bar accepted",checks,failures);
   bool has_low=W33HTFHumanTestFind(core,"TREND_LOW",line);
   W33HTFHumanTestCheck(has_low && line.t1==W33HTFHumanTestTime(18) && line.t2==W33HTFHumanTestTime(26) &&
                       line.p1==100 && line.p2==104,"rising support retains actual native low anchors",checks,failures);
   W33HTFHumanTestCheck(has_low && core.Quality(line,q) && q.touches==2 && q.body_clear && q.broken_at==0 &&
                       q.candidate_span==8 && q.atr_ready,"two anchors remain provisional with ATR quality",checks,failures);
   W33HTFHumanTestCheck(has_low && line.known_at==W33HTFHumanTestTime(29) &&
                       line.origin2_known_at==line.known_at && q.assessed_at==line.known_at &&
                       StringFind(line.id,"HUMAN_V1")>=0,"availability never precedes actual second anchor observation",checks,failures);
   W33HTFHumanTestCheck(has_low && q.tolerance>=0.05 && W33HTFHumanTestNear(q.tolerance,MathMax(0.05,q.atr14*0.05)),
                       "tolerance equals max tick and five percent current ATR14",checks,failures);
   W33HTFHumanTestCheck(W33HTFHumanTestFind(core,"HORIZONTAL_LOW",base) && base.t1==base.t2 && base.p1==104 &&
                       W33HTFHumanTestFind(core,"HORIZONTAL_HIGH",parallel) && parallel.p1==120,
                       "latest confirmed levels are separate from trendlines",checks,failures);
   bool has_base=W33HTFHumanTestFind(core,"CHANNEL_BASE",base),has_parallel=W33HTFHumanTestFind(core,"CHANNEL_PARALLEL",parallel);
   W33HTFHumanTestCheck(has_base && has_parallel && base.t1==line.t1 && base.t2==line.t2 &&
                       base.p1==line.p1 && base.p2==line.p2 && base.third_time==W33HTFHumanTestTime(22) &&
                       base.third_price==120 && base.channel_direction==1,
                       "channel records original support A B and opposite C",checks,failures);
   W33HTFHumanTestCheck(has_parallel && W33HTFHumanTestNear(base.channel_width,18) &&
                       W33HTFLineValue(parallel,base.third_time,value) && W33HTFHumanTestNear(value,120) &&
                       W33HTFHumanTestNear(parallel.p2-parallel.p1,base.p2-base.p1),
                       "parallel passes through C with unchanged slope and positive width",checks,failures);
   W33HTFLineValue(base,W33HTFHumanTestTime(45),value);W33HTFLineValue(parallel,W33HTFHumanTestTime(45),value2);
   W33HTFHumanTestCheck(W33HTFHumanTestNear(value2-value,18) && core.Quality(parallel,parallel_q) &&
                       parallel_q.inherited_from_base && StringFind(core.Describe(parallel),"quality_scope=CHANNEL_BASE")>=0,
                       "future parallel width stays fixed and base quality inheritance is explicit",checks,failures);
   W33HTFHumanTestCheck(StringFind(core.Describe(parallel),"| A="+IntegerToString((long)base.t1)+"@100.")>=0 &&
                       StringFind(core.Describe(parallel),"geometry_p1=118.")>=0,
                       "parallel description distinguishes original A B pivots from shifted drawing geometry",checks,failures);
   string old_id=line.id;datetime old_known=line.known_at;core.Feed(W33HTFHumanTestFixture(29,0));
   W33HTFHumanTestFind(core,"TREND_LOW",line);core.Quality(line,q);
   W33HTFHumanTestCheck(line.id==old_id && line.known_at==old_known && q.assessed_at==W33HTFHumanTestTime(30),
                       "unchanged geometry preserves first availability while assessment advances",checks,failures);

   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,29,1);
   W33HTFHumanTestCheck(!W33HTFHumanTestFind(core,"TREND_LOW",line),"decreasing lows cannot form rising support",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,29,1,true);
   W33HTFHumanTestCheck(!W33HTFHumanTestFind(core,"TREND_HIGH",line),"increasing highs cannot form falling resistance",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,29,2);
   W33HTFHumanTestCheck(!W33HTFHumanTestFind(core,"TREND_LOW",line),"body below rising line rejects geometry rather than floating above price",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,29,2,true);
   W33HTFHumanTestCheck(!W33HTFHumanTestFind(core,"TREND_HIGH",line),"body above falling line rejects mirrored geometry",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,29,10);
   W33HTFHumanTestCheck(!W33HTFHumanTestFind(core,"TREND_LOW",line),
                       "interior close is compared with close-time line rather than open-time line",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,29,11);
   W33HTFHumanTestCheck(!W33HTFHumanTestFind(core,"TREND_LOW",line),
                       "second anchor candle close is included in endpoint clearance",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,29,3);
   W33HTFHumanTestCheck(!W33HTFHumanTestFind(core,"TREND_LOW",line) && !W33HTFHumanTestFind(core,"CHANNEL_BASE",base),
                       "absence of an interior opposite pivot rejects TL and channel",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,25,4);
   W33HTFHumanTestCheck(!W33HTFHumanTestFind(core,"TREND_LOW",line),"anchor separation less than full pivot window rejected",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,29,9);
   W33HTFHumanTestCheck(W33HTFHumanTestFind(core,"TREND_LOW",line) && core.Quality(line,q) && q.body_clear && q.wick_penetrations>0,
                       "wick penetration is observable while correct side body endpoints remain eligible",checks,failures);

   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,36,5);
   W33HTFHumanTestFind(core,"TREND_LOW",line);core.Quality(line,q);
   W33HTFHumanTestCheck(q.touches==2 && q.third_contact_time==0,"unconfirmed later low cannot serve as third contact",checks,failures);
   core.Feed(W33HTFHumanTestFixture(36,5));W33HTFHumanTestFind(core,"TREND_LOW",line);core.Quality(line,q);
   W33HTFHumanTestCheck(q.touches==3 && q.third_contact_time==W33HTFHumanTestTime(34) &&
                       q.third_contact_known_at==W33HTFHumanTestTime(37) && line.t2==W33HTFHumanTestTime(26),
                       "independent third contact becomes valid only after native confirmation",checks,failures);
   W33HTFHumanTestCheck(StringFind(core.Describe(line),"state=THREE_POINT_CONFIRMED")>=0,
                       "third point confirmed state is explicit in audit description",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,33,6);
   W33HTFHumanTestFind(core,"TREND_LOW",line);core.Quality(line,q);
   W33HTFHumanTestCheck(q.touches==2 && q.third_contact_time==0,"only four observed candles between contacts cannot inflate touch count",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,41,7);
   W33HTFHumanTestFind(core,"TREND_LOW",line);core.Quality(line,q);
   W33HTFHumanTestCheck(q.broken_at==W33HTFHumanTestTime(41) && q.break_source_time==W33HTFHumanTestTime(40) &&
                       q.touches==3 && q.third_contact_known_at<q.broken_at,
                       "closed endpoint break is recorded without erasing prior independently confirmed touch",checks,failures);
   W33HTFHumanTestCheck(W33HTFLineValue(line,W33HTFHumanTestTime(41),value) &&
                       W33HTFHumanTestNear(q.break_line_price,value) && StringFind(core.Describe(line),"state=BROKEN_OLD")>=0,
                       "broken line remains explicitly old and uses close time line price",checks,failures);
   core.Feed(W33HTFHumanTestFixture(41,7));core.Feed(W33HTFHumanTestFixture(42,7));
   W33HTFHumanTestFind(core,"TREND_LOW",line);core.Quality(line,q);
   W33HTFHumanTestCheck(q.broken_at==0 && q.touches==2 && line.t2==W33HTFHumanTestTime(40),
                       "active two-anchor replacement outranks a broken formerly three-touch line",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,37,8);
   W33HTFHumanTestFind(core,"TREND_LOW",line);core.Quality(line,q);
   W33HTFHumanTestCheck(q.broken_at>0 && q.touches==2 && q.third_contact_time==0,
                       "earlier pivot time confirmed after first break cannot be a prebreak third touch",checks,failures);

   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,29,0,true);
   W33HTFHumanTestCheck(W33HTFHumanTestFind(core,"TREND_HIGH",line) && line.p1==120 && line.p2==116 &&
                       W33HTFHumanTestFind(core,"CHANNEL_BASE",base) && base.channel_direction==-1 &&
                       W33HTFHumanTestFind(core,"CHANNEL_PARALLEL",parallel) && parallel.p1<base.p1 &&
                       W33HTFLineValue(parallel,base.third_time,value) && W33HTFHumanTestNear(value,100),
                       "falling resistance and lower parallel are symmetric with rising support",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,33,13);
   W33HTFHumanTestCheck(W33HTFHumanTestFind(core,"CHANNEL_BASE",base) && base.third_time==W33HTFHumanTestTime(22) &&
                       base.third_price==130 && W33HTFHumanTestNear(base.channel_width,28),
                       "parallel selects largest outer residual rather than simply latest opposite high",checks,failures);
   datetime bootstrap=W33HTFHumanTestTime(100);core.Configure(PERIOD_H1,2,2,256,0.05);
   W33HTFHumanTestFeed(core,41,7,false,bootstrap);W33HTFHumanTestFind(core,"TREND_LOW",line);core.Quality(line,q);
   W33HTFHumanTestCheck(line.known_at==bootstrap && q.assessed_at==bootstrap && q.broken_at==bootstrap &&
                       q.touches==2 && q.third_contact_time==0,
                       "late bootstrap does not fabricate historical recognition or third touch before simultaneous break",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,37,5,false,bootstrap);
   W33HTFHumanTestFind(core,"TREND_LOW",line);core.Quality(line,q);
   W33HTFHumanTestCheck(q.broken_at==0 && q.touches==2 && q.third_contact_time==0 && line.known_at==bootstrap,
                       "simultaneously bootstrapped points cannot fabricate independent later confirmation",checks,failures);
   core.Configure(PERIOD_H1,2,2,256,0.05);W33HTFHumanTestFeed(core,41,7,false,bootstrap);
   W33HTFBar next=W33HTFHumanTestFixture(41,7);
   W33HTFHumanTestCheck(!core.Feed(next),"availability cannot move backward after delayed observation",checks,failures);
   core.Pivots(points);bool no_future=true;
   for(int i=0;i<ArraySize(points);i++)if(points[i].known_at>bootstrap)no_future=false;
   W33HTFHumanTestCheck(no_future && core.Bars(bars)==41 && bars[0].known_at==bootstrap,
                       "source bars retained separately and no future known pivot published",checks,failures);
   W33HTFLine unknown;ZeroMemory(unknown);
   W33HTFHumanTestCheck(!core.Quality(unknown,q) && StringFind(core.Describe(unknown),"UNAVAILABLE")>=0,
                       "unknown snapshot cannot inherit unrelated current quality",checks,failures);
   core.Configure(PERIOD_H1,2,2,15,0.05);W33HTFHumanTestFeed(core,41);
   core.Bars(bars);core.Pivots(points);bool within=true;
   for(int i=0;i<ArraySize(points);i++)if(points[i].time<bars[0].time)within=false;
   W33HTFHumanTestCheck(ArraySize(bars)==15 && within,"bounded bar history expires unavailable old anchors",checks,failures);
   Print("HTF_HUMAN_TEST_RESULT checks=",checks," failures=",failures);return failures;
  }
#endif
