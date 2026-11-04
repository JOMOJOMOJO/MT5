#ifndef WAVE33_HTF_STRUCTURE_BREAK_OBSERVER_MQH
#define WAVE33_HTF_STRUCTURE_BREAK_OBSERVER_MQH
#include "HTFStructureCore.mqh"
#include "Types.mqh"
#include "HTFBreakoutPolicy.mqh"
#include "HTFBreakoutDisplay.mqh"

// Observation only: no calls to the entry engine, no order/filter decisions.
struct W33HTFWatch
  {
   W33HTFLine line;
   int frame,direction;
   datetime break_at,expires;
   bool active;
  };

class CWave33HTFBreakObserver
  {
private:
   CWave33HTFCore m_core[2];
   ENUM_TIMEFRAMES m_tf[2];
   datetime m_last[2],m_last_closed[2],m_open_seen[2];
   double m_previous_close[2];
   bool m_primed[2],m_enabled,m_draw,m_labels,m_sources,m_keep_history,m_dirty;
   int m_file,m_history,m_extend,m_retest_bars;
   double m_touch;
   string m_prefix,m_tag,m_signature[2];
   datetime m_chart_open_seen;
   W33HTFWatch m_watches[];
   CWave33HTFBreakDisplay m_break_view;
   bool m_focus,m_chart_breaks,m_layout_dirty;
   datetime m_chart_seen_open,m_chart_last_closed;

   string T(const datetime at) const{return at>0?TimeToString(at,TIME_DATE|TIME_SECONDS):"";}
   string N(const double value) const{return MathIsValidNumber(value)?DoubleToString(value,12):"NA";}
   string Key(const W33HTFLine &line) const{return W33Hash(line.id);}
   string Caption(const W33HTFLine &line) const
     {
      return W33HTFShortTF(line.tf)+" "+W33HTFShortKind(line.kind);
     }
   void Write(const string event,const W33HTFLine &line,const datetime at,const datetime source_close,
              const string setup_id,const double price,const double level,const double risk,
              const string state,const string detail)
     {
      if(m_file==INVALID_HANDLE)return;
      double distance=risk>0?(level-price)/risk:0;
      double source1=line.p1,source2=line.p2;
      if(line.channel_parallel){source1-=line.channel_direction*line.channel_width;source2-=line.channel_direction*line.channel_width;}
      bool chart_event=StringFind(event,"CHART_")==0;
      datetime source_last_closed=source_close;
      if(chart_event)
        {source_last_closed=0;for(int frame=0;frame<2;frame++)if(m_tf[frame]==line.tf)source_last_closed=m_last_closed[frame];}
      FileWrite(m_file,event,T(at),setup_id,EnumToString(line.tf),Key(line),line.kind,T(line.known_at),
         T(line.t1),N(source1),T(line.origin1_known_at),T(line.t2),N(source2),T(line.origin2_known_at),
         T(line.third_time),N(line.third_price),T(line.third_known_at),N(line.channel_width),line.channel_direction,
         N(line.p1),N(line.p2),T(source_last_closed),N(price),N(level),risk>0?N(distance):"NA",state,detail,
         EnumToString(chart_event?(ENUM_TIMEFRAMES)_Period:line.tf),T(source_close),"OBSERVATION_ONLY");
      m_dirty=true;
     }
   void Empty(const string event,const datetime at,const int frame,const string detail)
     {W33HTFLine blank;ZeroMemory(blank);blank.tf=m_tf[frame];Write(event,blank,at,0,"",0,0,0,"UNAVAILABLE",detail);}
   void Segment(const string name,const datetime a,const double pa,const datetime b,const double pb,
                const color colour,const ENUM_LINE_STYLE style,const int width,const string tooltip)
     {
      if(!m_draw || b<=a || !W33HTFValidPrice(pa) || !W33HTFValidPrice(pb))return;
      if(ObjectFind(0,name)<0)ObjectCreate(0,name,OBJ_TREND,0,a,pa,b,pb);
      else{ObjectMove(0,name,0,a,pa);ObjectMove(0,name,1,b,pb);}
      ObjectSetInteger(0,name,OBJPROP_RAY_LEFT,false);ObjectSetInteger(0,name,OBJPROP_RAY_RIGHT,false);
      ObjectSetInteger(0,name,OBJPROP_COLOR,colour);ObjectSetInteger(0,name,OBJPROP_STYLE,style);
      ObjectSetInteger(0,name,OBJPROP_WIDTH,width);ObjectSetInteger(0,name,OBJPROP_BACK,true);
      ObjectSetInteger(0,name,OBJPROP_SELECTABLE,false);ObjectSetString(0,name,OBJPROP_TOOLTIP,tooltip);
     }
   void DrawFrame(const int frame,const datetime now)
     {
      if(!m_draw || !m_primed[frame])return;
      string prefix=m_prefix+IntegerToString(frame)+"_";
      if(!m_keep_history)ObjectsDeleteAll(0,prefix);
      W33HTFLine lines[];m_core[frame].Lines(lines);
      MqlTick tick;double reference=m_previous_close[frame];
      if(SymbolInfoTick(_Symbol,tick) && W33HTFValidPrice(tick.bid))reference=tick.bid;
      int chosen=-1,best_priority=3;double nearest=DBL_MAX;
      for(int i=0;i<ArraySize(lines);i++)
        {
         double level=0;if(lines[i].known_at>now || !W33HTFLineValue(lines[i],now,level))continue;
         int priority=W33HTFVisualPriority(lines[i].kind);double distance=MathAbs(level-reference);
         bool diagonal=priority<2,chosen_diagonal=best_priority<2;
         if(chosen<0 || (diagonal && !chosen_diagonal) || (diagonal==chosen_diagonal &&
            (distance<nearest-_Point*0.1 || (MathAbs(distance-nearest)<=_Point*0.1 && priority<best_priority))))
           {chosen=i;nearest=distance;best_priority=priority;}
        }
      int lower_seconds=PeriodSeconds((ENUM_TIMEFRAMES)_Period);if(lower_seconds<=0)lower_seconds=60;
      datetime end=now+m_extend*lower_seconds;
      for(int i=0;i<ArraySize(lines);i++)
        {
         W33HTFLine line=lines[i];if(line.known_at>now)continue;
         if(m_focus && i!=chosen)continue;
         string id=Key(line),name=prefix+((m_focus && !m_keep_history)?"FOCUS":id);
         double source1=line.p1,source2=line.p2;
         if(line.channel_parallel){source1-=line.channel_direction*line.channel_width;source2-=line.channel_direction*line.channel_width;}
         string tip=Caption(line)+"\nline_id="+id+"\nknown="+T(line.known_at)+"\nsource1="+T(line.t1)+" @"+N(source1)+
            "\nsource2="+T(line.t2)+" @"+N(source2)+"\nthird="+T(line.third_time)+" @"+N(line.third_price)+
            "\nthird_known="+T(line.third_known_at)+"\nsource links are retrospective; coloured line starts at availability";
         double p=0,q=0;
         if(!W33HTFLineValue(line,line.known_at,p) || !W33HTFLineValue(line,end,q))continue;
         color colour=frame==0?clrGold:clrDeepSkyBlue;
         bool channel=StringFind(line.kind,"CHANNEL_")==0;
         Segment(name+"_L",line.known_at,p,end,q,colour,i==chosen?STYLE_SOLID:(channel?STYLE_DOT:STYLE_DASH),i==chosen?2:1,tip);
         ObjectSetInteger(0,name+"_L",OBJPROP_BACK,i!=chosen);
         // These grey links are evidence plotted only after availability, not
         // historical active boundaries; they never feed any decision.
         if(m_sources && !line.channel_parallel && line.t2>line.t1)Segment(name+"_S",line.t1,source1,line.t2,source2,clrDimGray,STYLE_DOT,1,tip);
         if(m_labels)
           {
            string label=name+"_T";
            double current=0;if(!W33HTFLineValue(line,now,current))continue;
            if(ObjectFind(0,label)<0)ObjectCreate(0,label,OBJ_TEXT,0,now,current);
            else ObjectMove(0,label,0,now,current);
            string side=reference>current+m_touch?"・価格上":(reference<current-m_touch?"・価格下":"・付近");
            ObjectSetString(0,label,OBJPROP_TEXT,Caption(line)+side);ObjectSetInteger(0,label,OBJPROP_COLOR,colour);
            ObjectSetInteger(0,label,OBJPROP_FONTSIZE,8);ObjectSetInteger(0,label,OBJPROP_ANCHOR,ANCHOR_LEFT);
            ObjectSetInteger(0,label,OBJPROP_SELECTABLE,false);ObjectSetString(0,label,OBJPROP_TOOLTIP,tip);
           }
        }
      m_layout_dirty=true;
     }
   void ObserveChartClose(const datetime now)
     {
      if(!m_chart_breaks)return;
      datetime latest=iTime(_Symbol,(ENUM_TIMEFRAMES)_Period,0);
      if(latest<=0 || latest==m_chart_seen_open)return;
      int seconds=PeriodSeconds((ENUM_TIMEFRAMES)_Period);if(seconds<=0)return;
      MqlRates rates[];ArraySetAsSeries(rates,false);
      if(CopyRates(_Symbol,(ENUM_TIMEFRAMES)_Period,1,2,rates)!=2)return;
      W33HTFBar bar;bar.time=rates[1].time;bar.closed_at=bar.time+seconds;bar.known_at=now;
      bar.open=rates[1].open;bar.high=rates[1].high;bar.low=rates[1].low;bar.close=rates[1].close;
      if(bar.closed_at>now)return;
      bool first=m_chart_seen_open==0;
      datetime previous_observed_close=m_chart_last_closed;
      m_chart_seen_open=latest;m_chart_last_closed=bar.closed_at;
      if(first)return; // Bootstrap history never manufactures a crossing.
      if(previous_observed_close!=bar.time || rates[0].time+seconds!=bar.time)
        {
         W33HTFLine blank;ZeroMemory(blank);blank.tf=(ENUM_TIMEFRAMES)_Period;
         Write("CHART_SOURCE_GAP",blank,now,bar.closed_at,"",bar.close,0,0,"UNAVAILABLE","no chart crossing across unobserved/missing candle interval");return;
        }
      // Called before any new HTF pivot is fed in Update(). A line confirmed
      // at this timestamp must not explain the M1 candle that just closed.
      for(int frame=0;frame<2;frame++)
        {
         if(!m_primed[frame] || seconds>=PeriodSeconds(m_tf[frame]))continue;
         W33HTFLine lines[];m_core[frame].Lines(lines);
         for(int i=0;i<ArraySize(lines);i++)
           {
            int direction=W33HTFClosedCross(lines[i],bar,rates[0].close,rates[0].time+seconds,m_touch);
            if(direction==0)continue;
            double level=0;if(!W33HTFLineValue(lines[i],bar.closed_at,level))continue;
            Write(direction>0?"CHART_CLOSE_BREAK_UP":"CHART_CLOSE_BREAK_DOWN",lines[i],now,bar.closed_at,"",bar.close,level,0,
               direction>0?"CHART_ABOVE_SOURCE_UNCONFIRMED":"CHART_BELOW_SOURCE_UNCONFIRMED",
               "chart_tf="+W33HTFShortTF((ENUM_TIMEFRAMES)_Period)+"; closed chart crossing only; source TF not confirmed; no entry permission");
            m_break_view.Event(lines[i],bar,direction,false);
           }
        }
     }
   void RememberBreak(const int frame,const W33HTFLine &line,const int direction,const W33HTFBar &bar)
     {
      int found=-1;
      for(int i=0;i<ArraySize(m_watches);i++)
         if(m_watches[i].line.id==line.id){found=i;break;}
      if(found<0)
        {
         found=ArraySize(m_watches);
         if(found>=128){for(int i=1;i<found;i++)m_watches[i-1]=m_watches[i];found--;ArrayResize(m_watches,found);}
         ArrayResize(m_watches,found+1);
        }
      m_watches[found].line=line;m_watches[found].frame=frame;m_watches[found].direction=direction;
      m_watches[found].break_at=bar.closed_at;m_watches[found].expires=bar.closed_at+m_retest_bars*PeriodSeconds(line.tf);
      m_watches[found].active=true;
     }
   void Retests(const int frame,const W33HTFBar &bar)
     {
      for(int i=0;i<ArraySize(m_watches);i++)
        {
         W33HTFWatch watch=m_watches[i];
         if(!watch.active || watch.frame!=frame || bar.closed_at<=watch.break_at)continue;
         if(bar.closed_at>watch.expires){m_watches[i].active=false;continue;}
         double a=0,b=0;if(!W33HTFLineValue(watch.line,bar.time,a) || !W33HTFLineValue(watch.line,bar.closed_at,b))continue;
         if(watch.direction*(bar.close-b)<-m_touch)
           {Write("RETEST_FAILED",watch.line,bar.known_at,bar.closed_at,"",bar.close,b,0,"BACK_THROUGH_LINE","closed back across previously broken line");m_watches[i].active=false;continue;}
         bool overlaps=bar.low<=MathMax(a,b)+m_touch && bar.high>=MathMin(a,b)-m_touch;
         if(overlaps && watch.direction*(bar.open-a)>=-m_touch && watch.direction*(bar.close-b)>m_touch)
           {
            Write("RETEST_RANGE_CANDIDATE",watch.line,bar.known_at,bar.closed_at,"",bar.close,b,0,
               watch.direction>0?"POSSIBLE_RESISTANCE_TO_SUPPORT":"POSSIBLE_SUPPORT_TO_RESISTANCE",
               "OHLC envelope overlap only; intrabar line intersection is unknown; not an entry condition");
            m_watches[i].active=false;
           }
        }
     }
   void ObserveBar(const int frame,const W33HTFBar &bar)
     {
      if(m_last_closed[frame]!=bar.time)
        {Empty("SOURCE_GAP",bar.known_at,frame,"not a contiguous source candle; no break/retest assertion");for(int i=0;i<ArraySize(m_watches);i++)if(m_watches[i].frame==frame)m_watches[i].active=false;return;}
      Retests(frame,bar);
      W33HTFLine lines[];m_core[frame].Lines(lines);
      for(int i=0;i<ArraySize(lines);i++)
        {
         W33HTFLine line=lines[i];if(line.known_at>bar.time)continue;
         double a=0,b=0;if(!W33HTFLineValue(line,bar.time,a) || !W33HTFLineValue(line,bar.closed_at,b))continue;
         int direction=0;
         if(m_previous_close[frame]<=a+m_touch && bar.close>b+m_touch)direction=1;
         else if(m_previous_close[frame]>=a-m_touch && bar.close<b-m_touch)direction=-1;
         if(direction==0)continue;
         Write(direction>0?"CLOSE_BREAK_UP":"CLOSE_BREAK_DOWN",line,bar.known_at,bar.closed_at,"",bar.close,b,0,
            direction>0?"ABOVE":"BELOW","line existed before tested candle; closed-source candle crossing");
         m_break_view.Event(line,bar,direction,true);
         RememberBreak(frame,line,direction,bar);
        }
     }
public:
   CWave33HTFBreakObserver(){m_file=INVALID_HANDLE;m_enabled=false;m_draw=false;m_dirty=false;}
   bool Open(const string tag,const string prefix,const bool enabled,const bool draw,const ENUM_TIMEFRAMES first,
             const ENUM_TIMEFRAMES second,const int left,const int right,const int history,const int extend,
             const double touch_points,const int retest_bars,const bool labels,const bool sources,const bool keep_history,
             const bool focus,const bool chart_breaks,const bool markers,const int break_history)
     {
      m_enabled=enabled;m_tag=tag;m_prefix=prefix+"HTF_";m_draw=draw && enabled;m_dirty=false;
      m_tf[0]=first;m_tf[1]=second;m_history=history;m_extend=extend;m_touch=touch_points*_Point;
      m_retest_bars=retest_bars;m_labels=labels;m_sources=sources;m_keep_history=keep_history;
      m_focus=focus;m_chart_breaks=chart_breaks;m_layout_dirty=false;m_chart_seen_open=0;m_chart_last_closed=0;
      m_break_view.Configure(m_prefix,m_draw && markers,focus,break_history);
      ArrayInitialize(m_last,0);ArrayInitialize(m_last_closed,0);ArrayInitialize(m_previous_close,0);
      ArrayInitialize(m_open_seen,0);ArrayInitialize(m_primed,false);ArrayResize(m_watches,0);
      m_chart_open_seen=0;for(int i=0;i<2;i++)m_signature[i]="";
      if(!enabled)return true;
      if(first==second || first==PERIOD_CURRENT || second==PERIOD_CURRENT || first==PERIOD_MN1 || second==PERIOD_MN1 || history<left+right+3 || history>2000 ||
         extend<1 || extend>100 || retest_bars<1 || retest_bars>200 || break_history<1 || break_history>64 ||
         !MathIsValidNumber(touch_points) || touch_points<0)return false;
      for(int i=0;i<2;i++)if(!m_core[i].Configure(m_tf[i],left,right,history))return false;
      m_file=FileOpen(tag+"_htf_structure.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
      if(m_file==INVALID_HANDLE)return false;
      FileWrite(m_file,"event","observed_at","setup_id","source_tf","line_id","line_kind","line_available_at",
         "point1_at","point1_price","point1_known_at","point2_at","point2_price","point2_known_at",
         "third_at","third_price","third_known_at","channel_width","channel_direction","geometry1_price","geometry2_price","source_close_at",
         "evaluated_price","line_price","signed_distance_r","state","detail","evaluated_tf","evaluated_bar_closed_at","policy");FileFlush(m_file);return true;
     }
   void Update(const datetime now)
     {
      if(!m_enabled || now<=0)return;
      ObserveChartClose(now); // Old geometry first, HTF publication follows.
      for(int frame=0;frame<2;frame++)
        {
         datetime latest_open=iTime(_Symbol,m_tf[frame],0);
         if(latest_open<=0 || (m_primed[frame] && latest_open==m_open_seen[frame]))continue;
         MqlRates rates[];ArraySetAsSeries(rates,false);
         int count=CopyRates(_Symbol,m_tf[frame],1,m_history,rates);
         if(count<1){Empty("HISTORY_NOT_READY",now,frame,"CopyRates closed source candles unavailable");continue;}
         bool was_primed=m_primed[frame];
         for(int i=0;i<count;i++)
           {
            if(rates[i].time<=m_last[frame])continue;
            W33HTFBar bar;bar.time=rates[i].time;bar.closed_at=bar.time+PeriodSeconds(m_tf[frame]);
            if(bar.closed_at>now)continue;
            bar.known_at=now;bar.open=rates[i].open;bar.high=rates[i].high;bar.low=rates[i].low;bar.close=rates[i].close;
            if(!W33HTFValidPrice(bar.open) || !W33HTFValidPrice(bar.high) || !W33HTFValidPrice(bar.low) ||
               !W33HTFValidPrice(bar.close) || bar.high<MathMax(bar.open,bar.close) || bar.low>MathMin(bar.open,bar.close) || bar.high<bar.low)
              {Empty("INVALID_OHLC",now,frame,"no observations emitted for invalid source prices");continue;}
            if(was_primed)ObserveBar(frame,bar);
            if(!m_core[frame].Feed(bar)){Empty("FEED_REJECTED",now,frame,"core rejected candle; no invented geometry");continue;}
            m_last[frame]=bar.time;m_last_closed[frame]=bar.closed_at;m_previous_close[frame]=bar.close;
           }
         if(m_last[frame]>0)
           {
            m_primed[frame]=true;m_open_seen[frame]=latest_open;
            W33HTFLine lines[];m_core[frame].Lines(lines);string signature="";
            for(int j=0;j<ArraySize(lines);j++)signature+=lines[j].id+";";
            if(signature!=m_signature[frame])
              {
               for(int j=0;j<ArraySize(lines);j++)
                 {double level=0;if(W33HTFLineValue(lines[j],now,level))Write("LINE_AVAILABLE",lines[j],now,m_last_closed[frame],"",m_previous_close[frame],level,0,"KNOWN","latest confirmed pivot construction; no replayed break signals");}
               m_signature[frame]=signature;
              }
            if(!was_primed)Empty("BOOTSTRAP_COMPLETE",now,frame,"historical pivots available now; no historical crossing replay");
            DrawFrame(frame,now);
           }
        }
      datetime chart_open=iTime(_Symbol,(ENUM_TIMEFRAMES)_Period,0);
      if(m_draw && chart_open>0 && chart_open!=m_chart_open_seen)
        {for(int frame=0;frame<2;frame++)DrawFrame(frame,now);m_chart_open_seen=chart_open;}
      if(m_file!=INVALID_HANDLE && m_dirty){FileFlush(m_file);m_dirty=false;}
     }
   void Snapshot(const W33Setup &s,const datetime at)
     {
      if(!m_enabled)return;
      double risk=s.risk_points*_Point;
      for(int frame=0;frame<2;frame++)
        {
         if(!W33HTFValidPrice(s.entry_price))
           {
            W33HTFLine blank;ZeroMemory(blank);blank.tf=m_tf[frame];
            Write("SIGNAL_CONTEXT_UNAVAILABLE",blank,at,m_last_closed[frame],s.setup_id,0,0,0,"UNAVAILABLE","no executable entry quote; no position or distance inferred");continue;
           }
         W33HTFLine lines[];m_core[frame].Lines(lines);
         if(ArraySize(lines)==0)
           {
            W33HTFLine blank;ZeroMemory(blank);blank.tf=m_tf[frame];
            Write("SIGNAL_CONTEXT_UNAVAILABLE",blank,at,m_last_closed[frame],s.setup_id,s.entry_price,0,0,"UNAVAILABLE","no confirmed geometry");continue;
           }
         double channel_low=0,channel_high=0;bool has_base=false,has_parallel=false;
         W33HTFLine base_line,parallel_line;ZeroMemory(base_line);ZeroMemory(parallel_line);
         for(int i=0;i<ArraySize(lines);i++)
           {
            W33HTFLine line=lines[i];double level=0;
            if(line.known_at>at || !W33HTFLineValue(line,at,level))continue;
            string side=s.entry_price>level+m_touch?"ABOVE":(s.entry_price<level-m_touch?"BELOW":"AT_LINE");
            double delta=s.direction*(level-s.entry_price);
            Write("SIGNAL_LINE_CONTEXT",line,at,m_last_closed[frame],s.setup_id,s.entry_price,level,risk,side,
               "direction="+IntegerToString(s.direction)+" trade_room_r="+(risk>0?N(delta/risk):"NA")+" filter=OFF");
            if(line.kind=="CHANNEL_BASE"){channel_low=level;has_base=true;base_line=line;}
            if(line.kind=="CHANNEL_PARALLEL"){channel_high=level;has_parallel=true;parallel_line=line;}
           }
         if(has_base && has_parallel)
           {
            double lo=MathMin(channel_low,channel_high),hi=MathMax(channel_low,channel_high);
            W33HTFLine channel=base_line;channel.kind="CHANNEL_POSITION";channel.id=base_line.id+"|"+parallel_line.id;
            if(parallel_line.known_at>channel.known_at)channel.known_at=parallel_line.known_at;
            string state=s.entry_price>hi?"ABOVE_CHANNEL":(s.entry_price<lo?"BELOW_CHANNEL":"INSIDE_CHANNEL");
            Write("SIGNAL_CHANNEL_CONTEXT",channel,at,m_last_closed[frame],s.setup_id,s.entry_price,channel_low,risk,state,
               "low="+N(lo)+" high="+N(hi)+" fraction="+(hi>lo?N((s.entry_price-lo)/(hi-lo)):"NA")+
               " base_line_id="+Key(base_line)+" parallel_line_id="+Key(parallel_line)+" filter=OFF");
           }
        }
      if(m_file!=INVALID_HANDLE && m_dirty){FileFlush(m_file);m_dirty=false;}
     }
   void Close(const bool keep_objects)
     {m_break_view.Close(keep_objects);if(m_file!=INVALID_HANDLE){FileFlush(m_file);FileClose(m_file);m_file=INVALID_HANDLE;}if(!keep_objects && m_draw)ObjectsDeleteAll(0,m_prefix);m_enabled=false;}
   bool TakeLayoutDirty(){bool changed=m_break_view.TakeDirty() || m_layout_dirty;m_layout_dirty=false;return changed;}
  };
#endif
