#ifndef WAVE33_STRUCTURAL_BREAK_TESTS_MQH
#define WAVE33_STRUCTURAL_BREAK_TESTS_MQH
#include "Wave1StructuralBreak.mqh"

// Specify the long example once. Direction -1 reflects every candle and pivot,
// so the same cases exercise the initiating higher high and protected low.
class CWave33StructuralBreakFixture
  {
private:
   int m_direction;
   W33Pivot m_olderHigh,m_newerHigh,m_olderLow,m_newerLow;
   MqlRates m_bars[];
   CWave33StructuralBreak m_tracker;
   void Pivot(W33Pivot &p,const bool high,const datetime at,const double price)
     {
      ZeroMemory(p);p.tf=PERIOD_M5;p.time=at;p.known_at=at+2;
      p.is_high=m_direction>0 ? high : !high;
      p.price=Price(price);
     }
public:
   W33Pivot level,origin;
   double Price(const double v) const { return m_direction>0 ? v : 300-v; }
   void Shape(const datetime h1,const double high1,const datetime h2,const double high2,
              const datetime l1,const double low1,const datetime l2,const double low2)
     {
      Pivot(m_olderHigh,true,h1,high1);Pivot(m_newerHigh,true,h2,high2);
      Pivot(m_olderLow,false,l1,low1);Pivot(m_newerLow,false,l2,low2);
     }
   void Begin(const int direction)
     {
      m_direction=direction;ArrayResize(m_bars,0);m_tracker.Reset();
      Shape(20,110,40,105,10,100,30,95);
      Bar(30,98,101,95);Bar(40,102,105,99);
     }
   void Bar(const datetime at,const double close,const double high,const double low)
     {
      int next=ArraySize(m_bars);ArrayResize(m_bars,next+1);
      MqlRates b;ZeroMemory(b);b.time=at;b.close=Price(close);b.open=b.close;
      b.high=Price(m_direction>0 ? high : low);b.low=Price(m_direction>0 ? low : high);
      m_bars[next]=b;
     }
   bool Search(const bool counter)
     {
      if(m_direction>0)
         return m_tracker.Update(1,counter,m_olderHigh,m_newerHigh,m_olderLow,m_newerLow,m_bars,level,origin);
      return m_tracker.Update(-1,counter,m_olderLow,m_newerLow,m_olderHigh,m_newerHigh,m_bars,level,origin);
     }
  };

void W33StructuralBreakTestCheck(const bool ok,const int direction,const string name,int &checks,int &failures)
  {
   checks++;
   if(!ok){failures++;Print("STRUCTURAL_BREAK_TEST_FAIL direction=",direction," ",name);}
  }

int W33RunStructuralBreakTests()
  {
   int checks=0,failures=0;
   CWave33StructuralBreakFixture f;
   for(int d=-1;d<=1;d+=2)
     {
      f.Begin(d);f.Bar(50,106,108,100);
      W33StructuralBreakTestCheck(!f.Search(true),d,"internal line crossed",checks,failures);
      f.Bar(60,109,111,101);
      W33StructuralBreakTestCheck(!f.Search(false),d,"wick only",checks,failures);
      f.Bar(70,110,111,106);
      W33StructuralBreakTestCheck(!f.Search(false),d,"close at level",checks,failures);
      f.Bar(80,111,112,106);
      W33StructuralBreakTestCheck(f.Search(false) && f.level.time==20 && f.level.price==f.Price(110) &&
                                 f.origin.time==30 && f.origin.price==f.Price(95),
                                 d,"protected level retained through internal swings",checks,failures);
      f.Bar(90,109,111,106);
      W33StructuralBreakTestCheck(!f.Search(true),d,"return after structural break",checks,failures);
      f.Bar(100,112,113,106);
      W33StructuralBreakTestCheck(!f.Search(true),d,"old pair not reused",checks,failures);

      f.Begin(d);f.Shape(5,115,20,110,10,100,30,95);f.Bar(50,111,112,99);
      W33StructuralBreakTestCheck(f.Search(true) && f.level.time==20 && f.origin.time==30,
                                 d,"latest opposite pivot preceded origin",checks,failures);

      f.Begin(d);f.Bar(41,106,108,100);
      W33StructuralBreakTestCheck(!f.Search(true),d,"countertrend not fully known",checks,failures);
      f.Bar(50,111,112,99);
      W33StructuralBreakTestCheck(f.Search(true),d,"known before crossing bar",checks,failures);

      f.Begin(d);f.Bar(50,111,112,104);f.Bar(60,103,106,98);f.Bar(70,111,113,101);
      W33StructuralBreakTestCheck(!f.Search(true),d,"no recross after historical pre-eligibility break",checks,failures);

      f.Begin(d);f.Bar(50,106,107,98);
      W33StructuralBreakTestCheck(!f.Search(true),d,"armed",checks,failures);
      f.Bar(60,99,106,93);
      W33StructuralBreakTestCheck(!f.Search(false),d,"new trend extreme retires old origin",checks,failures);
      f.Bar(63,106,107,94);f.Shape(20,110,40,105,30,95,60,93);
      W33StructuralBreakTestCheck(f.Search(true) && f.level.time==40 && f.origin.time==60,
                                 d,"new extreme takes its own initiating pivot",checks,failures);

      f.Begin(d);f.Bar(50,111,112,94);
      W33StructuralBreakTestCheck(!f.Search(true),d,"simultaneous new extreme and break",checks,failures);
     }
   Print("STRUCTURAL_BREAK_TEST_SUMMARY checks=",checks," failures=",failures);
   return failures;
  }
#endif
