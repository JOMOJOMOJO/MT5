#ifndef WAVE33_HTF_BREAKOUT_POLICY_TESTS_MQH
#define WAVE33_HTF_BREAKOUT_POLICY_TESTS_MQH
#include "HTFBreakoutPolicy.mqh"

// Synthetic shared fixtures only. No history, chart, clock, files, or orders.
void W33HTFBreakTestCheck(const bool ok,const string name,int &checks,int &failures)
  {
   checks++;if(!ok){failures++;Print("HTF_BREAKOUT_TEST_FAIL ",name);}
  }

W33HTFLine W33HTFBreakTestLine()
  {
   W33HTFLine line;ZeroMemory(line);
   line.id="SYNTHETIC_H1_HORIZONTAL";line.kind="HORIZONTAL_HIGH";line.tf=PERIOD_H1;
   line.t1=D'2026.01.01 10:00';line.t2=line.t1;line.p1=100;line.p2=100;
   line.origin1_known_at=D'2026.01.01 11:00';line.origin2_known_at=line.origin1_known_at;
   line.known_at=D'2026.01.01 11:00';return line;
  }

W33HTFBar W33HTFBreakTestBar(const double open,const double high,const double low,const double close)
  {
   W33HTFBar bar;ZeroMemory(bar);bar.time=D'2026.01.01 12:00';
   bar.closed_at=bar.time+60;bar.known_at=bar.closed_at;
   bar.open=open;bar.high=high;bar.low=low;bar.close=close;return bar;
  }

int W33HTFRunBreakoutPolicyTests()
  {
   int checks=0,failures=0;
   W33HTFLine line=W33HTFBreakTestLine();
   W33HTFBar bar=W33HTFBreakTestBar(99,102,98,101);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==1,
      "M1 closed up crossing H1 geometry",checks,failures);
   bar=W33HTFBreakTestBar(101,102,98,99);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,101,bar.time,0)==-1,
      "closed down crossing is symmetric",checks,failures);
   bar=W33HTFBreakTestBar(99,102,98,99.5);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "upper wick alone is not up crossing",checks,failures);
   bar=W33HTFBreakTestBar(101,102,98,100.5);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,101,bar.time,0)==0,
      "lower wick alone is not down crossing",checks,failures);
   bar=W33HTFBreakTestBar(101,103,100.5,102);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,101,bar.time,0)==0,
      "already above does not repeat up event",checks,failures);
   bar=W33HTFBreakTestBar(99,99.5,97,98);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "already below does not repeat down event",checks,failures);

   bar=W33HTFBreakTestBar(99,102,98,101);line.known_at=bar.time;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==1,
      "line known exactly at bar open is eligible",checks,failures);
   line.known_at=bar.time+1;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "line learned one second into bar cannot explain same bar",checks,failures);
   line.known_at=bar.closed_at;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "same closing foot new line is not a historical crossing",checks,failures);
   line.known_at=bar.closed_at+3600;bar.known_at=line.known_at;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "late bootstrap cannot replay old crossing",checks,failures);
   line=W33HTFBreakTestLine();bar=W33HTFBreakTestBar(99,102,98,101);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time-60,0)==0,
      "missing previous candle prevents gap crossing assertion",checks,failures);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time+60,0)==0,
      "future previous close is rejected",checks,failures);
   bar.known_at=bar.closed_at+10;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==1,
      "delayed observation of genuinely closed bar remains valid",checks,failures);
   bar.closed_at=bar.time+300;bar.known_at=bar.closed_at;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==1,
      "tested bar duration is independent of source line timeframe",checks,failures);

   bar=W33HTFBreakTestBar(100.5,100.8,100.2,100.5);
   line=W33HTFBreakTestLine();line.kind="TREND_HIGH";line.t1=bar.time-120;line.t2=bar.time-60;
   line.p1=103;line.p2=102;line.known_at=bar.time;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,100.5,bar.time,0)==1,
      "falling boundary compares open 101 and closing 100 separately",checks,failures);
   line.p1=98;line.p2=99;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,100.5,bar.time,0)==-1,
      "rising boundary compares open 100 and closing 101 separately",checks,failures);
   bar=W33HTFBreakTestBar(101.5,102.5,101,102);line.p1=103;line.p2=102;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,101.5,bar.time,0)==0,
      "already above falling boundary has no repeated event",checks,failures);

   line=W33HTFBreakTestLine();bar=W33HTFBreakTestBar(99,101,98,100);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "closing exactly at line is not an up break",checks,failures);
   bar=W33HTFBreakTestBar(101,102,99,100);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,101,bar.time,0)==0,
      "closing exactly at line is not a down break",checks,failures);
   bar=W33HTFBreakTestBar(100,102,99,101);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,100,bar.time,0)==1,
      "previous close on line followed by strict above is up break",checks,failures);
   bar=W33HTFBreakTestBar(100,101,98,99);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,100,bar.time,0)==-1,
      "previous close on line followed by strict below is down break",checks,failures);
   bar=W33HTFBreakTestBar(99,102,98,101);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,1)==0,
      "exact positive touch threshold is not up break",checks,failures);
   bar.close=101.25;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,101,bar.time,1)==1,
      "previous close at band edge followed by strict outside counts",checks,failures);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,101.1,bar.time,1)==0,
      "already outside upper band does not repeat",checks,failures);
   bar=W33HTFBreakTestBar(101,102,98,99);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,101,bar.time,1)==0,
      "exact negative touch threshold is not down break",checks,failures);
   bar.close=98.75;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,1)==-1,
      "lower band edge followed by strict outside counts",checks,failures);

   line=W33HTFBreakTestLine();bar=W33HTFBreakTestBar(99,102,98,101);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,-0.1)==0,
      "negative touch is rejected",checks,failures);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,0,bar.time,0)==0,
      "zero previous close is rejected",checks,failures);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,EMPTY_VALUE,bar.time,0)==0,
      "unavailable previous close sentinel is rejected",checks,failures);
   bar.close=EMPTY_VALUE;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "unavailable close sentinel is rejected",checks,failures);
   bar=W33HTFBreakTestBar(99,100,98,101);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "close above high is rejected",checks,failures);
   bar=W33HTFBreakTestBar(99,102,100,101);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "open below low is rejected",checks,failures);
   bar=W33HTFBreakTestBar(99,97,98,101);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "inverted range is rejected",checks,failures);
   bar=W33HTFBreakTestBar(99,102,0,101);
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "nonpositive bar price is rejected",checks,failures);
   bar=W33HTFBreakTestBar(99,102,98,101);bar.known_at=bar.closed_at-1;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "unfinished bar is rejected",checks,failures);
   bar=W33HTFBreakTestBar(99,102,98,101);bar.closed_at=bar.time;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "zero duration bar is rejected",checks,failures);
   bar.closed_at=bar.time-60;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "reversed duration bar is rejected",checks,failures);
   bar=W33HTFBreakTestBar(99,102,98,101);bar.time=0;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,0,0)==0,
      "zero bar time is rejected",checks,failures);
   bar=W33HTFBreakTestBar(99,102,98,101);line.known_at=0;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "unknown line availability is rejected",checks,failures);
   line=W33HTFBreakTestLine();line.t2=line.known_at+1;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "geometry point after alleged availability is rejected",checks,failures);
   line=W33HTFBreakTestLine();line.t1=0;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "malformed anchor time is rejected",checks,failures);
   line=W33HTFBreakTestLine();line.p2=101;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "unequal horizontal geometry is rejected",checks,failures);
   line=W33HTFBreakTestLine();line.t1=bar.time-120;line.t2=bar.time-60;
   line.p1=2;line.p2=1;line.known_at=bar.time;
   W33HTFBreakTestCheck(W33HTFClosedCross(line,bar,99,bar.time,0)==0,
      "nonpositive extrapolated boundary is rejected",checks,failures);

   Print("HTF_BREAKOUT_TEST_SUMMARY checks=",checks," failures=",failures);
   return failures;
  }
#endif
