#ifndef WAVE33_HTF_BREAKOUT_DISPLAY_MQH
#define WAVE33_HTF_BREAKOUT_DISPLAY_MQH
#include "HTFStructureCore.mqh"
#include "Types.mqh"

string W33HTFShortTF(const ENUM_TIMEFRAMES tf)
  {string text=EnumToString(tf);StringReplace(text,"PERIOD_","");return text;}
string W33HTFShortKind(const string kind)
  {
   if(kind=="TREND_HIGH")return "高値TL";
   if(kind=="TREND_LOW")return "安値TL";
   if(kind=="CHANNEL_BASE")return "CH基線";
   if(kind=="CHANNEL_PARALLEL")return "CH平行";
   if(kind=="HORIZONTAL_HIGH")return "高値水平";
   if(kind=="HORIZONTAL_LOW")return "安値水平";
   return kind;
  }
int W33HTFVisualPriority(const string kind)
  {if(StringFind(kind,"TREND_")==0)return 0;if(StringFind(kind,"CHANNEL_")==0)return 1;return 2;}

// View state only. These frozen annotations never enter any trading decision.
struct W33HTFBreakMark
  {
   string group,line_ids,kinds,tip;
   W33HTFLine line;
   datetime observed_at,closed_at;
   double close_price;
   int direction,serial,count;
   bool source_confirmed;
  };
class CWave33HTFBreakDisplay
  {
private:
   string m_prefix;
   bool m_enabled,m_focus,m_dirty;
   int m_limit,m_serial;
   W33HTFBreakMark m_marks[];
   void Segment(const string name,const datetime a,const double pa,const datetime b,const double pb,const color ink,const int width,const string tip)
     {
      if(b<=a || !W33HTFValidPrice(pa) || !W33HTFValidPrice(pb))return;
      if(ObjectFind(0,name)<0)ObjectCreate(0,name,OBJ_TREND,0,a,pa,b,pb);
      else{ObjectMove(0,name,0,a,pa);ObjectMove(0,name,1,b,pb);}
      ObjectSetInteger(0,name,OBJPROP_RAY_LEFT,false);ObjectSetInteger(0,name,OBJPROP_RAY_RIGHT,false);
      ObjectSetInteger(0,name,OBJPROP_COLOR,ink);ObjectSetInteger(0,name,OBJPROP_STYLE,STYLE_SOLID);
      ObjectSetInteger(0,name,OBJPROP_WIDTH,width);ObjectSetInteger(0,name,OBJPROP_BACK,false);
      ObjectSetInteger(0,name,OBJPROP_SELECTABLE,false);ObjectSetString(0,name,OBJPROP_TOOLTIP,tip);
     }
   void Draw(const int slot)
     {
      W33HTFBreakMark mark=m_marks[slot];
      string key=m_prefix+IntegerToString(slot)+"_";
      color ink=mark.source_confirmed?(mark.direction>0?clrLime:clrTomato):(mark.direction>0?clrDeepSkyBlue:clrViolet);
      string arrow=key+"arrow";
      if(ObjectFind(0,arrow)<0)ObjectCreate(0,arrow,OBJ_ARROW,0,mark.observed_at,mark.close_price);
      else ObjectMove(0,arrow,0,mark.observed_at,mark.close_price);
      ObjectSetInteger(0,arrow,OBJPROP_ARROWCODE,mark.direction>0?233:234);
      ObjectSetInteger(0,arrow,OBJPROP_ANCHOR,mark.direction>0?ANCHOR_TOP:ANCHOR_BOTTOM);
      ObjectSetInteger(0,arrow,OBJPROP_WIDTH,mark.source_confirmed?3:1);ObjectSetInteger(0,arrow,OBJPROP_COLOR,ink);
      ObjectSetInteger(0,arrow,OBJPROP_BACK,false);ObjectSetInteger(0,arrow,OBJPROP_SELECTABLE,false);
      ObjectSetString(0,arrow,OBJPROP_TOOLTIP,mark.tip);
      int seconds=PeriodSeconds((ENUM_TIMEFRAMES)_Period);if(seconds<=0)seconds=60;
      datetime begin=(datetime)MathMax((long)mark.line.known_at,(long)(mark.closed_at-12*seconds));
      datetime end=mark.observed_at+6*seconds;double a=0,b=0;
      if(W33HTFLineValue(mark.line,begin,a) && W33HTFLineValue(mark.line,end,b))
         Segment(key+"frozen_line",begin,a,end,b,ink,mark.source_confirmed?3:2,mark.tip);
      string caption=mark.source_confirmed?W33HTFShortTF(mark.line.tf)+(mark.direction>0?"↑確定 ":"↓確定 "):
         W33HTFShortTF((ENUM_TIMEFRAMES)_Period)+(mark.direction>0?"↑ ":"↓ ");
      if(!mark.source_confirmed)caption+=W33HTFShortTF(mark.line.tf);
      caption+=W33HTFShortKind(mark.line.kind);
      if(!mark.source_confirmed)caption+=" 未確定";
      if(mark.count>1)caption+=" +"+IntegerToString(mark.count-1);
      string text=key+"cap";
      if(ObjectFind(0,text)<0)ObjectCreate(0,text,OBJ_TEXT,0,mark.observed_at,mark.close_price);
      else ObjectMove(0,text,0,mark.observed_at,mark.close_price);
      ObjectSetString(0,text,OBJPROP_TEXT,caption);ObjectSetString(0,text,OBJPROP_TOOLTIP,mark.tip);
      ObjectSetInteger(0,text,OBJPROP_ANCHOR,ANCHOR_LEFT);ObjectSetInteger(0,text,OBJPROP_FONTSIZE,9);
      ObjectSetInteger(0,text,OBJPROP_COLOR,ink);ObjectSetInteger(0,text,OBJPROP_BACK,false);
      ObjectSetInteger(0,text,OBJPROP_SELECTABLE,false);
      m_dirty=true;
     }
public:
   CWave33HTFBreakDisplay(){m_enabled=false;m_dirty=false;m_limit=8;m_serial=0;}
   void Configure(const string prefix,const bool enabled,const bool focus,const int limit)
     {m_prefix=prefix+"BREAK_";m_enabled=enabled;m_focus=focus;m_limit=limit;m_serial=0;m_dirty=false;ArrayResize(m_marks,0);}
   void Event(const W33HTFLine &line,const W33HTFBar &bar,const int direction,const bool source_confirmed)
     {
      if(!m_enabled || (direction!=1 && direction!=-1) || (m_focus && W33HTFVisualPriority(line.kind)>1))return;
      string group=EnumToString(line.tf)+"|"+(string)bar.closed_at+"|"+(string)bar.known_at+"|"+(string)direction+"|"+(string)source_confirmed;
      int slot=-1;
      for(int i=0;i<ArraySize(m_marks);i++)if(m_marks[i].group==group){slot=i;break;}
      if(slot<0)
        {
         slot=ArraySize(m_marks);
         if(slot<m_limit)ArrayResize(m_marks,slot+1);
         else
           {slot=0;for(int i=1;i<ArraySize(m_marks);i++)if(m_marks[i].serial<m_marks[slot].serial)slot=i;ObjectsDeleteAll(0,m_prefix+IntegerToString(slot)+"_");}
         ZeroMemory(m_marks[slot]);m_marks[slot].group=group;m_marks[slot].serial=++m_serial;
         m_marks[slot].line=line;m_marks[slot].observed_at=bar.known_at;m_marks[slot].closed_at=bar.closed_at;
         m_marks[slot].close_price=bar.close;m_marks[slot].direction=direction;m_marks[slot].source_confirmed=source_confirmed;
         m_marks[slot].tip=(source_confirmed?"SOURCE CLOSED CONFIRMATION":"CHART CLOSED CROSS ONLY; SOURCE TF NOT CONFIRMED")+
            "\nobserved="+TimeToString(bar.known_at,TIME_DATE|TIME_SECONDS)+"\nbar_closed="+TimeToString(bar.closed_at,TIME_DATE|TIME_SECONDS)+
            "\nclose="+DoubleToString(bar.close,_Digits)+"\nOBSERVATION ONLY; not an order or entry permission";
        }
      if(StringFind(m_marks[slot].line_ids,"|"+line.id+"|")>=0)return;
      m_marks[slot].line_ids+="|"+line.id+"|";m_marks[slot].count++;
      if(W33HTFVisualPriority(line.kind)<W33HTFVisualPriority(m_marks[slot].line.kind))m_marks[slot].line=line;
      m_marks[slot].tip+="\n"+W33HTFShortTF(line.tf)+" "+W33HTFShortKind(line.kind)+" id="+W33Hash(line.id)+
         " available="+TimeToString(line.known_at,TIME_DATE|TIME_SECONDS)+"\nsource="+
         TimeToString(line.t1,TIME_DATE|TIME_MINUTES)+" -> "+TimeToString(line.t2,TIME_DATE|TIME_MINUTES);
      Draw(slot);
     }
   bool TakeDirty(){bool dirty=m_dirty;m_dirty=false;return dirty;}
   void Close(const bool keep){if(!keep && m_enabled)ObjectsDeleteAll(0,m_prefix);m_enabled=false;}
  };
#endif
