#ifndef WAVE33_HTF_HUMAN_DISPLAY_MQH
#define WAVE33_HTF_HUMAN_DISPLAY_MQH
#include "HTFStructureCore.mqh"
#include "Types.mqh"

// Display only. A setup/revision is an immutable observation snapshot. Source
// connectors are retrospective evidence; effective coloured segments never
// start before the caller's observation time. No tick/layout/history polling.
class CWave33HTFHumanDisplay
  {
private:
   string m_prefix,m_groups[],m_line_ids[],m_stage,m_source_keys[];
   datetime m_group_at[];
   bool m_enabled,m_labels,m_sources;
   int m_history,m_forward,m_next_slot;

   string Hash(const string value) const
     {
      uint hash=2166136261;
      for(int i=0;i<StringLen(value);i++)
        {hash^=(uint)StringGetCharacter(value,i);hash*=16777619;}
      return StringFormat("%08X",hash);
     }
   string TF(const ENUM_TIMEFRAMES tf) const
     {string result=EnumToString(tf);StringReplace(result,"PERIOD_","");return result;}
   string T(const datetime at) const
     {return at>0?TimeToString(at,TIME_DATE|TIME_MINUTES):"unavailable";}
   string ShortT(const datetime at) const
     {
      string result=T(at);
      // yyyy.mm.dd hh:mm -> mm/dd hh:mm. Full year remains in the tooltip.
      if(StringLen(result)>=16){result=StringSubstr(result,5);StringReplace(result,".","/");}
      return result;
     }
   string P(const double price) const{return DoubleToString(price,_Digits);}
   string Kind(const W33HTFLine &line) const
     {
      if(line.kind=="HORIZONTAL_HIGH")return "高値水平";
      if(line.kind=="HORIZONTAL_LOW")return "安値水平";
      if(line.kind=="TREND_HIGH")return "高値TL";
      if(line.kind=="TREND_LOW")return "安値TL";
      if(line.kind=="CHANNEL_BASE")return "CH基線";
      if(line.kind=="CHANNEL_PARALLEL")return "CH平行";
      return line.kind;
     }
   color Ink(const ENUM_TIMEFRAMES tf) const
     {return tf==PERIOD_H1?clrGold:(tf==PERIOD_H4?clrDeepSkyBlue:clrOrchid);}
   string SlotPrefix(const int slot) const
     {return m_prefix+IntegerToString(slot)+"_";}
   int GroupSlot(const string group,const datetime observed_at)
     {
      for(int i=0;i<m_history;i++)
         if(m_groups[i]==group)return m_group_at[i]==observed_at?i:-1;
      int slot=m_next_slot;m_next_slot=(m_next_slot+1)%m_history;
      ObjectsDeleteAll(0,SlotPrefix(slot));
      m_groups[slot]=group;m_group_at[slot]=observed_at;m_line_ids[slot]="";m_source_keys[slot]="";return slot;
     }
   void Style(const string name,const color ink,const string tip,const bool back)
     {
      ObjectSetInteger(0,name,OBJPROP_COLOR,ink);
      ObjectSetInteger(0,name,OBJPROP_BACK,back);
      ObjectSetInteger(0,name,OBJPROP_SELECTABLE,false);
      ObjectSetInteger(0,name,OBJPROP_HIDDEN,true);
      ObjectSetString(0,name,OBJPROP_TOOLTIP,tip);
     }
   void Segment(const string name,const datetime a,const double pa,const datetime b,const double pb,
                const color ink,const ENUM_LINE_STYLE style,const int width,const string tip)
     {
      if(a<=0 || b<=a || !W33HTFValidPrice(pa) || !W33HTFValidPrice(pb))return;
      if(!ObjectCreate(0,name,OBJ_TREND,0,a,pa,b,pb))return;
      ObjectSetInteger(0,name,OBJPROP_RAY_LEFT,false);
      ObjectSetInteger(0,name,OBJPROP_RAY_RIGHT,false);
      ObjectSetInteger(0,name,OBJPROP_STYLE,style);
      ObjectSetInteger(0,name,OBJPROP_WIDTH,width);
      Style(name,ink,tip,true);
     }
   void Text(const string name,const datetime at,const double price,const string caption,
             const color ink,const int anchor,const string tip)
     {
      if(!m_labels || at<=0 || !W33HTFValidPrice(price))return;
      if(!ObjectCreate(0,name,OBJ_TEXT,0,at,price))return;
      ObjectSetString(0,name,OBJPROP_TEXT,caption);
      ObjectSetString(0,name,OBJPROP_FONT,"Meiryo");
      ObjectSetInteger(0,name,OBJPROP_FONTSIZE,8);
      ObjectSetInteger(0,name,OBJPROP_ANCHOR,anchor);
      Style(name,ink,tip,false);
     }
   void Point(const string name,const datetime at,const double price,const string caption,
              const color ink,const int anchor,const string tip)
     {
      if(at<=0 || !W33HTFValidPrice(price))return;
      if(ObjectCreate(0,name,OBJ_ARROW,0,at,price))
        {
         ObjectSetInteger(0,name,OBJPROP_ARROWCODE,159);
         ObjectSetInteger(0,name,OBJPROP_WIDTH,2);
         Style(name,ink,tip,false);
        }
      Text(name+"T",at,price,caption,ink,anchor,tip);
     }
   double FixedRowStep(const double reference,const double source_a,const double source_b) const
     {
      // Read the viewport once when captured. Subsequent zoom/scroll/ticks do
      // not recalculate positions or trigger a shared label-layout pass.
      double high=ChartGetDouble(0,CHART_PRICE_MAX,0);
      double low=ChartGetDouble(0,CHART_PRICE_MIN,0);
      long height=ChartGetInteger(0,CHART_HEIGHT_IN_PIXELS,0);
      double step=MathMax(_Point*8.0,MathAbs(source_b-source_a)*0.025);
      if(height>0 && MathIsValidNumber(high) && MathIsValidNumber(low) && high>low)
         step=MathMax(_Point*2.0,(high-low)*17.0/(double)height);
      if(!MathIsValidNumber(step) || step<=0)step=reference*0.00005;
      return step;
     }
   void SourceSummary(const string name,const W33HTFLine &line,const datetime observed_at,
                      const double effective_price,const double source_a,const double source_b,
                      const color ink,const string short_setup,const string tip,const bool merged_focus,const string quality_status)
     {
      if(!m_labels)return;
      bool channel=StringFind(line.kind,"CHANNEL_")==0;
      bool has_c=channel && line.third_time>0 && W33HTFValidPrice(line.third_price);
      int rows=has_c?4:3;
      double step=FixedRowStep(effective_price,source_a,source_b);
      string caption=TF(line.tf)+" "+Kind(line)+(merged_focus?" / TL":"")+" "+quality_status;
      if(line.channel_parallel)caption+=" (基線A/B・幅C)";
      caption+=" ["+short_setup+"] "+m_stage;
      string evidence_tip=tip+"\nFixed source summary, not a price level or trading boundary. Text spacing was fixed once at capture.";
      Text(name+"T0",observed_at,effective_price+step*rows,caption,ink,ANCHOR_LEFT_LOWER,evidence_tip);
      string base=channel?"基線":"";
      Text(name+"T1",observed_at,effective_price+step*(rows-1),base+"A "+ShortT(line.t1)+" "+P(source_a),
           ink,ANCHOR_LEFT_LOWER,evidence_tip);
      Text(name+"T2",observed_at,effective_price+step*(rows-2),base+"B "+ShortT(line.t2)+" "+P(source_b),
           ink,ANCHOR_LEFT_LOWER,evidence_tip);
      if(has_c)
         Text(name+"T3",observed_at,effective_price+step,"幅C "+ShortT(line.third_time)+" "+P(line.third_price),
              clrOrchid,ANCHOR_LEFT_LOWER,evidence_tip);
     }
public:
   CWave33HTFHumanDisplay()
     {m_enabled=false;m_labels=false;m_sources=false;m_history=1;m_forward=12;m_next_slot=0;}
   void Configure(const string prefix,const bool enabled,const bool labels,const bool source_links,
                  const int history_count,const int forward_chart_bars,const string stage)
     {
      if(m_prefix!="")ObjectsDeleteAll(0,m_prefix);
      // Deliberately outside the EA's ordinary prefix so the shared dynamic
      // label-layout manager cannot adopt or move these static source labels.
      m_prefix="W33SRC_"+Hash(prefix)+"_";
      m_enabled=enabled;m_labels=labels;m_sources=source_links;m_stage=stage;
      m_history=history_count;if(m_history<1)m_history=1;if(m_history>100)m_history=100;
      m_forward=forward_chart_bars;if(m_forward<1)m_forward=1;if(m_forward>10000)m_forward=10000;
      m_next_slot=0;
      ArrayResize(m_groups,m_history);ArrayResize(m_line_ids,m_history);ArrayResize(m_source_keys,m_history);
      ArrayResize(m_group_at,m_history);
      for(int i=0;i<m_history;i++){m_groups[i]="";m_group_at[i]=0;m_line_ids[i]="";m_source_keys[i]="";}
      ObjectsDeleteAll(0,m_prefix);
     }
   void Capture(const W33Setup &setup,const W33HTFLine &line,const datetime observed_at,const string focus_alias="",const bool shared_channel_evidence=false,
                const int touches=2,const datetime broken_at=0,const string quality_detail="")
     {
      if(!m_enabled || setup.setup_id=="" || line.id=="" || observed_at<=0 ||
         line.known_at<=0 || line.known_at>observed_at ||
         line.origin1_known_at>observed_at || line.origin2_known_at>observed_at ||
         (line.third_time>0 && line.third_known_at>observed_at))return;
      int seconds=PeriodSeconds((ENUM_TIMEFRAMES)_Period);if(seconds<=0)seconds=60;
      datetime end=(datetime)((long)observed_at+(long)m_forward*seconds);
      double effective_start=0,effective_end=0;
      if(!W33HTFLineValue(line,observed_at,effective_start) ||
         !W33HTFLineValue(line,end,effective_end))return;
      double source_a=line.p1,source_b=line.p2;
      if(line.channel_parallel)
        {
         // The parallel's p1/p2 are shifted geometry, not observed candle
         // highs/lows. A/B always identify the actual unshifted base pivots.
         source_a-=line.channel_direction*line.channel_width;
         source_b-=line.channel_direction*line.channel_width;
        }
      if(!W33HTFValidPrice(source_a) || !W33HTFValidPrice(source_b))return;
      string group=setup.setup_id+"|r"+IntegerToString(setup.wave1_revision);
      int slot=GroupSlot(group,observed_at);if(slot<0)return;
      string needle="\n"+line.id+"\n";
      if(StringFind(m_line_ids[slot],needle)>=0)return;
      m_line_ids[slot]+=needle;
      string short_setup=StringSubstr(Hash(setup.setup_id),0,5)+" r"+IntegerToString(setup.wave1_revision);
      string code=TF(line.tf)+" "+Kind(line);
      string name=SlotPrefix(slot)+Hash(line.id);
      string tip="setup_id="+setup.setup_id+"\nrevision="+IntegerToString(setup.wave1_revision)+
         "\nline_id="+line.id+"\n"+code+"\nsnapshot_stage="+m_stage+"\nsnapshot_observed_at="+T(observed_at)+
         "\nfixed_window_end="+T(end)+" (setup end may stop observation earlier)"+
         "\nline_available_at="+T(line.known_at)+
         "\nA="+T(line.t1)+" @"+P(source_a)+" known="+T(line.origin1_known_at)+
         "\nB="+T(line.t2)+" @"+P(source_b)+" known="+T(line.origin2_known_at)+
         "\neffective_geometry_at_A="+P(line.p1)+"\neffective_geometry_at_B="+P(line.p2)+
         "\nSolid: geometry frozen at snapshot. Grey dashed: retrospective source evidence."+
         "\nA/B times are source candle OPEN times; extremes may occur later inside that candle, not at that exact M1 minute.";
      if(line.third_time>0)
         tip+="\nC="+T(line.third_time)+" @"+P(line.third_price)+" known="+T(line.third_known_at)+
              "\nchannel_width="+P(line.channel_width);
      if(line.channel_parallel)
         tip+="\nA/B are true CHANNEL_BASE pivots; parallel geometry is shifted through C, not actual A/B market prices.";
      if(focus_alias!="")tip+="\nMerged coincident nearest-focus geometry: "+focus_alias+"; channel provenance retained; no duplicate TL ink.";
      bool channel=StringFind(line.kind,"CHANNEL_")==0;
      string quality_status=(channel?"基線":"")+(broken_at>0?"突破済(旧線)":(touches>=3?"3点確認":"2点候補"));
      if(StringFind(line.kind,"HORIZONTAL_")==0)quality_status="直近確定水平";
      tip+="\nHuman rule assessment: "+quality_detail+"\nStatus assessed at W2, not a historical availability assertion or a trade filter.";
      color ink=broken_at>0?clrDarkGray:Ink(line.tf);
      Segment(name+"L",observed_at,effective_start,end,effective_end,ink,broken_at>0?STYLE_DASH:STYLE_SOLID,2,tip);
      // BASE and PARALLEL share real A/B/C. Render the evidence and its
      // multi-row caption once, with a compact label on the parallel side.
      if(line.channel_parallel && shared_channel_evidence)
         Text(name+"SIDE",observed_at,effective_start,TF(line.tf)+" CH平行 C ["+short_setup+"] "+quality_status+(focus_alias!=""?" / TL":""),ink,ANCHOR_LEFT_UPPER,tip);
      else SourceSummary(name,line,observed_at,effective_start,source_a,source_b,ink,short_setup,tip,focus_alias!="",quality_status);
      if(!m_sources)return;
      string source_key="\n"+TF(line.tf)+"|"+(string)line.t1+"|"+P(source_a)+"|"+(string)line.t2+"|"+P(source_b)+
         "|"+(string)line.third_time+"|"+P(line.third_price)+"\n";
      if(StringFind(m_source_keys[slot],source_key)>=0)return;
      m_source_keys[slot]+=source_key;
      Segment(name+"S",line.t1,source_a,line.t2,source_b,clrSilver,STYLE_DASH,1,tip);
      bool high=line.kind=="TREND_HIGH" || line.kind=="HORIZONTAL_HIGH" ||
                (StringFind(line.kind,"CHANNEL_")==0 && line.channel_direction<0);
      int anchor_a=high?ANCHOR_RIGHT_LOWER:ANCHOR_RIGHT_UPPER;
      int anchor_b=high?ANCHOR_LEFT_LOWER:ANCHOR_LEFT_UPPER;
      string tag=" ["+short_setup+"]";
      if(line.t1==line.t2)
         Point(name+"A",line.t1,source_a,code+" A=B "+ShortT(line.t1)+" "+P(source_a)+tag,ink,anchor_b,tip);
      else
        {
         Point(name+"A",line.t1,source_a,code+" A "+ShortT(line.t1)+" "+P(source_a)+tag,ink,anchor_a,tip);
         Point(name+"B",line.t2,source_b,code+" B "+ShortT(line.t2)+" "+P(source_b)+tag,ink,anchor_b,tip);
        }
      if(line.third_time>0 && W33HTFValidPrice(line.third_price))
         Point(name+"C",line.third_time,line.third_price,TF(line.tf)+" CH C "+ShortT(line.third_time)+
               " "+P(line.third_price)+tag,clrOrchid,high?ANCHOR_LEFT_UPPER:ANCHOR_LEFT_LOWER,tip);
     }
   void Close(const bool keep)
     {if(!keep && m_prefix!="")ObjectsDeleteAll(0,m_prefix);m_enabled=false;}
  };
#endif
