#ifndef WAVE33_REWARD_RATIO_EXECUTION_MQH
#define WAVE33_REWARD_RATIO_EXECUTION_MQH
#include "RewardRatio.mqh"
// EA-local native source / waiting adapter. The fixed selection and crossing
// policy has no terminal access and lives in H1BreakoutWait.mqh.
CWave33HTFCore g_h1_wait_core;
datetime g_h1_wait_source_open=0,g_h1_wait_last_source=0;
bool g_h1_wait_source_ready=false;
int g_h1_wait_file=INVALID_HANDLE;

bool H1WaitOpen()
  {
   if(!g_h1_wait_core.Configure(PERIOD_H1,2,2,256))return false;
   g_h1_wait_file=FileOpen(g_tag+"_h1_breakout_wait.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
   if(g_h1_wait_file==INVALID_HANDLE)return false;
   FileWrite(g_h1_wait_file,"observed_at","setup_id","event","reason","enabled","direction","armed_at","deadline",
      "line_id","line_kind","line_known_at","a_at","a_price","a_known_at","b_at","b_price","b_known_at",
      "c_at","c_price","c_known_at","geometry1_price","geometry2_price","channel_direction","channel_width",
      "line_now","original_entry","original_sl","original_risk","current_entry","current_tp","wave1_peak",
      "tested_bar_closed_at","tested_bid_close","last_source_bar","source_ready");FileFlush(g_h1_wait_file);return true;
  }
void H1WaitClose(){if(g_h1_wait_file!=INVALID_HANDLE){FileClose(g_h1_wait_file);g_h1_wait_file=INVALID_HANDLE;}}
void UpdateH1WaitSource()
  {
   datetime now=TimeCurrent(),open=iTime(_Symbol,PERIOD_H1,0);
   if(open<=0 || (g_h1_wait_source_ready && open==g_h1_wait_source_open))return;
   MqlRates rates[];ArraySetAsSeries(rates,false);
   int count=CopyRates(_Symbol,PERIOD_H1,1,256,rates);
   if(count<256){g_h1_wait_source_ready=false;return;}
   bool valid=true;
   for(int i=0;i<count;i++)
     {
      if(rates[i].time<=g_h1_wait_last_source)continue;
      W33HTFBar bar;bar.time=rates[i].time;bar.closed_at=bar.time+3600;bar.known_at=now;
      bar.open=rates[i].open;bar.high=rates[i].high;bar.low=rates[i].low;bar.close=rates[i].close;
      if(bar.closed_at>now)continue;
      if(!g_h1_wait_core.Feed(bar)){valid=false;break;}
      g_h1_wait_last_source=bar.time;
     }
   g_h1_wait_source_ready=valid;g_h1_wait_source_open=open;
  }
void H1WaitLog(const int i,const string event,const string reason,const datetime bar_closed=0,const double close=0)
  {
   if(i<0 || i>=ArraySize(g_records))return;
   W33H1WaitState state=g_records[i].h1_wait;W33Setup setup=g_records[i].setup;
   W33HTFLine line=state.line;double level=0;W33HTFLineValue(line,TimeCurrent(),level);
   double a=line.p1,b=line.p2;
   if(line.channel_parallel){a-=line.channel_direction*line.channel_width;b-=line.channel_direction*line.channel_width;}
   if(g_h1_wait_file!=INVALID_HANDLE)
     {
      FileWrite(g_h1_wait_file,W33Time(TimeCurrent()),setup.setup_id,event,reason,InpH1BreakoutWait,setup.direction,
         W33Time(state.armed_at),W33Time(state.deadline),W33CSVCell(line.id),line.kind,W33Time(line.known_at),
         W33Time(line.t1),DoubleToString(a,12),W33Time(line.origin1_known_at),W33Time(line.t2),DoubleToString(b,12),W33Time(line.origin2_known_at),
         W33Time(line.third_time),DoubleToString(line.third_price,12),W33Time(line.third_known_at),DoubleToString(line.p1,12),DoubleToString(line.p2,12),line.channel_direction,DoubleToString(line.channel_width,12),
         DoubleToString(level,12),DoubleToString(state.original_entry,12),DoubleToString(state.original_sl,12),DoubleToString(state.original_risk,12),
         DoubleToString(setup.entry_price,12),DoubleToString(setup.tp_price,12),DoubleToString(setup.wave1_peak_price,12),W33Time(bar_closed),DoubleToString(close,12),W33Time(g_h1_wait_last_source),g_h1_wait_source_ready);
      FileFlush(g_h1_wait_file);
     }
  }
void H1WaitDraw(const int i,const string status)
  {
   if(!g_effective_draw || !InpHTFDraw)return;
   W33H1WaitState wait=g_records[i].h1_wait;
   if(wait.line.known_at<=0)return;
   datetime until=wait.active?wait.deadline:TimeCurrent();double first=0,last=0;
   if(until<=wait.armed_at || !W33HTFLineValue(wait.line,wait.armed_at,first) || !W33HTFLineValue(wait.line,until,last))return;
   string name=g_prefix+W33Hash(g_records[i].setup.setup_id)+"_H1_WAIT";
   if(ObjectFind(0,name)<0)ObjectCreate(0,name,OBJ_TREND,0,wait.armed_at,first,until,last);
   else ObjectMove(0,name,1,until,last);
   ObjectSetInteger(0,name,OBJPROP_COLOR,clrDarkOrange);ObjectSetInteger(0,name,OBJPROP_WIDTH,2);
   ObjectSetInteger(0,name,OBJPROP_RAY_LEFT,false);ObjectSetInteger(0,name,OBJPROP_RAY_RIGHT,false);
   ObjectSetString(0,name,OBJPROP_TOOLTIP,"H1 breakout wait "+status+" | "+wait.line.id+" | fixed at "+W33Time(wait.armed_at));
   if(ObjectFind(0,name+"_label")<0)
     {ObjectCreate(0,name+"_label",OBJ_TEXT,0,wait.armed_at,first);ObjectSetInteger(0,name+"_label",OBJPROP_COLOR,clrDarkOrange);ObjectSetInteger(0,name+"_label",OBJPROP_FONTSIZE,8);}
   ObjectSetString(0,name+"_label",OBJPROP_TEXT,"H1 突破待ち "+status+" #"+StringSubstr(W33Hash(g_records[i].setup.setup_id),0,4));
  }
void EndH1Wait(const int i,const string reason)
  {
   g_records[i].h1_wait.active=false;
   W33Setup s=g_records[i].setup;s.entry_status="SKIPPED";s.skip_reason=reason;g_records[i].setup=s;
   H1WaitLog(i,"WAIT_CANCEL",reason);H1WaitDraw(i,"終了");Emit(s,"SKIP","EXCLUSION",reason);
   g_engine.FinishUnordered(s.setup_id,TimeCurrent(),reason);
  }
// Only the executable quote changes. Initial SL and W1 identity never move.
// The original W1 room check already ran before waiting. Reapplying it after
// deliberately crossing W1 would silently cancel the hypothesis itself.
bool RefreshFixedEntry(const int i,W33Setup &s,string &reason)
  {
   MqlTick tick;if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0 || tick.ask<tick.bid){reason="NO_QUOTE";return false;}
   if(g_records[i].h1_delayed_entry && !H1WaitFinalGate(i,tick,reason))return false;
   s.entry_price=s.direction>0?tick.ask:tick.bid;s.sl_price=g_records[i].initial_sl_price;
   s.spread_points=(tick.ask-tick.bid)/_Point;
   double risk=s.direction*(s.entry_price-s.sl_price);
   if(!W33HTFValidPrice(s.sl_price) || risk<=0){reason="INVALID_FROZEN_INITIAL_SL";return false;}
   double distance=MathMax(SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL),SymbolInfoInteger(_Symbol,SYMBOL_TRADE_FREEZE_LEVEL))*_Point;
   double exit_quote=s.direction>0?tick.bid:tick.ask;
   if(s.direction*(exit_quote-s.sl_price)<=0 || s.direction*(exit_quote-s.sl_price)<distance){reason="FROZEN_SL_BROKER_DISTANCE";return false;}
   double size=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(size<=0)size=_Point;
   if(!W33RewardTarget(s.entry_price,s.sl_price,s.direction,InpRewardR,size,_Digits,s.tp_price))
     {reason="INVALID_REWARD_TARGET";return false;}
   s.tp_rr_price=s.tp_price;
   if(s.direction*(s.tp_price-exit_quote)<distance){reason="FIXED_TP_BROKER_DISTANCE";return false;}
   s.risk_points=risk/_Point;s.intended_rr=InpRewardR;s.actual_rr=s.direction*(s.tp_price-s.entry_price)/risk;
   s.tp_extended_to_wave1=false;s.tp_adjustment_reason="FULL_FIXED_RR_ORIGINAL_SL";return true;
  }
bool H1WaitFinalGate(const int i,const MqlTick &tick,string &reason)
  {
   W33H1WaitState wait=g_records[i].h1_wait;W33Setup active;
   if(TimeCurrent()>=wait.deadline){reason="H1_WAIT_EXPIRED_AT_SUBMISSION";return false;}
   if(!g_engine.GetActive(g_records[i].setup.direction,active) || active.setup_id!=g_records[i].setup.setup_id || active.wave1_revision!=g_records[i].setup.wave1_revision)
     {reason="H1_WAIT_INACTIVE_AT_SUBMISSION";return false;}
   if(tick.bid<=0 || tick.ask<tick.bid){reason="H1_WAIT_INVALID_FINAL_QUOTE";return false;}
   if(wait.direction>0?tick.bid<=wait.original_sl:tick.ask>=wait.original_sl){reason="H1_WAIT_SL_AT_SUBMISSION";return false;}
   double level=0;
   if(!W33HTFLineValue(wait.line,TimeCurrent(),level) || wait.direction*(tick.bid-level)<=0)
     {reason="H1_WAIT_BID_REVERSED_AT_SUBMISSION";return false;}
   return true;
  }
void EvaluateH1Wait(const int i,W33Setup &s)
  {
   UpdateH1WaitSource();W33HTFLine lines[];
   if(g_h1_wait_source_ready)g_h1_wait_core.Lines(lines);
   W33H1WaitSelection selected=W33SelectH1Wait(lines,s.direction,s.entry_price,s.sl_price,s.wave1_peak_price,TimeCurrent());
   bool armed=W33ArmH1Wait(g_records[i].h1_wait,selected,s.direction,s.entry_price,s.sl_price,TimeCurrent(),InpH1WaitMinutes);
   if(!armed)
     {
      g_records[i].h1_wait.line=selected.line;g_records[i].h1_wait.direction=s.direction;
      g_records[i].h1_wait.original_entry=s.entry_price;g_records[i].h1_wait.original_sl=s.sl_price;
      g_records[i].h1_wait.original_risk=s.direction*(s.entry_price-s.sl_price);
     }
   if(!InpH1BreakoutWait || !selected.blocked || !InpEnableTesterOrders || !TesterExecutionContext() || PositionBusy() || DayTradeWeekendDue())
     {
      g_records[i].h1_wait.active=false;
      H1WaitLog(i,"ENTRY_GATE",!InpH1BreakoutWait?"WAIT_OFF":selected.reason);
      SubmitFixedOrder(i,s);return;
     }
   if(!armed){EndH1Wait(i,"H1_WAIT_ARM_INVALID");return;}
   s.entry_status="H1_BREAKOUT_WAIT";g_records[i].setup=s;
   H1WaitLog(i,"WAIT_ARM",selected.reason);H1WaitDraw(i,"監視");Emit(s,"H1_WAIT_ARM","OBSERVATION",selected.reason);
  }
void ProcessH1Waits()
  {
   MqlTick tick;if(!SymbolInfoTick(_Symbol,tick))return;
   MqlRates bars[];ArraySetAsSeries(bars,false);int count=CopyRates(_Symbol,PERIOD_M1,1,2,bars);
   for(int i=0;i<ArraySize(g_records);i++)
     {
      if(!g_records[i].h1_wait.active)continue;
      W33Setup active;
      if(!g_engine.GetActive(g_records[i].setup.direction,active) || active.setup_id!=g_records[i].setup.setup_id || active.wave1_revision!=g_records[i].setup.wave1_revision)
        {EndH1Wait(i,"H1_WAIT_SETUP_INACTIVE_OR_REVISED|"+active.skip_reason);continue;}
      string cancel=W33H1WaitQuoteCancel(g_records[i].h1_wait,TimeCurrent(),tick.bid,tick.ask);
      if(cancel!=""){EndH1Wait(i,cancel);continue;}
      if(count!=2)continue;
      W33HTFBar bar;bar.time=bars[1].time;bar.closed_at=bar.time+60;bar.known_at=TimeCurrent();
      bar.open=bars[1].open;bar.high=bars[1].high;bar.low=bars[1].low;bar.close=bars[1].close;
      if(!W33ObserveH1Wait(g_records[i].h1_wait,bar,bars[0].close,bars[0].time+60))continue;
      double level=0;
      if(!W33HTFLineValue(g_records[i].h1_wait.line,TimeCurrent(),level) || g_records[i].setup.direction*(tick.bid-level)<=0)
        {H1WaitLog(i,"WAIT_CROSS_QUOTE_REVERSED","no order at old close; fresh crossing still required",bar.closed_at,bar.close);continue;}
      W33Setup s=g_records[i].setup;string why="";
      if(!RefreshFixedEntry(i,s,why)){EndH1Wait(i,"H1_WAIT_RELEASE_"+why);continue;}
      g_records[i].h1_wait.active=false;g_records[i].h1_delayed_entry=true;g_records[i].setup=s;
      H1WaitLog(i,"WAIT_RELEASE","fresh full M1 close crossed; next executable quote; SL frozen; volume and TP recalculated",bar.closed_at,bar.close);
      H1WaitDraw(i,"突破");Emit(s,"H1_WAIT_RELEASE","OBSERVATION","closed M1 Bid crossing; fixed original SL; new quote risk; no W1 room veto on release");
      SubmitFixedOrder(i,s);
     }
  }

// Keep the request-time broker TP while waiting for actual fill information.
// Once the entry order settles, reconcile full TP to actual weighted fill R.
// Never modify initial SL; broker confirmation, not request success, commits TP.
void ReconcileRewardRatio()
  {
   if(!InpEnableTesterOrders || !TesterExecutionContext())return;
   MqlTick tick;if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0 || tick.ask<tick.bid)return;
   for(int i=0;i<ArraySize(g_records);i++)
     {
      ulong ticket;if(!OwnedPosition(i,ticket) || !ScaleOutEntrySettled(i) || !PositionSelectByTicket(ticket))continue;
      DayTradeEnsureState(i); // Retry initialization after asynchronous entry settlement, even with step SL disabled.
      if(g_records[i].day_close_pending || TimeCurrent()<g_records[i].fixed_tp_next_retry)continue;
      int d=g_records[i].setup.direction;double entry=PositionGetDouble(POSITION_PRICE_OPEN),sl=PositionGetDouble(POSITION_SL);
      double risk=d*(entry-g_records[i].initial_sl_price),old=PositionGetDouble(POSITION_TP);
      double size=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(size<=0)size=_Point;
      if(risk<=0 || MathAbs(sl-g_records[i].initial_sl_price)>size*.5)
        {if(g_records[i].fixed_tp_wait_reason!="SL_MISMATCH"){g_records[i].fixed_tp_wait_reason="SL_MISMATCH";Emit(g_records[i].setup,"FIXED_TP_REBASE_WAIT","MEASUREMENT","original SL mismatch; no stop overwritten");}continue;}
      double target=0;
      if(!W33RewardTarget(entry,g_records[i].initial_sl_price,d,InpRewardR,size,_Digits,target))
        {if(g_records[i].fixed_tp_wait_reason!="INVALID_REWARD_TARGET"){g_records[i].fixed_tp_wait_reason="INVALID_REWARD_TARGET";Emit(g_records[i].setup,"FIXED_TP_REBASE_WAIT","MEASUREMENT","invalid requested reward target; original SL unchanged");}continue;}
      if(MathAbs(old-target)<=size*.5)
        {
         if(g_records[i].fixed_tp_confirmed!=target)
           {g_records[i].fixed_tp_confirmed=target;g_records[i].setup.tp_price=old;g_records[i].setup.actual_rr=d*(old-entry)/risk;
            Emit(g_records[i].setup,"FIXED_RR_TP_CONFIRMED","OBSERVATION","broker TP observed at actual weighted fill +/- original risk * requested RR="+DoubleToString(InpRewardR,8)+", rounded away to tick");}
         continue;
        }
      double quote=d>0?tick.bid:tick.ask;
      MqlTradeRequest request;MqlTradeResult result;MqlTradeCheckResult check;ZeroMemory(request);ZeroMemory(result);ZeroMemory(check);
      request.position=ticket;request.symbol=_Symbol;request.magic=InpMagic;
      bool reached=W33RewardTargetReached(d,quote,target);
      if(reached)
        {
         request.action=TRADE_ACTION_DEAL;request.type=d>0?ORDER_TYPE_SELL:ORDER_TYPE_BUY;request.volume=PositionGetDouble(POSITION_VOLUME);
         request.price=quote;request.deviation=InpDeviationPoints;request.comment="W33_FIXED_RR_FILL_DRIFT";
         long filling=SymbolInfoInteger(_Symbol,SYMBOL_FILLING_MODE);
         request.type_filling=(filling&SYMBOL_FILLING_FOK)!=0?ORDER_FILLING_FOK:((filling&SYMBOL_FILLING_IOC)!=0?ORDER_FILLING_IOC:ORDER_FILLING_RETURN);
        }
      else {request.action=TRADE_ACTION_SLTP;request.sl=sl;request.tp=target;}
      g_records[i].fixed_tp_next_retry=TimeCurrent()+2;
      if(!OrderCheck(request,check))
        {if(g_records[i].fixed_tp_wait_reason!=check.comment){g_records[i].fixed_tp_wait_reason=check.comment;Emit(g_records[i].setup,"FIXED_TP_REBASE_WAIT","MEASUREMENT",check.comment);}continue;}
      if(reached){g_records[i].day_close_pending=true;g_records[i].day_close_prior_exit=g_records[i].exit_volume;g_records[i].day_close_reason="FIXED_RR_TP_FILL_DRIFT";}
      Emit(g_records[i].setup,reached?"FIXED_TP_MARKET_CLOSE_REQUEST":"FIXED_TP_REBASE_REQUEST","OBSERVATION","requested RR="+DoubleToString(InpRewardR,8)+" actual fill target="+DoubleToString(target,_Digits)+" previous broker TP="+DoubleToString(old,_Digits));
      bool sent=OrderSend(request,result);
      if(reached)
        {g_records[i].day_close_order=result.order;g_records[i].day_close_request_id=result.request_id;DayTradeRegisterClose(i,result.order);}
      if(!sent || (!AcceptedDeal(result.retcode) && result.retcode!=TRADE_RETCODE_NO_CHANGES))
        {if(reached)g_records[i].day_close_pending=false;Emit(g_records[i].setup,"FIXED_TP_REBASE_REJECTED","MEASUREMENT",result.comment);}
     }
  }
#endif
