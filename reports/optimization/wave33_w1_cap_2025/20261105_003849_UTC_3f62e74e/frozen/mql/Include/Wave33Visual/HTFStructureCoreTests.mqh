#ifndef WAVE33_HTF_STRUCTURE_CORE_TESTS_MQH
#define WAVE33_HTF_STRUCTURE_CORE_TESTS_MQH
#include "HTFStructureCore.mqh"

// Pure synthetic fixtures only: no history, chart, files, orders, or clock.
void W33HTFTestCheck(const bool ok,const string name,int &checks,int &failures)
  {
   checks++;if(!ok){failures++;Print("HTF_CORE_TEST_FAIL ",name);}
  }

W33HTFBar W33HTFTestBar(const int index,const double high,const double low)
  {
   W33HTFBar bar;ZeroMemory(bar);bar.time=D'2026.01.01 00:00'+index*900;
   bar.closed_at=bar.time+900;bar.known_at=bar.closed_at;
   bar.high=high;bar.low=low;bar.open=(high+low)*0.5;bar.close=bar.open;return bar;
  }

bool W33HTFTestFeed(CWave33HTFCore &core,const double &highs[],const double &lows[],const int count,
                   const datetime bootstrap_known_at=0)
  {
   if(count>ArraySize(highs) || count>ArraySize(lows))return false;
   for(int i=0;i<count;i++)
     {
      W33HTFBar bar=W33HTFTestBar(i,highs[i],lows[i]);
      if(bootstrap_known_at>0)bar.known_at=bootstrap_known_at;
      if(!core.Feed(bar))return false;
     }
   return true;
  }

bool W33HTFTestFind(const CWave33HTFCore &core,const string kind,W33HTFLine &line)
  {
   ZeroMemory(line);W33HTFLine lines[];core.Lines(lines);
   for(int i=0;i<ArraySize(lines);i++)if(lines[i].kind==kind){line=lines[i];return true;}
   return false;
  }

bool W33HTFTestNear(const double actual,const double expected)
  {return MathIsValidNumber(actual) && MathAbs(actual-expected)<1e-9;}

datetime W33HTFTestTime(const int index)
  {return D'2026.01.01 00:00'+index*900;}

int W33HTFRunCoreTests()
  {
   int checks=0,failures=0;
   CWave33HTFCore core;W33HTFLine line,base,parallel;W33HTFPivot pivots[];double value=0;
   W33HTFBar bar=W33HTFTestBar(0,110,100);
   W33HTFTestCheck(!core.Feed(bar),"unconfigured feed rejected",checks,failures);
   W33HTFTestCheck(!core.Configure(PERIOD_CURRENT,2,2,100),"explicit timeframe required",checks,failures);
   W33HTFTestCheck(!core.Configure(PERIOD_M15,0,2,100),"positive left required",checks,failures);
   W33HTFTestCheck(!core.Configure(PERIOD_M15,2,0,100),"positive right required",checks,failures);
   W33HTFTestCheck(!core.Configure(PERIOD_M15,2,2,4),"history must contain complete window",checks,failures);
   W33HTFTestCheck(core.Configure(PERIOD_M15,2,2,5),"exactly one full confirmation window allowed",checks,failures);
   bar.known_at=bar.closed_at-1;
   W33HTFTestCheck(!core.Feed(bar),"unclosed or future source rejected",checks,failures);
   bar=W33HTFTestBar(0,110,100);bar.closed_at++;
   W33HTFTestCheck(!core.Feed(bar),"wrong source period rejected",checks,failures);
   bar=W33HTFTestBar(0,110,100);bar.close=111;
   W33HTFTestCheck(!core.Feed(bar),"OHLC envelope enforced",checks,failures);
   bar=W33HTFTestBar(0,110,100);bar.low=0;
   W33HTFTestCheck(!core.Feed(bar),"zero source price rejected",checks,failures);
   bar=W33HTFTestBar(0,110,100);bar.known_at+=9000;
   W33HTFTestCheck(core.Feed(bar),"valid delayed source accepted",checks,failures);
   W33HTFTestCheck(!core.Feed(bar),"duplicate source rejected",checks,failures);
   W33HTFBar next=W33HTFTestBar(1,111,101);
   W33HTFTestCheck(!core.Feed(next),"availability cannot move backward",checks,failures);
   next.known_at=bar.known_at;
   W33HTFTestCheck(core.Feed(next),"equal bootstrap availability allowed after rejected feed",checks,failures);

   double outside_highs[]={110,111,120,112,113};double outside_lows[]={100,101,90,102,103};
   core.Configure(PERIOD_M15,2,2,100);
   W33HTFTestCheck(W33HTFTestFeed(core,outside_highs,outside_lows,4),"prefix fixture accepted",checks,failures);
   W33HTFTestCheck(core.Pivots(pivots)==0,"two right bars required before pivot exists",checks,failures);
   bar=W33HTFTestBar(4,outside_highs[4],outside_lows[4]);core.Feed(bar);
   W33HTFTestCheck(core.Pivots(pivots)==2 && pivots[0].is_high && !pivots[1].is_high &&
                   pivots[0].time==W33HTFTestTime(2) && pivots[0].known_at==bar.known_at &&
                   pivots[1].known_at==bar.known_at,"outside candle publishes both types at confirmation",checks,failures);
   W33HTFTestCheck(W33HTFTestFind(core,"HORIZONTAL_HIGH",line) && line.p1==120 && line.p2==120 &&
                   W33HTFLineValue(line,bar.closed_at+900,value) && value==120,
                   "latest high horizontal level is constant",checks,failures);
   W33HTFTestCheck(W33HTFTestFind(core,"HORIZONTAL_LOW",line) && line.p1==90,
                   "latest low horizontal level exists",checks,failures);
   W33HTFTestCheck(!W33HTFTestFind(core,"TREND_HIGH",line),"one high cannot fabricate trendline",checks,failures);

   // Unique-pivot detection rejects ties on either side, independently by type.
   outside_highs[0]=120;core.Configure(PERIOD_M15,2,2,100);
   W33HTFTestFeed(core,outside_highs,outside_lows,5);core.Pivots(pivots);
   W33HTFTestCheck(ArraySize(pivots)==1 && !pivots[0].is_high,"equal left high rejects high only",checks,failures);
   outside_highs[0]=110;outside_lows[4]=90;core.Configure(PERIOD_M15,2,2,100);
   W33HTFTestFeed(core,outside_highs,outside_lows,5);core.Pivots(pivots);
   W33HTFTestCheck(ArraySize(pivots)==1 && pivots[0].is_high,"equal right low rejects low only",checks,failures);

   double up_highs[]={110,109,120,112,113};double up_lows[]={100,90,100,95,101};
   core.Configure(PERIOD_M15,1,1,100);W33HTFTestFeed(core,up_highs,up_lows,4);
   W33HTFTestCheck(!W33HTFTestFind(core,"CHANNEL_BASE",base),"unconfirmed second anchor creates no channel",checks,failures);
   bar=W33HTFTestBar(4,up_highs[4],up_lows[4]);core.Feed(bar);
   W33HTFTestCheck(W33HTFTestFind(core,"TREND_LOW",line) && line.p1==90 && line.p2==95 &&
                   W33HTFLineValue(line,line.t1+900,value) && W33HTFTestNear(value,92.5),
                   "two low anchors define time based trendline",checks,failures);
   bool up_base=W33HTFTestFind(core,"CHANNEL_BASE",base),up_parallel=W33HTFTestFind(core,"CHANNEL_PARALLEL",parallel);
   W33HTFTestCheck(up_base && up_parallel && base.channel_direction==1 && !base.channel_parallel &&
                   parallel.channel_parallel && W33HTFTestNear(base.channel_width,27.5) &&
                   W33HTFLineValue(parallel,base.third_time,value) && W33HTFTestNear(value,base.third_price),
                   "rising low channel translates through confirmed high",checks,failures);
   W33HTFTestCheck(up_base && base.known_at==bar.known_at && base.origin2_known_at==bar.known_at &&
                   base.third_known_at==W33HTFTestTime(3)+900 && base.third_known_at<=base.known_at,
                   "channel availability includes all required confirmed points",checks,failures);
   W33HTFLine frozen=base;string original_id=base.id;
   bar=W33HTFTestBar(5,114,102);core.Feed(bar);W33HTFTestFind(core,"CHANNEL_BASE",base);
   W33HTFTestCheck(base.id==original_id && frozen.id==original_id && frozen.known_at<bar.known_at,
                   "unchanged source geometry has stable id and old snapshot remains frozen",checks,failures);
   datetime bootstrap=D'2026.01.02 00:00';core.Configure(PERIOD_M15,1,1,100);
   W33HTFTestFeed(core,up_highs,up_lows,5,bootstrap);W33HTFTestFind(core,"CHANNEL_BASE",base);
   W33HTFTestCheck(base.known_at==bootstrap && base.origin1_known_at==bootstrap &&
                   base.origin2_known_at==bootstrap && base.third_known_at==bootstrap && base.id!=original_id,
                   "late bootstrap cannot backdate any point or reuse historical availability id",checks,failures);

   double no_highs[]={110,111,112,114,115};double no_lows[]={100,90,101,95,102};
   core.Configure(PERIOD_M15,1,1,100);W33HTFTestFeed(core,no_highs,no_lows,5);
   W33HTFTestCheck(W33HTFTestFind(core,"TREND_LOW",line) && !W33HTFTestFind(core,"CHANNEL_BASE",base),
                   "no interval opposite pivot means no channel",checks,failures);

   double outside_interval_highs[]={110,130,120,121,122,123,124};
   double outside_interval_lows[]={100,101,102,90,100,95,101};
   core.Configure(PERIOD_M15,1,1,100);W33HTFTestFeed(core,outside_interval_highs,outside_interval_lows,7);
   W33HTFTestCheck(W33HTFTestFind(core,"HORIZONTAL_HIGH",line) &&
                   !W33HTFTestFind(core,"CHANNEL_BASE",base),"opposite pivot before anchor interval excluded",checks,failures);

   double zero_width_highs[]={110,91,95,94,120,121,122};
   double zero_width_lows[]={100,90,92,93,112,110,115};
   core.Configure(PERIOD_M15,1,1,100);W33HTFTestFeed(core,zero_width_highs,zero_width_lows,7);
   W33HTFTestCheck(W33HTFTestFind(core,"TREND_LOW",line) && !W33HTFTestFind(core,"CHANNEL_BASE",base),
                   "zero width channel rejected",checks,failures);
   zero_width_highs[2]=94;zero_width_highs[3]=93.5;
   core.Configure(PERIOD_M15,1,1,100);W33HTFTestFeed(core,zero_width_highs,zero_width_lows,7);
   W33HTFTestCheck(W33HTFTestFind(core,"TREND_LOW",line) && !W33HTFTestFind(core,"CHANNEL_BASE",base),
                   "opposite on wrong side cannot create negative width channel",checks,failures);

   double down_highs[]={120,130,121,125,122};double down_lows[]={110,109,100,108,107};
   core.Configure(PERIOD_M15,1,1,100);W33HTFTestFeed(core,down_highs,down_lows,5);
   bool down_base=W33HTFTestFind(core,"CHANNEL_BASE",base),down_parallel=W33HTFTestFind(core,"CHANNEL_PARALLEL",parallel);
   W33HTFTestCheck(down_base && down_parallel && base.channel_direction==-1 &&
                   W33HTFTestNear(base.channel_width,27.5) && parallel.p1<base.p1 &&
                   W33HTFLineValue(parallel,base.third_time,value) && W33HTFTestNear(value,100),
                   "falling high channel uses negative residual and positive width",checks,failures);

   double maximum_highs[]={110,109,125,115,140,120,119,118,119};
   double maximum_lows[]={100,90,100,101,102,101,100,95,100};
   core.Configure(PERIOD_M15,1,1,100);W33HTFTestFeed(core,maximum_highs,maximum_lows,9);
   W33HTFTestCheck(W33HTFTestFind(core,"CHANNEL_BASE",base) && W33HTFTestNear(base.channel_width,47.5) &&
                   base.third_time==W33HTFTestTime(4),
                   "channel chooses largest eligible positive residual",checks,failures);

   double choose_highs[]={115,116,130,119,118,119,125,120};double choose_lows[]={105,90,100,101,103,95,104,103};
   core.Configure(PERIOD_M15,1,1,100);W33HTFTestFeed(core,choose_highs,choose_lows,8);
   W33HTFTestCheck(W33HTFTestFind(core,"CHANNEL_BASE",base) && base.channel_direction==-1 &&
                   base.t2==W33HTFTestTime(6),"more recent second source selects falling highs",checks,failures);

   double tie_highs[]={110,120,110,115,110};double tie_lows[]={100,90,100,95,100};
   core.Configure(PERIOD_M15,1,1,100);W33HTFTestFeed(core,tie_highs,tie_lows,5);
   W33HTFTestCheck(W33HTFTestFind(core,"CHANNEL_BASE",base) && base.channel_direction==1,
                   "same second source time deterministically prefers rising lows",checks,failures);
   tie_highs[3]=120;core.Configure(PERIOD_M15,1,1,100);W33HTFTestFeed(core,tie_highs,tie_lows,5);
   W33HTFTestCheck(W33HTFTestFind(core,"TREND_HIGH",line) && line.p1==line.p2 &&
                   W33HTFLineValue(line,line.t2+900,value) && value==120,
                   "separate equal price highs form a valid flat two point line",checks,failures);

   double trim_highs[]={110,120,110,110,110};double trim_lows[]={100,90,100,100,100};
   core.Configure(PERIOD_M15,1,1,3);W33HTFTestFeed(core,trim_highs,trim_lows,3);
   W33HTFTestCheck(core.Pivots(pivots)==2,"trim fixture initially retains outside pivot",checks,failures);
   bar=W33HTFTestBar(3,110,100);core.Feed(bar);bar=W33HTFTestBar(4,110,100);core.Feed(bar);
   W33HTFLine trimmed_lines[];
   W33HTFTestCheck(core.Pivots(pivots)==0 && core.Lines(trimmed_lines)==0,
                   "rolling history expires old pivot geometry without creating tied replacements",checks,failures);

   ZeroMemory(line);
   W33HTFTestCheck(!W33HTFLineValue(line,D'2026.01.01',value) && value==0,"zero geometry unavailable",checks,failures);
   line.t1=D'2026.01.01';line.t2=line.t1;line.p1=100;line.p2=101;
   W33HTFTestCheck(!W33HTFLineValue(line,line.t1,value),"same time unequal prices invalid",checks,failures);
   line.t2=line.t1-900;
   W33HTFTestCheck(!W33HTFLineValue(line,line.t1,value),"reverse anchor order invalid",checks,failures);
   line.t2=line.t1+900;line.p1=100;line.p2=50;
   W33HTFTestCheck(!W33HTFLineValue(line,line.t2+1800,value) && value==0,
                   "nonpositive extrapolation unavailable",checks,failures);
   line.p1=100;line.p2=EMPTY_VALUE;
   W33HTFTestCheck(!W33HTFLineValue(line,line.t1,value),"empty sentinel is not a price",checks,failures);
   Print("HTF_CORE_TEST_RESULT checks=",checks," failures=",failures);
   return failures;
  }

#endif
