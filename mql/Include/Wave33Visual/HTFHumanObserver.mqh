#ifndef WAVE33_HTF_HUMAN_OBSERVER_MQH
#define WAVE33_HTF_HUMAN_OBSERVER_MQH
#include "HTFHumanCore.mqh"
#include "HTFHumanSelection.mqh"
#include "Types.mqh"
#include "HTFBreakoutPolicy.mqh"
#include "HTFBreakoutDisplay.mqh"
#include "HTFHumanDisplay.mqh"
#include "HTFChannelSelection.mqh"
#include "CSVCell.mqh"
#include "HTFSnapshotTiming.mqh"

// Observation only: no calls to the entry engine, no order/filter decisions.
struct W33HTFWatch
  {
   W33HTFLine line;
   int frame,direction;
   datetime break_at,expires;
   bool active;
  };
struct W33HTFFrozenLine
  {
   W33HTFLine line;
   string setup_id;
   int revision,direction,frame;
   datetime captured_at,expires;
   string human_detail;
  };
struct W33HTFSnapshotLane
  {
   string setup_id;
   int revision;
   datetime captured_at;
   bool active;
  };

class CWave33HTFHumanObserver
  {
private:
   CWave33HTFHumanCore m_core[2];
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
   bool m_focus,m_chart_breaks,m_layout_dirty,m_channel_pairs;
   datetime m_chart_seen_open,m_chart_last_closed;
   CWave33HTFHumanDisplay m_wave_view;
   W33HTFFrozenLine m_frozen[];
   W33HTFSnapshotLane m_snapshot_lanes[2];
   bool m_verify_sources;
   int m_points_file;
   W33HTFSnapshotMoment m_capture_moment;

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
      string quality="";for(int frame=0;frame<2;frame++)if(m_tf[frame]==line.tf)quality=m_core[frame].Describe(line);
      FileWrite(m_file,W33CSVCell(event),T(at),W33CSVCell(setup_id),EnumToString(line.tf),Key(line),W33CSVCell(line.kind),T(line.known_at),
         T(line.t1),N(source1),T(line.origin1_known_at),T(line.t2),N(source2),T(line.origin2_known_at),
         T(line.third_time),N(line.third_price),T(line.third_known_at),N(line.channel_width),line.channel_direction,
         N(line.p1),N(line.p2),T(source_last_closed),N(price),N(level),risk>0?N(distance):"NA",W33CSVCell(state),W33CSVCell(detail+" | "+quality),
         EnumToString(chart_event?(ENUM_TIMEFRAMES)_Period:line.tf),T(source_close),"OBSERVATION_ONLY");
      m_dirty=true;
     }
   void Empty(const string event,const datetime at,const int frame,const string detail)
     {W33HTFLine blank;ZeroMemory(blank);blank.tf=m_tf[frame];Write(event,blank,at,0,"",0,0,0,"UNAVAILABLE",detail);}
   bool FrozenEligible(const W33HTFFrozenLine &frozen,const W33HTFBar &bar)
     {
      int lane=frozen.direction>0?0:1;
      return m_snapshot_lanes[lane].active && m_snapshot_lanes[lane].setup_id==frozen.setup_id &&
         m_snapshot_lanes[lane].revision==frozen.revision && frozen.captured_at<=bar.time && bar.closed_at<=frozen.expires;
     }
   string FrozenDetail(const W33HTFFrozenLine &frozen) const
     {return "snapshot_at="+T(frozen.captured_at)+" stage="+W33HTFSnapshotStageLabel(m_capture_moment)+" revision="+IntegerToString(frozen.revision)+" fixed_line_id="+Key(frozen.line)+" filter=OFF | frozen_quality="+frozen.human_detail;}
   bool VerifyPoint(const W33Setup &setup,const W33HTFLine &line,const datetime at,const string role,
                    const datetime source_at,const double price,const datetime known_at,const bool high)
     {
      MqlRates bar[];int count=m_verify_sources?CopyRates(_Symbol,line.tf,source_at,1,bar):0;
      bool time_ok=count==1 && bar[0].time==source_at && source_at+PeriodSeconds(line.tf)<=at;
      double actual=count==1?(high?bar[0].high:bar[0].low):0;
      double tolerance=MathMax(_Point,SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE))*0.5;
      bool price_ok=time_ok && W33HTFValidPrice(price) && MathAbs(actual-price)<=tolerance;
      bool causal=source_at>0 && known_at>source_at && known_at<=at;
      string status=!m_verify_sources?"NOT_REQUESTED":(causal && time_ok && price_ok?"VERIFIED_NATIVE_BAR":"SOURCE_MISMATCH_OR_UNAVAILABLE");
      if(m_points_file!=INVALID_HANDLE)
         FileWrite(m_points_file,W33CSVCell(setup.setup_id),setup.wave1_revision,T(at),Key(line),EnumToString(line.tf),role,T(source_at),N(price),T(known_at),
            count==1?T(bar[0].time):"",count==1?N(bar[0].high):"NA",count==1?N(bar[0].low):"NA",time_ok,price_ok,status);
      return causal && (!m_verify_sources || (time_ok && price_ok));
     }
   bool VerifySources(const W33Setup &setup,const W33HTFLine &line,const datetime at)
     {
      double a=line.p1,b=line.p2;
      if(line.channel_parallel){a-=line.channel_direction*line.channel_width;b-=line.channel_direction*line.channel_width;}
      bool high=line.kind=="TREND_HIGH" || line.kind=="HORIZONTAL_HIGH" ||
         (StringFind(line.kind,"CHANNEL_")==0 && line.channel_direction<0);
      bool first=VerifyPoint(setup,line,at,"A",line.t1,a,line.origin1_known_at,high);
      bool second=VerifyPoint(setup,line,at,"B",line.t2,b,line.origin2_known_at,high);
      bool third=true;if(line.third_time>0)third=VerifyPoint(setup,line,at,"C",line.third_time,line.third_price,line.third_known_at,!high);
      return first && second && third;
     }
   void ObserveFrozenSource(const int frame,const W33HTFBar &bar)
     {
      for(int i=0;i<ArraySize(m_frozen);i++)
        {
         W33HTFFrozenLine frozen=m_frozen[i];if(frozen.frame!=frame || !FrozenEligible(frozen,bar))continue;
         int direction=W33HTFClosedCross(frozen.line,bar,m_previous_close[frame],m_last_closed[frame],m_touch);
         if(direction==0)continue;
         double level=0;if(!W33HTFLineValue(frozen.line,bar.closed_at,level))continue;
         string stage=m_capture_moment==W33_HTF_W1_CONFIRMED?"WAVE1":"WAVE2";
         Write(stage+(direction>0?"_SOURCE_CLOSE_BREAK_UP":"_SOURCE_CLOSE_BREAK_DOWN"),frozen.line,bar.known_at,bar.closed_at,
            frozen.setup_id,bar.close,level,0,"FROZEN_SOURCE_CONFIRMED",FrozenDetail(frozen));
         m_break_view.Event(frozen.line,bar,direction,true);
        }
     }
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
         for(int i=0;i<ArraySize(m_frozen);i++)
           {
            W33HTFFrozenLine frozen=m_frozen[i];if(frozen.frame!=frame || !FrozenEligible(frozen,bar))continue;
            int direction=W33HTFClosedCross(frozen.line,bar,rates[0].close,rates[0].time+seconds,m_touch);
            if(direction==0)continue;
            double level=0;if(!W33HTFLineValue(frozen.line,bar.closed_at,level))continue;
            Write(direction>0?"CHART_CLOSE_BREAK_UP":"CHART_CLOSE_BREAK_DOWN",frozen.line,now,bar.closed_at,frozen.setup_id,bar.close,level,0,
               direction>0?"CHART_ABOVE_SOURCE_UNCONFIRMED":"CHART_BELOW_SOURCE_UNCONFIRMED",
               FrozenDetail(frozen)+" chart_tf="+W33HTFShortTF((ENUM_TIMEFRAMES)_Period)+"; closed chart crossing only; source TF not confirmed; no entry permission");
            m_break_view.Event(frozen.line,bar,direction,false);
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
      ObserveFrozenSource(frame,bar);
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
         RememberBreak(frame,line,direction,bar);
        }
     }
public:
   CWave33HTFHumanObserver(){m_file=INVALID_HANDLE;m_points_file=INVALID_HANDLE;m_enabled=false;m_draw=false;m_dirty=false;}
   bool Open(const string tag,const string prefix,const bool enabled,const bool draw,const ENUM_TIMEFRAMES first,
             const ENUM_TIMEFRAMES second,const int left,const int right,const int history,const int extend,
             const double touch_points,const int retest_bars,const bool labels,const bool sources,const bool keep_history,
             const bool focus,const bool chart_breaks,const bool markers,const int break_history,const int snapshot_history,const bool verify_sources,
             const W33HTFSnapshotMoment capture_moment,const bool channel_pairs)
     {
      m_enabled=enabled;m_tag=tag;m_prefix=prefix+"HTF_";m_draw=draw && enabled;m_dirty=false;
      m_tf[0]=first;m_tf[1]=second;m_history=history;m_extend=extend;m_touch=touch_points*_Point;
      m_retest_bars=retest_bars;m_labels=labels;m_sources=sources;m_keep_history=keep_history;
      m_focus=focus;m_chart_breaks=chart_breaks;m_layout_dirty=false;m_chart_seen_open=0;m_chart_last_closed=0;
      m_break_view.Configure(m_prefix,m_draw && markers,focus,break_history);
      m_verify_sources=verify_sources;ArrayResize(m_frozen,0);for(int lane=0;lane<2;lane++)ZeroMemory(m_snapshot_lanes[lane]);
      if(capture_moment!=W33_HTF_W2_REVERSAL_CONFIRMED)return false;
      m_capture_moment=W33_HTF_W2_REVERSAL_CONFIRMED;m_channel_pairs=channel_pairs;
      m_wave_view.Configure(prefix,m_draw,labels,sources,snapshot_history,extend,W33HTFSnapshotStageLabel(capture_moment));
      ArrayInitialize(m_last,0);ArrayInitialize(m_last_closed,0);ArrayInitialize(m_previous_close,0);
      ArrayInitialize(m_open_seen,0);ArrayInitialize(m_primed,false);ArrayResize(m_watches,0);
      m_chart_open_seen=0;for(int i=0;i<2;i++)m_signature[i]="";
      if(!enabled)return true;
      if((capture_moment!=W33_HTF_W1_CONFIRMED && capture_moment!=W33_HTF_W2_REVERSAL_CONFIRMED) ||
         first==second || first==PERIOD_CURRENT || second==PERIOD_CURRENT || first==PERIOD_MN1 || second==PERIOD_MN1 || history<left+right+3 || history>2000 ||
         extend<1 || extend>10000 || snapshot_history<1 || snapshot_history>100 || retest_bars<1 || retest_bars>200 || break_history<1 || break_history>64 ||
         !MathIsValidNumber(touch_points) || touch_points<0)return false;
      for(int i=0;i<2;i++)if(!m_core[i].Configure(m_tf[i],left,right,history,MathMax(_Point,SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE))))return false;
      m_file=FileOpen(tag+"_htf_structure.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
      if(m_file==INVALID_HANDLE)return false;
      m_points_file=FileOpen(tag+"_htf_source_points.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
      if(m_points_file==INVALID_HANDLE)return false;
      FileWrite(m_points_file,"setup_id","revision","snapshot_at","line_id","source_tf","point_role","bar_time","price","known_at",
         "observed_bar_time","bar_high","bar_low","time_match","price_match","status");FileFlush(m_points_file);
      FileWrite(m_file,"event","observed_at","setup_id","source_tf","line_id","line_kind","line_available_at",
         "point1_at","point1_price","point1_known_at","point2_at","point2_price","point2_known_at",
         "third_at","third_price","third_known_at","channel_width","channel_direction","geometry1_price","geometry2_price","source_close_at",
         "evaluated_price","line_price","signed_distance_r","state","detail","evaluated_tf","evaluated_bar_closed_at","policy");FileFlush(m_file);return true;
     }
   void WaveEvent(const W33Event &event)
     {
      if(!m_enabled || event.setup.setup_id=="" || (event.setup.direction!=1 && event.setup.direction!=-1))return;
      int lane=event.setup.direction>0?0:1;
      bool capture=event.event_type=="SIGNAL" && W33HTFShouldCapture(W33_HTF_W2_REVERSAL_CONFIRMED,event);
      if(!capture)
        {
         if(m_snapshot_lanes[lane].setup_id==event.setup.setup_id && m_snapshot_lanes[lane].active &&
            (event.event_type=="INVALIDATE" || event.event_type=="SKIP" || event.event_type=="EXIT" || event.event_type=="TEST_END" ||
             event.event_type=="WAVE1_EXTENSION_STARTED"))
            m_snapshot_lanes[lane].active=false;
         return;
        }
      W33Setup setup=event.setup;datetime at=event.at;
      if(at<=0 || setup.wave1_peak_known_at>at || !setup.wave1_peak_fixed)return;
      if(m_snapshot_lanes[lane].setup_id==setup.setup_id && m_snapshot_lanes[lane].revision==setup.wave1_revision)return;
      int keep=0;
      for(int i=0;i<ArraySize(m_frozen);i++)if(m_frozen[i].direction!=setup.direction)m_frozen[keep++]=m_frozen[i];
      ArrayResize(m_frozen,keep);
      m_snapshot_lanes[lane].setup_id=setup.setup_id;m_snapshot_lanes[lane].revision=setup.wave1_revision;
      m_snapshot_lanes[lane].captured_at=at;m_snapshot_lanes[lane].active=true;
      bool wave2=m_capture_moment==W33_HTF_W2_REVERSAL_CONFIRMED;
      string stage=wave2?"WAVE2":"WAVE1";
      double reference=wave2 && W33HTFValidPrice(setup.entry_price)?setup.entry_price:(wave2?setup.wave2_extreme_price:setup.wave1_peak_price);
      string reference_kind=wave2?(W33HTFValidPrice(setup.entry_price)?"SIGNAL_ENTRY_REFERENCE":"WAVE2_EXTREME_FALLBACK"):"WAVE1_PEAK";
      double risk=wave2 && setup.risk_points>0?setup.risk_points*_Point:0;
      int chart_seconds=PeriodSeconds((ENUM_TIMEFRAMES)_Period);if(chart_seconds<=0)chart_seconds=60;
      for(int frame=0;frame<2;frame++)
        {
         W33HTFLine lines[];m_core[frame].Lines(lines);int selected[];string aliases[];
         int selected_count=W33HTFSelectHumanSnapshot(lines,at,_Point,m_focus,m_channel_pairs,selected,aliases);
         if(selected_count==0)
           {
            W33HTFLine blank;ZeroMemory(blank);blank.tf=m_tf[frame];
            Write(stage+"_LINES_UNAVAILABLE",blank,at,m_last_closed[frame],setup.setup_id,reference,0,0,"UNAVAILABLE","no confirmed geometry at selected snapshot event");continue;
           }
         // Verify every selected source before drawing. A failed native
         // channel side cannot leave a misleading single-sided channel.
         bool verified[];ArrayResize(verified,selected_count);bool pair_failed=false,pair_selected=false;
         for(int pick=0;pick<selected_count;pick++)
           {
            int i=selected[pick];verified[pick]=VerifySources(setup,lines[i],at);
            if(StringFind(lines[i].kind,"CHANNEL_")==0 && !verified[pick])pair_failed=true;
            for(int other=0;other<selected_count;other++)
               if(W33HTFChannelPair(lines[i],lines[selected[other]],at,_Point))pair_selected=true;
           }
         for(int pick=0;pick<selected_count;pick++)
           {
            int i=selected[pick];W33HTFLine line=lines[i];if(line.known_at>at)continue;
            double level=0;if(!W33HTFLineValue(line,at,level))continue;
            if(!verified[pick] || (m_focus && m_channel_pairs && pair_failed && StringFind(line.kind,"CHANNEL_")==0))
              {Write(stage+"_LINE_SOURCE_UNAVAILABLE",line,at,m_last_closed[frame],setup.setup_id,reference,level,risk,"UNAVAILABLE","native source point audit failed or paired boundary unavailable; line not drawn; no entry filter");continue;}
            int n=ArraySize(m_frozen);ArrayResize(m_frozen,n+1);
            m_frozen[n].line=line;m_frozen[n].setup_id=setup.setup_id;m_frozen[n].revision=setup.wave1_revision;
            m_frozen[n].direction=setup.direction;m_frozen[n].frame=frame;m_frozen[n].captured_at=at;
            m_frozen[n].human_detail=m_core[frame].Describe(line);
            m_frozen[n].expires=(datetime)((long)at+(long)m_extend*chart_seconds);
            string detail=FrozenDetail(m_frozen[n])+" capture_event="+event.event_type+" focus_reference="+reference_kind+
               " wave2_extreme_at="+T(setup.wave2_extreme_time)+" wave2_known_at="+T(setup.wave2_extreme_known_at)+" wave2_price="+N(setup.wave2_extreme_price);
            string focus_alias=aliases[pick];
            detail+=" channel_pairs="+(m_channel_pairs?"ON":"OFF")+" selected_count="+IntegerToString(selected_count)+
               " focus_policy=SUPPORT_AND_RESISTANCE_PLUS_CHANNEL merged_focus_line_id="+(focus_alias!=""?W33Hash(focus_alias):"");
            if(risk>0)detail+=" direction="+IntegerToString(setup.direction)+" trade_room_r="+N(setup.direction*(level-reference)/risk);
            Write(stage+"_LINE_SNAPSHOT",line,at,m_last_closed[frame],setup.setup_id,reference,level,risk,wave2?"FROZEN_AT_WAVE2_REVERSAL":"FROZEN_AT_WAVE1",detail);
            W33HTFHumanQuality quality;ZeroMemory(quality);m_core[frame].Quality(line,quality);
            m_wave_view.Capture(setup,line,at,focus_alias,pair_selected && !pair_failed,quality.touches,quality.broken_at,m_core[frame].Describe(line));
           }
        }
      if(m_file!=INVALID_HANDLE && m_dirty){FileFlush(m_file);m_dirty=false;}
      if(m_points_file!=INVALID_HANDLE)FileFlush(m_points_file);
     }
   // Only skip a repeat poll if every enabled reader consumed the current
   // source period. Failed chart copies and unprimed HTFs must retry.
   bool CurrentAt(const datetime now) const
     {
      if(!m_enabled)return true;
      if(m_dirty)return false;
      if(m_chart_breaks && (m_chart_seen_open<=0 || now<m_chart_seen_open ||
         now>=m_chart_seen_open+PeriodSeconds((ENUM_TIMEFRAMES)_Period)))return false;
      for(int frame=0;frame<2;frame++)
         if(!m_primed[frame] || m_open_seen[frame]<=0 || now<m_open_seen[frame] ||
            now>=m_open_seen[frame]+PeriodSeconds(m_tf[frame]))return false;
      return true;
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
                 {double level=0;if(W33HTFLineValue(lines[j],now,level))Write("LINE_AVAILABLE",lines[j],now,m_last_closed[frame],"",m_previous_close[frame],level,0,"KNOWN","human exterior line construction; no replayed break signals");}
               m_signature[frame]=signature;
              }
            if(!was_primed)Empty("BOOTSTRAP_COMPLETE",now,frame,"historical pivots available now; no historical crossing replay");
           }
        }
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
     {m_wave_view.Close(keep_objects);m_break_view.Close(keep_objects);if(m_points_file!=INVALID_HANDLE){FileFlush(m_points_file);FileClose(m_points_file);m_points_file=INVALID_HANDLE;}if(m_file!=INVALID_HANDLE){FileFlush(m_file);FileClose(m_file);m_file=INVALID_HANDLE;}if(!keep_objects && m_draw)ObjectsDeleteAll(0,m_prefix);m_enabled=false;}
   bool TakeLayoutDirty(){bool changed=m_break_view.TakeDirty() || m_layout_dirty;m_layout_dirty=false;return changed;}
  };
#endif
