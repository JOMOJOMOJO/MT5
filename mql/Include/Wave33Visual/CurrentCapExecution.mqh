#ifndef WAVE33_CURRENT_CAP_EXECUTION_MQH
#define WAVE33_CURRENT_CAP_EXECUTION_MQH
#include "Wave1Cap.mqh"

// Sidecar evidence is separate from the shared ledger schema. No future cohort
// is read. Frozen target/source are written at order and reused after fills.
bool Wave1CapOpen()
  {
   g_cap_file=FileOpen(g_tag+"_wave1_cap.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
   if(g_cap_file==INVALID_HANDLE)return false;
   FileWrite(g_cap_file,"observed_at","setup_id","phase","enabled","direction","peak_at","peak_known_at","peak_price",
      "frozen","frozen_target","effective_buffer_points","order_spread_points","entry","original_sl","base_tp","selected_tp",
      "applied","fill_crossed","result","broker_tp","initial_risk_money","filled_volume","position_id","closed_volume");
   FileFlush(g_cap_file);return true;
  }
void Wave1CapClose(){if(g_cap_file!=INVALID_HANDLE){FileClose(g_cap_file);g_cap_file=INVALID_HANDLE;}}
void Wave1CapLog(const int i,const W33Setup &s,const string phase,const W33Wave1CapResult &r,const double base,const double broker=0)
  {
   if(g_cap_file==INVALID_HANDLE)return;
   bool frozen=i>=0 && i<ArraySize(g_records) && g_records[i].cap_frozen;
   datetime peak_at=frozen?g_records[i].cap_peak_time:s.wave1_peak_time;
   datetime peak_known=frozen?g_records[i].cap_peak_known_at:s.wave1_peak_known_at;
   double peak=frozen?g_records[i].cap_frozen_peak:s.wave1_peak_price;
   double target=frozen?g_records[i].cap_frozen_target:r.frozen_target;
   double buffer=frozen?g_records[i].cap_buffer_points:r.effective_buffer_points;
   double spread=frozen?g_records[i].cap_order_spread_points:s.spread_points;
   double sl=i>=0 && i<ArraySize(g_records)?g_records[i].initial_sl_price:s.sl_price;
   double money=i>=0 && i<ArraySize(g_records)?g_records[i].initial_risk_money:0;
   double volume=i>=0 && i<ArraySize(g_records)?g_records[i].filled_volume:0;
   ulong position=i>=0 && i<ArraySize(g_records)?g_records[i].position_id:0;
   double exited=i>=0 && i<ArraySize(g_records)?g_records[i].exit_volume:0;
   FileWrite(g_cap_file,W33Time(TimeCurrent()),s.setup_id,phase,EffectiveCapTPAtWave1(),s.direction,W33Time(peak_at),W33Time(peak_known),
      DoubleToString(peak,12),frozen,DoubleToString(target,12),DoubleToString(buffer,12),DoubleToString(spread,12),
      DoubleToString(s.entry_price,12),DoubleToString(sl,12),DoubleToString(base,12),DoubleToString(r.final_tp,12),
      r.applied,r.fill_crossed,r.reason,DoubleToString(broker,12),DoubleToString(money,12),DoubleToString(volume,8),position,DoubleToString(exited,8));
   FileFlush(g_cap_file);
  }
void Wave1CapFillObservation(const int i,const W33Setup &s)
  {
   double tick=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(tick<=0)tick=_Point;
   double base=0;
#ifdef W33_EMA_RUNNER
   bool valid=W33RewardTarget(s.entry_price,g_records[i].initial_sl_price,s.direction,RunnerMultiple(i),tick,_Digits,base);
#else
   bool valid=W33RewardTarget(s.entry_price,g_records[i].initial_sl_price,s.direction,EffectiveRewardR(),tick,_Digits,base);
#endif
   W33Wave1CapResult r=W33SelectFrozenWave1Cap(EffectiveCapTPAtWave1(),s.direction,s.entry_price,base,g_records[i].cap_frozen_target,tick);
   if(!valid){r.valid=false;r.reason="W1_CAP_FILL_INVALID_BASE_TARGET";}
   if(EffectiveCapTPAtWave1() && !g_records[i].cap_frozen){r.valid=false;r.reason="W1_CAP_FILL_MISSING_ORDER_FREEZE";}
   // Observe every DEAL_IN even if the position exits before the next OnTick.
   // This does not claim a broker TP confirmation or submit a trade request.
   Wave1CapLog(i,s,EffectiveCapTPAtWave1()?"FILL_SNAPSHOT":"FILL_OFF",r,base);
  }

bool Wave1CapPlan(W33Setup &s,string &reason)
  {
   if(!EffectiveCapTPAtWave1())return true;
   double tick=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(tick<=0)tick=_Point;
   W33Wave1CapResult geometry=W33FreezeWave1Cap(s.direction,s.entry_price,s.wave1_peak_fixed,s.wave1_peak_price,
      _Point,tick,_Digits,s.spread_points,InpTPWave1BufferPoints);
   if(s.wave1_peak_known_at<=0 || s.wave1_peak_known_at>TimeCurrent())
     {geometry.valid=false;geometry.reason="W1_CAP_PEAK_NOT_YET_KNOWN";}
   if(!geometry.valid){reason=geometry.reason;Wave1CapLog(-1,s,"PLAN_REJECT",geometry,s.tp_rr_price);return false;}
   W33Wave1CapResult r=W33SelectFrozenWave1Cap(true,s.direction,s.entry_price,s.tp_rr_price,geometry.frozen_target,tick);
   r.minimum_buffer_points=geometry.minimum_buffer_points;r.effective_buffer_points=geometry.effective_buffer_points;
   s.tp_wave1_target_price=geometry.frozen_target;s.tp_wave1_buffer_points=geometry.effective_buffer_points;
   s.tp_price=r.final_tp;s.tp_adjustment_reason=r.reason;
   Wave1CapLog(-1,s,"PLAN",r,s.tp_rr_price);
   if(!r.valid){reason=r.reason;return false;}return true;
  }
bool FreezeOrderWave1Cap(const int i,W33Setup &s,string &reason)
  {
   if(!EffectiveCapTPAtWave1())
     {W33Wave1CapResult off=W33SelectFrozenWave1Cap(false,s.direction,s.entry_price,s.tp_rr_price,0,0);
      Wave1CapLog(i,s,"ORDER_OFF",off,s.tp_rr_price);return true;}
   double tick=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(tick<=0)tick=_Point;
   W33Wave1CapResult geometry=W33FreezeWave1Cap(s.direction,s.entry_price,s.wave1_peak_fixed,s.wave1_peak_price,
      _Point,tick,_Digits,s.spread_points,InpTPWave1BufferPoints);
   if(s.wave1_peak_known_at<=0 || s.wave1_peak_known_at>TimeCurrent())
     {geometry.valid=false;geometry.reason="W1_CAP_PEAK_NOT_YET_KNOWN";}
   if(!geometry.valid){reason=geometry.reason;Wave1CapLog(i,s,"ORDER_REJECT",geometry,s.tp_rr_price);return false;}
   // This path is called immediately before the original sizing/OrderCheck.
   // Refuse accidental re-anchoring if a future adapter retries this record.
   if(g_records[i].cap_frozen && (g_records[i].cap_frozen_target!=geometry.frozen_target ||
      g_records[i].cap_peak_time!=s.wave1_peak_time || g_records[i].cap_peak_known_at!=s.wave1_peak_known_at))
     {reason="W1_CAP_REFREEZE_REJECTED";geometry.reason=reason;Wave1CapLog(i,s,"ORDER_REJECT",geometry,s.tp_rr_price);return false;}
   if(!g_records[i].cap_frozen)
     {
      g_records[i].cap_frozen=true;g_records[i].cap_frozen_target=geometry.frozen_target;
      g_records[i].cap_buffer_points=geometry.effective_buffer_points;g_records[i].cap_order_spread_points=s.spread_points;
      g_records[i].cap_frozen_peak=s.wave1_peak_price;g_records[i].cap_peak_time=s.wave1_peak_time;
      g_records[i].cap_peak_known_at=s.wave1_peak_known_at;
     }
   W33Wave1CapResult r=W33SelectFrozenWave1Cap(true,s.direction,s.entry_price,s.tp_rr_price,g_records[i].cap_frozen_target,tick);
   r.effective_buffer_points=g_records[i].cap_buffer_points;
   s.tp_wave1_target_price=g_records[i].cap_frozen_target;s.tp_wave1_buffer_points=g_records[i].cap_buffer_points;
   s.tp_price=r.final_tp;s.tp_adjustment_reason=r.reason;
   Wave1CapLog(i,s,"ORDER_FREEZE",r,s.tp_rr_price);
   if(!r.valid || r.fill_crossed){reason=r.reason;return false;}return true;
  }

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
// The fixed-1R policy tests the refreshed quote even when the signal passed.
// Legacy comparison runs retain their signal-time-only room check.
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
   if(!W33RewardTarget(s.entry_price,s.sl_price,s.direction,EffectiveRewardR(),size,_Digits,s.tp_price))
     {reason="INVALID_REWARD_TARGET";return false;}
   s.tp_rr_price=s.tp_price;
   if(!FreezeOrderWave1Cap(i,s,reason))return false;
   if(s.direction*(s.tp_price-exit_quote)<distance){reason="FIXED_TP_BROKER_DISTANCE";return false;}
   s.risk_points=risk/_Point;s.intended_rr=EffectiveRewardR();s.actual_rr=s.direction*(s.tp_price-s.entry_price)/risk;
   if(InpFixedOneRWithWave1Room && !W33CheckFixedOneRRoom(s,s.tp_rr_price,TimeCurrent(),reason))return false;
   s.tp_extended_to_wave1=false;if(!EffectiveCapTPAtWave1())s.tp_adjustment_reason="FULL_FIXED_RR_ORIGINAL_SL";return true;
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
void ReconcileRewardRatio(const int first=0,const int limit=-1)
  {
   if(!InpEnableTesterOrders || !TesterExecutionContext())return;
   MqlTick tick;if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0 || tick.ask<tick.bid)return;
   int end=limit<0 ? ArraySize(g_records) : limit;
   for(int i=first;i<end;i++)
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
#ifdef W33_EMA_RUNNER
      if(!W33RewardTarget(entry,g_records[i].initial_sl_price,d,RunnerMultiple(i),size,_Digits,target))
#else
      if(!W33RewardTarget(entry,g_records[i].initial_sl_price,d,EffectiveRewardR(),size,_Digits,target))
#endif
        {if(g_records[i].fixed_tp_wait_reason!="INVALID_REWARD_TARGET"){g_records[i].fixed_tp_wait_reason="INVALID_REWARD_TARGET";Emit(g_records[i].setup,"FIXED_TP_REBASE_WAIT","MEASUREMENT","invalid requested reward target; original SL unchanged");}continue;}

      double base_target=target;
#ifdef W33_EMA_RUNNER
      if(!g_records[i].runner)g_records[i].setup.tp_rr_price=base_target;
#else
      if(InpFixedOneRWithWave1Room)g_records[i].setup.tp_rr_price=base_target;
#endif
      W33Wave1CapResult cap=W33SelectFrozenWave1Cap(EffectiveCapTPAtWave1(),d,entry,base_target,g_records[i].cap_frozen_target,size);
      if(EffectiveCapTPAtWave1() && (!g_records[i].cap_frozen || !cap.valid))
        {
         string cap_reason=!g_records[i].cap_frozen?"W1_CAP_MISSING_ORDER_FREEZE":cap.reason;
         if(g_records[i].fixed_tp_wait_reason!=cap_reason)
           {g_records[i].fixed_tp_wait_reason=cap_reason;Emit(g_records[i].setup,"W1_CAP_RECONCILE_WAIT","MEASUREMENT",cap_reason+"; no base-RR fallback or SL change");
            Wave1CapLog(i,g_records[i].setup,"FILL_TARGET_INVALID",cap,base_target,old);}
         continue;
        }
      target=cap.final_tp;
      if(EffectiveCapTPAtWave1())
        {
         W33Setup measured=g_records[i].setup;measured.entry_price=entry;measured.tp_rr_price=base_target;
         measured.tp_wave1_target_price=g_records[i].cap_frozen_target;measured.tp_wave1_buffer_points=g_records[i].cap_buffer_points;
         measured.tp_adjustment_reason=cap.reason;
         g_records[i].setup=measured;
         if(g_records[i].cap_last_logged_target!=target || g_records[i].cap_last_logged_crossed!=cap.fill_crossed)
           {
            g_records[i].cap_last_logged_target=target;g_records[i].cap_last_logged_crossed=cap.fill_crossed;
            Wave1CapLog(i,measured,"FILL_TARGET",cap,base_target,old);
            Emit(g_records[i].setup,"W1_CAP_FILL_TARGET","OBSERVATION",cap.reason+" frozen="+DoubleToString(g_records[i].cap_frozen_target,_Digits)+" baseRequestedRR="+DoubleToString(base_target,_Digits)+"; executable quote controls any market close");
           }
        }

      if(MathAbs(old-target)<=size*.5 && !(EffectiveCapTPAtWave1() && W33RewardTargetReached(d,d>0?tick.bid:tick.ask,target)))
        {
         if(g_records[i].fixed_tp_confirmed!=target)
           {g_records[i].fixed_tp_confirmed=target;g_records[i].setup.tp_price=old;g_records[i].setup.actual_rr=d*(old-entry)/risk;
#ifdef W33_EMA_RUNNER
            Emit(g_records[i].setup,"FIXED_RR_TP_CONFIRMED","OBSERVATION",EffectiveCapTPAtWave1()?"broker TP confirmed at cap(actual-fill requestedRR,immutable knownW1); originalSL unchanged":"broker TP observed at actual weighted fill +/- original risk * requested RR="+DoubleToString(RunnerMultiple(i),8)+", rounded away to tick");
#else
            Emit(g_records[i].setup,"FIXED_RR_TP_CONFIRMED","OBSERVATION",EffectiveCapTPAtWave1()?"broker TP confirmed at cap(actual-fill requestedRR,immutable knownW1); originalSL unchanged":"broker TP observed at actual weighted fill +/- original risk * requested RR="+DoubleToString(EffectiveRewardR(),8)+", rounded away to tick");
#endif
            if(EffectiveCapTPAtWave1())Wave1CapLog(i,g_records[i].setup,"CONFIRMED",cap,base_target,old);}
         continue;
        }
      double quote=d>0?tick.bid:tick.ask;
      MqlTradeRequest request;MqlTradeResult result;MqlTradeCheckResult check;ZeroMemory(request);ZeroMemory(result);ZeroMemory(check);
      request.position=ticket;request.symbol=_Symbol;request.magic=InpMagic;
      bool reached=W33RewardTargetReached(d,quote,target);
      if(reached)
        {
         request.action=TRADE_ACTION_DEAL;request.type=d>0?ORDER_TYPE_SELL:ORDER_TYPE_BUY;request.volume=PositionGetDouble(POSITION_VOLUME);
         request.price=quote;request.deviation=InpDeviationPoints;request.comment=EffectiveCapTPAtWave1()?"W33_W1_CAP_FILL_DRIFT":"W33_FIXED_RR_FILL_DRIFT";
         long filling=SymbolInfoInteger(_Symbol,SYMBOL_FILLING_MODE);
         request.type_filling=(filling&SYMBOL_FILLING_FOK)!=0?ORDER_FILLING_FOK:((filling&SYMBOL_FILLING_IOC)!=0?ORDER_FILLING_IOC:ORDER_FILLING_RETURN);
        }
      else {request.action=TRADE_ACTION_SLTP;request.sl=sl;request.tp=target;}
      g_records[i].fixed_tp_next_retry=TimeCurrent()+2;
      if(!OrderCheck(request,check))
        {if(g_records[i].fixed_tp_wait_reason!=check.comment){g_records[i].fixed_tp_wait_reason=check.comment;Emit(g_records[i].setup,"FIXED_TP_REBASE_WAIT","MEASUREMENT",check.comment);}continue;}
      if(reached){g_records[i].day_close_pending=true;g_records[i].day_close_prior_exit=g_records[i].exit_volume;g_records[i].day_close_reason=EffectiveCapTPAtWave1()?"W1_CAP_TP_FILL_DRIFT":"FIXED_RR_TP_FILL_DRIFT";}
#ifdef W33_EMA_RUNNER
      Emit(g_records[i].setup,reached?"FIXED_TP_MARKET_CLOSE_REQUEST":"FIXED_TP_REBASE_REQUEST","OBSERVATION","requested RR="+DoubleToString(RunnerMultiple(i),8)+" actual fill target="+DoubleToString(target,_Digits)+" previous broker TP="+DoubleToString(old,_Digits));
#else
      Emit(g_records[i].setup,reached?"FIXED_TP_MARKET_CLOSE_REQUEST":"FIXED_TP_REBASE_REQUEST","OBSERVATION","requested RR="+DoubleToString(EffectiveRewardR(),8)+" actual fill target="+DoubleToString(target,_Digits)+" previous broker TP="+DoubleToString(old,_Digits));
#endif
      if(EffectiveCapTPAtWave1())Wave1CapLog(i,g_records[i].setup,reached?"CLOSE_REQUEST":"MODIFY_REQUEST",cap,base_target,old);
      bool sent=OrderSend(request,result);
      if(reached)
        {g_records[i].day_close_order=result.order;g_records[i].day_close_request_id=result.request_id;DayTradeRegisterClose(i,result.order);}
      if(!sent || (!AcceptedDeal(result.retcode) && result.retcode!=TRADE_RETCODE_NO_CHANGES))
        {if(reached)g_records[i].day_close_pending=false;Emit(g_records[i].setup,"FIXED_TP_REBASE_REJECTED","MEASUREMENT",result.comment);}
     }
  }
#endif
