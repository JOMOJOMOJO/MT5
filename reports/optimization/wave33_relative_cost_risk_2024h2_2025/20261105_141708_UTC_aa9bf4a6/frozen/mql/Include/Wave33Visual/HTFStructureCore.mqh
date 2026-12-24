#ifndef WAVE33_HTF_STRUCTURE_CORE_MQH
#define WAVE33_HTF_STRUCTURE_CORE_MQH

// Pure, bounded, observed-prefix geometry. No terminal/chart/history calls and
// no order decisions. The caller evaluates old lines BEFORE feeding a candle.
#define W33_HTF_STRUCTURE_CORE_VERSION "HTF_STRUCTURE_CORE_V1"

struct W33HTFBar
  {
   datetime time,closed_at,known_at;
   double open,high,low,close;
  };

struct W33HTFPivot
  {
   datetime time,known_at;
   double price;
   bool is_high;
  };

struct W33HTFLine
  {
   string id,kind;
   ENUM_TIMEFRAMES tf;
   datetime known_at,t1,t2,origin1_known_at,origin2_known_at;
   double p1,p2;
   datetime third_time,third_known_at;
   double third_price;
   double channel_width;
   int channel_direction;
   bool channel_parallel;
  };

bool W33HTFValidPrice(const double price)
  {return MathIsValidNumber(price) && price>0 && price<EMPTY_VALUE;}

// t1==t2 is reserved for a horizontal level. Negative/zero extrapolated
// prices and malformed geometry are unavailable, never a fabricated level.
bool W33HTFLineValue(const W33HTFLine &line,const datetime at,double &price)
  {
   price=0;
   if(at<=0 || line.t1<=0 || line.t2<line.t1 ||
      !W33HTFValidPrice(line.p1) || !W33HTFValidPrice(line.p2))return false;
   if(line.t1==line.t2)
     {
      if(line.p1!=line.p2)return false;
      price=line.p1;return true;
     }
   price=line.p1+(line.p2-line.p1)*(double)(at-line.t1)/(double)(line.t2-line.t1);
   if(!W33HTFValidPrice(price)){price=0;return false;}
   return true;
  }

class CWave33HTFCore
  {
private:
   ENUM_TIMEFRAMES m_tf;
   int m_left,m_right,m_max_history,m_seconds;
   bool m_configured;
   W33HTFBar m_bars[];
   W33HTFPivot m_pivots[];
   W33HTFLine m_lines[];

   string PointKey(const W33HTFPivot &point) const
     {
      return (point.is_high?"H":"L")+IntegerToString((long)point.time)+"@"+
             IntegerToString((long)point.known_at)+":"+DoubleToString(point.price,16);
     }
   string LineKey(const string kind,const W33HTFPivot &first,const W33HTFPivot &second,
                  const W33HTFPivot &third,const datetime known_at) const
     {
      string result=IntegerToString((int)m_tf)+"|"+kind+"|"+PointKey(first)+"|"+PointKey(second);
      if(third.time>0)result+="|"+PointKey(third);
      return result+"|K"+IntegerToString((long)known_at);
     }
   void AddLine(const W33HTFLine &line)
     {
      int n=ArraySize(m_lines);ArrayResize(m_lines,n+1);m_lines[n]=line;
     }
   bool MakeLine(const string kind,const W33HTFPivot &first,const W33HTFPivot &second,W33HTFLine &line) const
     {
      ZeroMemory(line);
      if(first.time<=0 || second.time<first.time || first.known_at<=first.time || second.known_at<=second.time ||
         !W33HTFValidPrice(first.price) || !W33HTFValidPrice(second.price))return false;
      if(first.time==second.time && first.price!=second.price)return false;
      line.kind=kind;line.tf=m_tf;line.t1=first.time;line.t2=second.time;
      line.p1=first.price;line.p2=second.price;
      line.origin1_known_at=first.known_at;line.origin2_known_at=second.known_at;
      line.known_at=first.known_at>second.known_at?first.known_at:second.known_at;
      W33HTFPivot no_third;ZeroMemory(no_third);
      line.id=LineKey(kind,first,second,no_third,line.known_at);
      return true;
     }
   bool LastTwo(const bool is_high,W33HTFPivot &first,W33HTFPivot &second) const
     {
      ZeroMemory(first);ZeroMemory(second);bool has_second=false;
      for(int i=ArraySize(m_pivots)-1;i>=0;i--)
        {
         if(m_pivots[i].is_high!=is_high)continue;
         if(!has_second){second=m_pivots[i];has_second=true;continue;}
         first=m_pivots[i];return true;
        }
      return false;
     }
   void AddSideLines(const bool is_high,W33HTFPivot &first,W33HTFPivot &second,bool &has_two)
     {
      has_two=LastTwo(is_high,first,second);
      if(second.time<=0)return;
      W33HTFLine level;
      if(MakeLine(is_high?"HORIZONTAL_HIGH":"HORIZONTAL_LOW",second,second,level))AddLine(level);
      if(has_two)
        {
         W33HTFLine trend;
         if(MakeLine(is_high?"TREND_HIGH":"TREND_LOW",first,second,trend))AddLine(trend);
        }
     }
   void AddChannel(const W33HTFPivot &first,const W33HTFPivot &second,const int direction)
     {
      if((direction!=1 && direction!=-1) || second.time<=first.time ||
         direction*(second.price-first.price)<=0)return;
      W33HTFLine base;
      if(!MakeLine("CHANNEL_BASE",first,second,base))return;
      bool found=false;double best_width=0;W33HTFPivot opposite;ZeroMemory(opposite);
      for(int i=0;i<ArraySize(m_pivots);i++)
        {
         W33HTFPivot candidate=m_pivots[i];
         if(candidate.is_high!=(direction>0) || candidate.time<first.time || candidate.time>second.time)continue;
         double base_price=0;if(!W33HTFLineValue(base,candidate.time,base_price))continue;
         // Rising lows need a positive high residual; falling highs need a
         // negative low residual. Width is always the positive magnitude.
         double width=direction*(candidate.price-base_price);
         if(!MathIsValidNumber(width) || width<=0 || width>=EMPTY_VALUE)continue;
         if(!found || width>best_width || (width==best_width && candidate.time>opposite.time))
           {found=true;best_width=width;opposite=candidate;}
        }
      if(!found)return;
      base.third_time=opposite.time;base.third_known_at=opposite.known_at;base.third_price=opposite.price;
      base.channel_width=best_width;base.channel_direction=direction;
      if(opposite.known_at>base.known_at)base.known_at=opposite.known_at;
      base.id=LineKey(base.kind,first,second,opposite,base.known_at);
      W33HTFLine parallel=base;parallel.kind="CHANNEL_PARALLEL";parallel.channel_parallel=true;
      parallel.p1+=direction*best_width;parallel.p2+=direction*best_width;
      if(!W33HTFValidPrice(parallel.p1) || !W33HTFValidPrice(parallel.p2))return;
      parallel.id=LineKey(parallel.kind,first,second,opposite,parallel.known_at);
      AddLine(base);AddLine(parallel);
     }
   void RebuildLines()
     {
      ArrayResize(m_lines,0);
      W33HTFPivot high1,high2,low1,low2;bool has_highs=false,has_lows=false;
      AddSideLines(true,high1,high2,has_highs);AddSideLines(false,low1,low2,has_lows);
      bool rising_lows=has_lows && low2.price>low1.price;
      bool falling_highs=has_highs && high2.price<high1.price;
      // Freeze one deterministic choice. If this base has no eligible opposite
      // pivot, there is no channel; do not rescue it using the older base.
      if(rising_lows && (!falling_highs || low2.time>=high2.time))AddChannel(low1,low2,1);
      else if(falling_highs)AddChannel(high1,high2,-1);
     }
   void ConfirmNewest()
     {
      int n=ArraySize(m_bars),candidate_index=n-1-m_right;
      if(candidate_index<m_left)return;
      bool high=true,low=true;datetime known_at=0;
      for(int j=candidate_index-m_left;j<=candidate_index+m_right;j++)
        {
         if(m_bars[j].known_at>known_at)known_at=m_bars[j].known_at;
         if(j==candidate_index)continue;
         if(m_bars[candidate_index].high<=m_bars[j].high)high=false;
         if(m_bars[candidate_index].low>=m_bars[j].low)low=false;
        }
      // An outside candle may publish both types. Equal neighbours publish
      // neither tied type; no arbitrary tie-breaking creates a unique pivot.
      for(int side=0;side<2;side++)
        {
         bool is_high=(side==0);if((is_high && !high) || (!is_high && !low))continue;
         W33HTFPivot pivot;ZeroMemory(pivot);
         pivot.time=m_bars[candidate_index].time;pivot.known_at=known_at;pivot.is_high=is_high;
         pivot.price=is_high?m_bars[candidate_index].high:m_bars[candidate_index].low;
         int count=ArraySize(m_pivots);ArrayResize(m_pivots,count+1,128);m_pivots[count]=pivot;
        }
     }
   void TrimHistory()
     {
      int count=ArraySize(m_bars),remove=count-m_max_history;
      if(remove>0)
        {
         for(int i=remove;i<count;i++)m_bars[i-remove]=m_bars[i];
         ArrayResize(m_bars,count-remove);
        }
      if(ArraySize(m_bars)==0)return;
      datetime oldest=m_bars[0].time;int total=ArraySize(m_pivots),keep=0;
      for(int i=0;i<total;i++)if(m_pivots[i].time>=oldest)m_pivots[keep++]=m_pivots[i];
      ArrayResize(m_pivots,keep);
     }
public:
   CWave33HTFCore(){m_configured=false;m_tf=PERIOD_CURRENT;m_left=0;m_right=0;m_max_history=0;m_seconds=0;}
   bool Configure(const ENUM_TIMEFRAMES tf,const int left,const int right,const int max_history)
     {
      m_configured=false;ArrayResize(m_bars,0);ArrayResize(m_pivots,0);ArrayResize(m_lines,0);
      if(tf==PERIOD_CURRENT || PeriodSeconds(tf)<=0 || left<1 || right<1 || max_history<3 ||
         left>=max_history || right>=max_history || left>max_history-right-1)return false;
      m_tf=tf;m_left=left;m_right=right;m_max_history=max_history;m_seconds=PeriodSeconds(tf);
      m_configured=true;return true;
     }
   bool Feed(const W33HTFBar &bar)
     {
      if(!m_configured || bar.time<=0 || bar.closed_at<=bar.time ||
         bar.closed_at-bar.time!=m_seconds || bar.known_at<bar.closed_at ||
         !W33HTFValidPrice(bar.open) || !W33HTFValidPrice(bar.high) ||
         !W33HTFValidPrice(bar.low) || !W33HTFValidPrice(bar.close) ||
         bar.high<bar.low || bar.open<bar.low || bar.open>bar.high || bar.close<bar.low || bar.close>bar.high)return false;
      int n=ArraySize(m_bars);
      if(n>0 && (bar.time<=m_bars[n-1].time || bar.known_at<m_bars[n-1].known_at))return false;
      ArrayResize(m_bars,n+1,128);m_bars[n]=bar;
      ConfirmNewest();TrimHistory();RebuildLines();return true;
     }
   int Lines(W33HTFLine &out[]) const
     {
      int n=ArraySize(m_lines);ArrayResize(out,n);for(int i=0;i<n;i++)out[i]=m_lines[i];return n;
     }
   int Pivots(W33HTFPivot &out[]) const
     {
      int n=ArraySize(m_pivots);ArrayResize(out,n);for(int i=0;i<n;i++)out[i]=m_pivots[i];return n;
     }
  };

#endif
