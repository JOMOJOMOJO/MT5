#ifndef WAVE33_H1_BREAKOUT_WAIT_TESTS_MQH
#define WAVE33_H1_BREAKOUT_WAIT_TESTS_MQH
#include "H1BreakoutWait.mqh"

void W33H1WaitTestCheck(const bool ok,const string name,int &checks,int &failures)
  {checks++;if(!ok){failures++;Print("H1_WAIT_TEST_FAIL ",name);}}

W33HTFLine W33H1WaitTestLine(const string id,const string kind,const double price)
  {
   W33HTFLine line;ZeroMemory(line);line.id=id;line.kind=kind;line.tf=PERIOD_H1;
   line.t1=D'2026.01.01 09:00';line.t2=line.t1;line.p1=price;line.p2=price;
   line.known_at=D'2026.01.01 11:00';line.origin1_known_at=line.known_at;
   line.origin2_known_at=line.known_at;return line;
  }

W33HTFBar W33H1WaitTestBar(const datetime at,const double open,const double high,
                          const double low,const double close)
  {
   W33HTFBar bar;ZeroMemory(bar);bar.time=at;bar.closed_at=at+60;bar.known_at=bar.closed_at;
   bar.open=open;bar.high=high;bar.low=low;bar.close=close;return bar;
  }

int W33H1RunBreakoutWaitTests()
  {
   int checks=0,failures=0;datetime at=D'2026.01.01 12:00';
   W33HTFLine lines[];ArrayResize(lines,1);lines[0]=W33H1WaitTestLine("H","HORIZONTAL_HIGH",105);
   W33H1WaitSelection s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(s.available && s.blocked && s.room_r==0.5,"long ahead near W1 waits",checks,failures);
   s=W33SelectH1Wait(lines,-1,110,120,105,at);
   W33H1WaitTestCheck(s.available && s.blocked && s.room_r==0.5,"short ahead near W1 is symmetric",checks,failures);
   s=W33SelectH1Wait(lines,1,100,90,107.5,at);
   W33H1WaitTestCheck(s.blocked,"quarter R near-W1 boundary is inclusive",checks,failures);
   s=W33SelectH1Wait(lines,1,100,90,107.5001,at);
   W33H1WaitTestCheck(!s.blocked && s.reason=="NEAREST_H1_NOT_NEAR_W1","beyond quarter R does not wait",checks,failures);
   lines[0].p1=110;lines[0].p2=110;s=W33SelectH1Wait(lines,1,100,90,110,at);
   W33H1WaitTestCheck(s.blocked && s.room_r==1,"one R obstacle boundary inclusive",checks,failures);
   lines[0].p1=110.0001;lines[0].p2=110.0001;s=W33SelectH1Wait(lines,1,100,90,110,at);
   W33H1WaitTestCheck(!s.blocked && s.reason=="NEAREST_H1_BEYOND_1R","beyond one R does not wait",checks,failures);
   lines[0]=W33H1WaitTestLine("H","HORIZONTAL_HIGH",100);s=W33SelectH1Wait(lines,1,100,90,100,at);
   W33H1WaitTestCheck(s.available && !s.blocked && s.reason=="NO_H1_AHEAD","at entry is not ahead",checks,failures);
   lines[0].p1=99;lines[0].p2=99;s=W33SelectH1Wait(lines,1,100,90,99,at);
   W33H1WaitTestCheck(s.available && !s.blocked,"behind entry does not wait",checks,failures);

   ArrayResize(lines,2);lines[0]=W33H1WaitTestLine("near","TREND_HIGH",102);
   lines[1]=W33H1WaitTestLine("convenient","HORIZONTAL_HIGH",108);
   s=W33SelectH1Wait(lines,1,100,90,108,at);
   W33H1WaitTestCheck(!s.blocked && s.line.id=="near","choose nearest FIRST, not any convenient W1-near line",checks,failures);
   lines[0]=W33H1WaitTestLine("h","HORIZONTAL_HIGH",105);
   lines[1]=W33H1WaitTestLine("c","CHANNEL_BASE",105);
   s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(s.blocked && s.line.id=="c","channel alias wins horizontal tie",checks,failures);
   ArrayResize(lines,3);lines[2]=W33H1WaitTestLine("t","TREND_LOW",105);
   s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(s.line.id=="t","trend wins channel alias tie",checks,failures);
   lines[0]=W33H1WaitTestLine("a","TREND_HIGH",105);s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(s.line.id=="a","same-rank exact tie has stable lexical id",checks,failures);
   W33HTFLine swap=lines[0];lines[0]=lines[2];lines[2]=swap;s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(s.line.id=="a","tie result independent of iteration order",checks,failures);
   lines[1]=W33H1WaitTestLine("closer","HORIZONTAL_LOW",104.999999);
   s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(s.line.id=="closer","family priority never hides a genuinely nearer line",checks,failures);

   ArrayResize(lines,1);lines[0]=W33H1WaitTestLine("future","TREND_HIGH",105);lines[0].known_at=at+1;
   s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(!s.available && !s.blocked,"future line is unavailable-allow",checks,failures);
   lines[0].known_at=at;s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(s.available && s.blocked,"line known exactly at decision is selectable",checks,failures);
   lines[0].tf=PERIOD_H4;s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(!s.available && !s.blocked,"H4 is not accidentally used for H1 policy",checks,failures);
   lines[0]=W33H1WaitTestLine("bad","UNKNOWN",105);s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(!s.available,"unknown geometry kind unavailable",checks,failures);
   lines[0]=W33H1WaitTestLine("bad","TREND_HIGH",105);lines[0].t2=lines[0].known_at+1;
   s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(!s.available,"future anchor cannot masquerade as known line",checks,failures);
   ArrayResize(lines,0);s=W33SelectH1Wait(lines,1,100,90,105,at);
   W33H1WaitTestCheck(!s.available && !s.blocked,"empty H1 history is unavailable-allow",checks,failures);
   ArrayResize(lines,1);lines[0]=W33H1WaitTestLine("H","HORIZONTAL_HIGH",105);
   s=W33SelectH1Wait(lines,0,100,90,105,at);
   W33H1WaitTestCheck(!s.available && !s.blocked,"invalid direction unavailable",checks,failures);
   s=W33SelectH1Wait(lines,1,100,100,105,at);
   W33H1WaitTestCheck(!s.available && !s.blocked,"zero R is invalid",checks,failures);
   s=W33SelectH1Wait(lines,1,100,110,105,at);
   W33H1WaitTestCheck(!s.available,"wrong-side SL is invalid",checks,failures);
   s=W33SelectH1Wait(lines,1,EMPTY_VALUE,90,105,at);
   W33H1WaitTestCheck(!s.available,"missing executable entry invalid",checks,failures);

   s=W33SelectH1Wait(lines,1,100,90,105,at);W33H1WaitState state;
   W33H1WaitTestCheck(W33ArmH1Wait(state,s,1,100,90,at,60),"valid wait arms",checks,failures);
   W33H1WaitTestCheck(state.active && state.armed_at==at && state.deadline==at+3600 &&
      state.original_sl==90 && state.original_risk==10 && state.last_bar_close==0,"state freezes original plan and wall-clock deadline",checks,failures);
   lines[0].p1=108;lines[0].p2=108;
   W33H1WaitTestCheck(state.line.p1==105 && state.line.p2==105,"later source mutation cannot retarget frozen line",checks,failures);
   W33H1WaitTestCheck(W33H1WaitQuoteCancel(state,at+1,90,91)=="H1_WAIT_INITIAL_SL_TOUCHED","long executable Bid stop touch cancels",checks,failures);
   W33H1WaitTestCheck(W33H1WaitQuoteCancel(state,at+1,90.01,91)=="","long above initial SL remains active",checks,failures);
   W33H1WaitTestCheck(W33H1WaitQuoteCancel(state,state.deadline,80,81)=="H1_WAIT_EXPIRED","expiry takes precedence over simultaneous SL",checks,failures);
   W33H1WaitTestCheck(W33H1WaitQuoteCancel(state,state.deadline,106,107)=="H1_WAIT_EXPIRED","expiry also precedes favorable quote",checks,failures);
   W33H1WaitTestCheck(W33H1WaitQuoteCancel(state,at+1,EMPTY_VALUE,107)=="H1_WAIT_INVALID_QUOTE","missing quote cannot allow release",checks,failures);
   W33H1WaitTestCheck(W33H1WaitQuoteCancel(state,at+1,108,107)=="H1_WAIT_INVALID_QUOTE","crossed quote rejected",checks,failures);
   W33H1WaitTestCheck(W33H1WaitQuoteCancel(state,at-1,100,101)=="H1_WAIT_INVALID_STATE","backdated quote rejected",checks,failures);

   W33HTFBar bar=W33H1WaitTestBar(at,104,107,103,106);
   W33H1WaitTestCheck(W33ObserveH1Wait(state,bar,104,bar.time),"first complete post-arm M1 favorable close cross releases",checks,failures);
   W33H1WaitTestCheck(state.active && state.last_bar_close==bar.closed_at && state.original_sl==90 &&
      state.original_entry==100 && state.original_risk==10 && state.line.p1==105 && state.deadline==at+3600,
      "cross observation only advances last close; adapter owns submission/disarm",checks,failures);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time),"duplicate candle never releases twice",checks,failures);
   bar=W33H1WaitTestBar(at+60,106,108,105.5,107);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,106,bar.time) && state.last_bar_close==bar.closed_at,"already favorable side is not new breakout",checks,failures);
   W33ArmH1Wait(state,s,1,100,90,at,60);
   bar=W33H1WaitTestBar(at-60,104,107,103,106);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time) && state.last_bar_close==0,"signal/past candle cannot replay crossing",checks,failures);
   bar=W33H1WaitTestBar(at,104,107,103,106);bar.known_at=bar.closed_at-1;
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time) && state.last_bar_close==0,"partial candle rejected",checks,failures);
   bar=W33H1WaitTestBar(at,104,107,103,106);bar.closed_at=at+300;bar.known_at=bar.closed_at;
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time),"M5 cannot silently replace required M1 confirmation",checks,failures);
   bar=W33H1WaitTestBar(at,104,107,103,106);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time-60) && state.last_bar_close==0,"missing prior close prevents gap-cross assertion",checks,failures);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time+60),"future prior close rejected",checks,failures);
   bar.known_at=state.deadline;
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time),"observation exactly at deadline cannot release",checks,failures);
   bar.known_at=state.deadline+1;
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time),"late observation does not backdate release",checks,failures);
   bar=W33H1WaitTestBar(at,104,107,103,105);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time),"close at line is insufficient",checks,failures);
   W33ArmH1Wait(state,s,1,100,90,at,60);bar=W33H1WaitTestBar(at,104,107,103,104.5);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time),"wick-only breakout does not release",checks,failures);
   W33ArmH1Wait(state,s,1,100,90,at,60);bar=W33H1WaitTestBar(at,106,107,103,104);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,106,bar.time),"adverse direction cross does not release",checks,failures);
   W33ArmH1Wait(state,s,1,100,90,at,60);state.line.known_at=at+1;bar=W33H1WaitTestBar(at,104,107,103,106);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time) && state.last_bar_close==0,"line learned inside confirming candle cannot qualify",checks,failures);
   W33ArmH1Wait(state,s,1,100,90,at+30,60);bar=W33H1WaitTestBar(at,104,107,103,106);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time),"candle opened before arming cannot qualify even if closes later",checks,failures);
   bar=W33H1WaitTestBar(at+60,104,107,103,106);
   W33H1WaitTestCheck(W33ObserveH1Wait(state,bar,104,bar.time),"first full candle after mid-minute arming is eligible",checks,failures);
   W33ArmH1Wait(state,s,1,100,90,at,60);bar=W33H1WaitTestBar(at,104,105,103,106);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time) && state.last_bar_close==0,"invalid OHLC leaves state untouched",checks,failures);

   // The frozen object is a slope, not a horizontal price frozen at capture.
   lines[0]=W33H1WaitTestLine("diagonal","TREND_HIGH",105);
   lines[0].t1=at-7200;lines[0].t2=at-3600;lines[0].p1=45;lines[0].p2=75;
   s=W33SelectH1Wait(lines,1,100,90,105,at);W33ArmH1Wait(state,s,1,100,90,at,60);
   bar=W33H1WaitTestBar(at,104,106,103,105.25);
   W33H1WaitTestCheck(!W33ObserveH1Wait(state,bar,104,bar.time),"rising line must be exceeded at close projection, not capture level",checks,failures);
   W33ArmH1Wait(state,s,1,100,90,at,60);bar=W33H1WaitTestBar(at,104,107,103,106);
   W33H1WaitTestCheck(W33ObserveH1Wait(state,bar,104,bar.time),"close beyond rising-line projection confirms",checks,failures);
   W33H1WaitTestCheck(state.line.t1==lines[0].t1 && state.line.t2==lines[0].t2 && state.line.p1==45 &&
      state.line.p2==75 && state.original_sl==90,"observations preserve both frozen diagonal anchors and SL",checks,failures);

   lines[0]=W33H1WaitTestLine("L","HORIZONTAL_LOW",105);s=W33SelectH1Wait(lines,-1,110,120,105,at);
   W33H1WaitTestCheck(W33ArmH1Wait(state,s,-1,110,120,at,60),"short wait arms",checks,failures);
   W33H1WaitTestCheck(W33H1WaitQuoteCancel(state,at+1,119,120)=="H1_WAIT_INITIAL_SL_TOUCHED","short executable Ask stop touch cancels",checks,failures);
   W33H1WaitTestCheck(W33H1WaitQuoteCancel(state,at+1,118,119.99)=="","short Ask below stop remains active",checks,failures);
   bar=W33H1WaitTestBar(at,106,107,103,104);
   W33H1WaitTestCheck(W33ObserveH1Wait(state,bar,106,bar.time),"short close breakout symmetric",checks,failures);
   state.active=false;
   W33H1WaitTestCheck(W33H1WaitQuoteCancel(state,at+1,121,122)=="" &&
      !W33ObserveH1Wait(state,bar,106,bar.time),"completed wait has no further effects",checks,failures);
   W33H1WaitTestCheck(!W33ArmH1Wait(state,s,-1,110,120,at,0) && !state.active,"zero wait duration rejects and clears state",checks,failures);
   W33H1WaitTestCheck(!W33ArmH1Wait(state,s,-1,110,100,at,60),"wrong-side SL cannot arm",checks,failures);
   s.blocked=false;
   W33H1WaitTestCheck(!W33ArmH1Wait(state,s,-1,110,120,at,60),"unblocked selection cannot arm",checks,failures);
   Print("H1_WAIT_TEST_SUMMARY checks=",checks," failures=",failures);return failures;
  }
#endif
