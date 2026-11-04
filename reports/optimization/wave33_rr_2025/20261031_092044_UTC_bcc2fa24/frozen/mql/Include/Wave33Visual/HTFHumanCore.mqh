#ifndef WAVE33_HTF_HUMAN_CORE_MQH
#define WAVE33_HTF_HUMAN_CORE_MQH
#include "HTFStructureCore.mqh"

// Observed-prefix drawing geometry only. This is one explicit mechanical
// approximation of an outer trendline, not a unique definition of human TA.
// Native extrema retain their candle OPEN coordinates; their intrabar times
// are unknown. Body clearance tests the known open and close endpoints against
// the line at their respective times. It does not invent an intrabar path.
#define W33_HTF_HUMAN_CORE_VERSION "HUMAN_V1"

struct W33HTFHumanQuality
  {
   int touches,candidate_span,wick_penetrations;
   datetime assessed_at,broken_at,break_source_time;
   datetime third_contact_time,third_contact_known_at;
   double tolerance,atr14,break_close,break_line_price;
   bool body_clear,atr_ready,inherited_from_base;
  };

class CWave33HTFHumanCore
  {
private:
   CWave33HTFCore m_pivot_core;
   ENUM_TIMEFRAMES m_tf;
   int m_left,m_right,m_max_history,m_seconds;
   double m_tick_size,m_atr,m_tolerance;
   datetime m_now;
   bool m_configured,m_atr_ready;
   W33HTFBar m_bars[];
   W33HTFPivot m_pivots[];
   W33HTFLine m_lines[],m_registry[];
   W33HTFHumanQuality m_quality[],m_registry_quality[];
   bool m_registry_seen[];

   string PointKey(const datetime at,const double price,const datetime known) const
     {return IntegerToString((long)at)+"@"+DoubleToString(price,16)+"#"+IntegerToString((long)known);}
   string GeometryKey(const W33HTFLine &line) const
     {
      return W33_HTF_HUMAN_CORE_VERSION+"|"+IntegerToString((int)m_tf)+"|"+line.kind+"|"+
             PointKey(line.t1,line.p1,line.origin1_known_at)+"|"+
             PointKey(line.t2,line.p2,line.origin2_known_at)+"|"+
             PointKey(line.third_time,line.third_price,line.third_known_at);
     }
   int Cached(const string id) const
     {for(int i=0;i<ArraySize(m_registry);i++)if(m_registry[i].id==id)return i;return -1;}
   int Remember(W33HTFLine &line)
     {
      line.id=GeometryKey(line);int found=Cached(line.id);
      if(found>=0){line.known_at=m_registry[found].known_at;m_registry_seen[found]=true;return found;}
      // A new geometry cannot claim recognition before the actual observation.
      line.known_at=m_now;int n=ArraySize(m_registry);
      ArrayResize(m_registry,n+1,128);ArrayResize(m_registry_quality,n+1,128);
      ArrayResize(m_registry_seen,n+1,128);m_registry_seen[n]=true;
      m_registry[n]=line;ZeroMemory(m_registry_quality[n]);return n;
     }
   bool MakeLine(const string kind,const W33HTFPivot &a,const W33HTFPivot &b,W33HTFLine &line)
     {
      ZeroMemory(line);
      if(a.time<=0 || b.time<a.time || a.known_at>m_now || b.known_at>m_now ||
         a.known_at<=a.time || b.known_at<=b.time)return false;
      line.kind=kind;line.tf=m_tf;line.t1=a.time;line.t2=b.time;line.p1=a.price;line.p2=b.price;
      line.origin1_known_at=a.known_at;line.origin2_known_at=b.known_at;
      line.known_at=m_now;return true;
     }
   void AddLine(const W33HTFLine &line,const W33HTFHumanQuality &quality)
     {
      int n=ArraySize(m_lines);ArrayResize(m_lines,n+1);ArrayResize(m_quality,n+1);
      m_lines[n]=line;m_quality[n]=quality;
     }
   int BarIndex(const datetime at) const
     {for(int i=0;i<ArraySize(m_bars);i++)if(m_bars[i].time==at)return i;return -1;}
   void ATR()
     {
      m_atr=0;m_tolerance=m_tick_size;m_atr_ready=false;int n=ArraySize(m_bars);
      if(n<15)return;
      for(int i=n-14;i<n;i++)
        {
         double tr=MathMax(m_bars[i].high-m_bars[i].low,
                          MathMax(MathAbs(m_bars[i].high-m_bars[i-1].close),
                                  MathAbs(m_bars[i].low-m_bars[i-1].close)));
         m_atr+=tr;
        }
      m_atr/=14.0;m_tolerance=MathMax(m_tick_size,m_atr*0.05);m_atr_ready=true;
     }
   bool HasOpposite(const bool high,const datetime a,const datetime b) const
     {
      for(int i=0;i<ArraySize(m_pivots);i++)
         if(m_pivots[i].is_high!=high && m_pivots[i].time>a && m_pivots[i].time<b &&
            m_pivots[i].known_at<=m_now)return true;
      return false;
     }
   bool Assess(W33HTFLine &line,const bool high,W33HTFHumanQuality &quality)
     {
      ZeroMemory(quality);int a=BarIndex(line.t1),b=BarIndex(line.t2);
      if(!m_atr_ready || a<0 || b<0 || b-a<m_left+m_right+1 ||
         !HasOpposite(high,line.t1,line.t2))return false;
      quality.assessed_at=m_now;quality.tolerance=m_tolerance;quality.atr14=m_atr;
      quality.atr_ready=true;quality.body_clear=true;quality.touches=2;quality.candidate_span=b-a;
      double side=high?-1.0:1.0;
      for(int i=a;i<=b;i++)
        {
         double open_line=0,close_line=0;
         if(!W33HTFLineValue(line,m_bars[i].time,open_line) ||
            !W33HTFLineValue(line,m_bars[i].closed_at,close_line))return false;
         if(side*(m_bars[i].open-open_line)<-m_tolerance ||
            side*(m_bars[i].close-close_line)<-m_tolerance)return false;
         // This is descriptive only: wick extrema have no intrabar timestamp.
         double wick=high?m_bars[i].high:m_bars[i].low;
         if(side*(wick-open_line)<-m_tolerance)quality.wick_penetrations++;
        }
      int registry_index=Remember(line);
      W33HTFHumanQuality old=m_registry_quality[registry_index];
      if(old.broken_at>0)
        {
         quality.broken_at=old.broken_at;quality.break_source_time=old.break_source_time;
         quality.break_close=old.break_close;quality.break_line_price=old.break_line_price;
        }
      else
        {
         for(int i=b+1;i<ArraySize(m_bars);i++)
           {
            double level=0;if(!W33HTFLineValue(line,m_bars[i].closed_at,level))continue;
            if(side*(m_bars[i].close-level)>=-m_tolerance)continue;
            // Recognition uses NOW even when a late bootstrap discovers an old
            // source candle, or a changed current ATR first reveals a breach.
            quality.broken_at=m_now;quality.break_source_time=m_bars[i].time;
            quality.break_close=m_bars[i].close;quality.break_line_price=level;break;
           }
        }
      int previous_contact=b;
      for(int i=0;i<ArraySize(m_pivots);i++)
        {
         W33HTFPivot p=m_pivots[i];
         if(p.is_high!=high || p.time<=line.t2 || p.known_at>m_now || p.known_at<=line.known_at)continue;
         if(quality.broken_at>0 && (p.known_at>=quality.broken_at || p.time>=quality.break_source_time))continue;
         int index=BarIndex(p.time);if(index<0 || index-previous_contact<5)continue;
         double level=0;if(!W33HTFLineValue(line,p.time,level) || MathAbs(p.price-level)>m_tolerance)continue;
         quality.touches++;previous_contact=index;
         if(quality.third_contact_time==0)
           {quality.third_contact_time=p.time;quality.third_contact_known_at=p.known_at;}
        }
      m_registry_quality[registry_index]=quality;return true;
     }
   bool Better(const W33HTFLine &line,const W33HTFHumanQuality &q,
               const W33HTFLine &best,const W33HTFHumanQuality &old) const
     {
      if(best.t1==0)return true;
      if((q.broken_at==0)!=(old.broken_at==0))return q.broken_at==0;
      if((q.touches>=3)!=(old.touches>=3))return q.touches>=3;
      if(q.touches!=old.touches)return q.touches>old.touches;
      if(q.candidate_span!=old.candidate_span)return q.candidate_span>old.candidate_span;
      if(line.t2!=best.t2)return line.t2>best.t2;
      return line.t1<best.t1;
     }
   bool Side(const bool high,W33HTFLine &best,W33HTFHumanQuality &best_quality)
     {
      ZeroMemory(best);ZeroMemory(best_quality);int points[];ArrayResize(points,0);
      for(int i=ArraySize(m_pivots)-1;i>=0 && ArraySize(points)<12;i--)
        {
         if(m_pivots[i].is_high!=high || m_pivots[i].known_at>m_now)continue;
         int n=ArraySize(points);ArrayResize(points,n+1);points[n]=i;
        }
      if(ArraySize(points)>0)
        {
         W33HTFPivot last=m_pivots[points[0]];W33HTFLine level;W33HTFHumanQuality q;ZeroMemory(q);
         if(MakeLine(high?"HORIZONTAL_HIGH":"HORIZONTAL_LOW",last,last,level))
           {
            Remember(level);q.assessed_at=m_now;q.touches=1;q.body_clear=true;q.atr_ready=m_atr_ready;
            q.atr14=m_atr;q.tolerance=m_tolerance;AddLine(level,q);
           }
        }
      if(!m_atr_ready)return false;
      for(int older=ArraySize(points)-1;older>=1;older--)
         for(int newer=older-1;newer>=0;newer--)
           {
            W33HTFPivot a=m_pivots[points[older]],b=m_pivots[points[newer]];
            if((high && b.price>=a.price) || (!high && b.price<=a.price))continue;
            W33HTFLine candidate;W33HTFHumanQuality q;
            if(!MakeLine(high?"TREND_HIGH":"TREND_LOW",a,b,candidate) || !Assess(candidate,high,q))continue;
            if(Better(candidate,q,best,best_quality)){best=candidate;best_quality=q;}
           }
      if(best.t1==0)return false;AddLine(best,best_quality);return true;
     }
   void Channel(const W33HTFLine &trend,const W33HTFHumanQuality &quality,const int direction)
     {
      bool found=false;double width=0;W33HTFPivot c;ZeroMemory(c);
      for(int i=0;i<ArraySize(m_pivots);i++)
        {
         W33HTFPivot p=m_pivots[i];
         if(p.is_high!=(direction>0) || p.time<=trend.t1 || p.time>=trend.t2 || p.known_at>m_now)continue;
         double level=0;if(!W33HTFLineValue(trend,p.time,level))continue;
         double residual=direction*(p.price-level);
         if(residual<=0 || !MathIsValidNumber(residual))continue;
         if(!found || residual>width || (residual==width && p.time>c.time))
           {found=true;width=residual;c=p;}
        }
      if(!found)return;
      W33HTFLine base=trend;base.kind="CHANNEL_BASE";base.third_time=c.time;
      base.third_price=c.price;base.third_known_at=c.known_at;base.channel_width=width;
      base.channel_direction=direction;base.channel_parallel=false;Remember(base);
      W33HTFHumanQuality base_q=quality;base_q.inherited_from_base=false;
      if(base_q.broken_at>0 && base_q.broken_at<base.known_at)base_q.broken_at=base.known_at;
      W33HTFLine parallel=base;parallel.kind="CHANNEL_PARALLEL";parallel.channel_parallel=true;
      parallel.p1+=direction*width;parallel.p2+=direction*width;
      if(!W33HTFValidPrice(parallel.p1) || !W33HTFValidPrice(parallel.p2))return;
      Remember(parallel);W33HTFHumanQuality parallel_q=base_q;parallel_q.inherited_from_base=true;
      if(parallel_q.broken_at>0 && parallel_q.broken_at<parallel.known_at)parallel_q.broken_at=parallel.known_at;
      AddLine(base,base_q);AddLine(parallel,parallel_q);
     }
   void Trim()
     {
      int n=ArraySize(m_bars),remove=n-m_max_history;
      if(remove>0){for(int i=remove;i<n;i++)m_bars[i-remove]=m_bars[i];ArrayResize(m_bars,n-remove);}
      if(ArraySize(m_bars)==0)return;datetime first=m_bars[0].time;int keep=0;
      for(int i=0;i<ArraySize(m_registry);i++)
         if(m_registry[i].t1>=first)
           {m_registry[keep]=m_registry[i];m_registry_quality[keep]=m_registry_quality[i];m_registry_seen[keep]=m_registry_seen[i];keep++;}
      ArrayResize(m_registry,keep);ArrayResize(m_registry_quality,keep);ArrayResize(m_registry_seen,keep);
     }
   void Rebuild()
     {
      ArrayResize(m_lines,0);ArrayResize(m_quality,0);ATR();
      for(int i=0;i<ArraySize(m_registry_seen);i++)m_registry_seen[i]=false;
      W33HTFLine low,high;W33HTFHumanQuality low_q,high_q;
      bool has_low=Side(false,low,low_q),has_high=Side(true,high,high_q);
      if(has_low && (!has_high || low.t2>=high.t2))Channel(low,low_q,1);
      else if(has_high)Channel(high,high_q,-1);
      // Retain all CURRENT assessed pairs, not only the winning two. This
      // preserves sticky breaks during ranking changes while bounding cache
      // work to 132 pairs + two horizontal levels + one channel pair.
      int keep=0;
      for(int i=0;i<ArraySize(m_registry);i++)if(m_registry_seen[i])
        {m_registry[keep]=m_registry[i];m_registry_quality[keep]=m_registry_quality[i];m_registry_seen[keep]=true;keep++;}
      ArrayResize(m_registry,keep);ArrayResize(m_registry_quality,keep);ArrayResize(m_registry_seen,keep);
     }
public:
   CWave33HTFHumanCore(){m_configured=false;m_now=0;m_tf=PERIOD_CURRENT;m_tick_size=0;m_atr=0;m_tolerance=0;m_atr_ready=false;}
   bool Configure(const ENUM_TIMEFRAMES tf,const int left,const int right,const int max_history,const double tick_size=0.0)
     {
      m_configured=false;ArrayResize(m_bars,0);ArrayResize(m_pivots,0);ArrayResize(m_lines,0);
      ArrayResize(m_quality,0);ArrayResize(m_registry,0);ArrayResize(m_registry_quality,0);ArrayResize(m_registry_seen,0);m_now=0;
      if(!MathIsValidNumber(tick_size) || tick_size<0 || !m_pivot_core.Configure(tf,left,right,max_history))return false;
      m_tf=tf;m_left=left;m_right=right;m_max_history=max_history;m_seconds=PeriodSeconds(tf);
      m_tick_size=tick_size>0?tick_size:1e-8;m_atr=0;m_tolerance=m_tick_size;m_atr_ready=false;
      m_configured=true;return true;
     }
   bool Feed(const W33HTFBar &bar)
     {
      if(!m_configured || !m_pivot_core.Feed(bar))return false;
      int n=ArraySize(m_bars);ArrayResize(m_bars,n+1,128);m_bars[n]=bar;m_now=bar.known_at;
      m_pivot_core.Pivots(m_pivots);Trim();Rebuild();return true;
     }
   int Lines(W33HTFLine &out[]) const
     {int n=ArraySize(m_lines);ArrayResize(out,n);for(int i=0;i<n;i++)out[i]=m_lines[i];return n;}
   int Pivots(W33HTFPivot &out[]) const{return m_pivot_core.Pivots(out);}
   int Bars(W33HTFBar &out[]) const
     {int n=ArraySize(m_bars);ArrayResize(out,n);for(int i=0;i<n;i++)out[i]=m_bars[i];return n;}
   bool Quality(const W33HTFLine &line,W33HTFHumanQuality &quality) const
     {
      ZeroMemory(quality);for(int i=0;i<ArraySize(m_lines);i++)if(m_lines[i].id==line.id){quality=m_quality[i];return true;}
      return false;
     }
   string Describe(const W33HTFLine &line) const
     {
      W33HTFHumanQuality q;if(!Quality(line,q))return "version=HUMAN_V1 | quality=UNAVAILABLE";
      string state=q.broken_at>0?"BROKEN_OLD":(q.touches>=3?"THREE_POINT_CONFIRMED":"TWO_ANCHOR_PROVISIONAL");
      if(StringFind(line.kind,"HORIZONTAL_")==0)state="LATEST_CONFIRMED_PIVOT_LEVEL";
      double anchor1=line.p1,anchor2=line.p2;
      if(line.channel_parallel)
        {anchor1-=line.channel_direction*line.channel_width;anchor2-=line.channel_direction*line.channel_width;}
      return "version=HUMAN_V1 | kind="+line.kind+" | state="+state+
             " | quality_scope="+(q.inherited_from_base?"CHANNEL_BASE":"SELF")+
             " | touches="+IntegerToString(q.touches)+" | assessed_at="+IntegerToString((long)q.assessed_at)+
             " | known_at="+IntegerToString((long)line.known_at)+" | broken_at="+IntegerToString((long)q.broken_at)+
             " | break_source_time="+IntegerToString((long)q.break_source_time)+
             " | third_contact_time="+IntegerToString((long)q.third_contact_time)+
             " | third_contact_known_at="+IntegerToString((long)q.third_contact_known_at)+
             " | A="+PointKey(line.t1,anchor1,line.origin1_known_at)+
             " | B="+PointKey(line.t2,anchor2,line.origin2_known_at)+
             " | C="+PointKey(line.third_time,line.third_price,line.third_known_at)+
             " | geometry_p1="+DoubleToString(line.p1,10)+" | geometry_p2="+DoubleToString(line.p2,10)+
             " | span_bars="+IntegerToString(q.candidate_span)+" | atr14_sma_tr="+DoubleToString(q.atr14,10)+
             " | tolerance="+DoubleToString(q.tolerance,10)+" | wick_penetrations="+IntegerToString(q.wick_penetrations)+
             " | body_endpoint_clear="+(q.body_clear?"true":"false")+
             " | width="+DoubleToString(line.channel_width,10);
     }
  };
#endif
