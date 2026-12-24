#ifndef WAVE33_PROTECTED_RUNNER_EXECUTION_MQH
#define WAVE33_PROTECTED_RUNNER_EXECUTION_MQH
int g_protected_file=INVALID_HANDLE;
ulong g_protected_sequence=0;
MqlTick g_protected_last_tick;
int g_protected_test_end_deals=0;

bool ProtectedRunnerTesterEndDeal(const ulong deal)
  {
   string text=HistoryDealGetString(deal,DEAL_COMMENT);ulong order=(ulong)HistoryDealGetInteger(deal,DEAL_ORDER);
   text+=" "+HistoryOrderGetString(order,ORDER_COMMENT);StringToLower(text);
   return StringFind(text,"end of test")>=0 || StringFind(text,"test end")>=0 || StringFind(text,"tester stop")>=0;
  }
void ProtectedRunnerLog(const int i,const string event,const string reason,const MqlTick &tick,
   const ulong request_id=0,const double requested_sl=0)
  {
   if(g_protected_file==INVALID_HANDLE || i<0 || i>=ArraySize(g_records))return;
   ulong ticket=0;double broker_sl=0,broker_tp=0,volume=0;
   if(OwnedPosition(i,ticket)){broker_sl=PositionGetDouble(POSITION_SL);broker_tp=PositionGetDouble(POSITION_TP);volume=PositionGetDouble(POSITION_VOLUME);}
   W33Execution r=g_records[i];W33ProtectedRunnerState p=r.protected_runner;
   double tick_size=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(tick_size<=0)tick_size=_Point;
   W33ProtectedRunnerSLPlan plan=W33ProtectedStopPlan(p,broker_sl,tick.bid,tick.ask,_Point,tick_size,_Digits,
      SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL),SymbolInfoInteger(_Symbol,SYMBOL_TRADE_FREEZE_LEVEL));
   FileWrite(g_protected_file,W33Time(TimeCurrent()),tick.time_msc,(long)g_tick_order,(long)++g_protected_sequence,
      ScaleCSV(r.setup.setup_id),ScaleCSV(event),ScaleCSV(reason),r.setup.direction,(long)r.position_id,
      DoubleToString(p.initialized?p.entry:r.setup.entry_price,12),DoubleToString(r.initial_sl_price,12),DoubleToString(p.risk_price,12),
      DoubleToString(p.trigger_price,12),DoubleToString(p.trigger_r,12),p.armed,DoubleToString(p.peak_r,12),p.stage,
      DoubleToString(p.desired_sl_r,12),DoubleToString(plan.valid?plan.target_sl:0,12),DoubleToString(broker_sl,12),DoubleToString(broker_tp,12),
      DoubleToString(volume,8),DoubleToString(tick.bid,12),DoubleToString(tick.ask,12),r.day_sl_pending,r.day_close_pending,
      (long)r.day_close_order,(long)request_id,DoubleToString(r.initial_risk_money,12),DoubleToString(r.net_cash,12),r.day_first_fill_msc,
      r.day_first_fill_msc>0?r.day_first_fill_msc+86400000:0,(long)InpEntryCutoff*1000,DoubleToString(tick_size,12),
      SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL),SymbolInfoInteger(_Symbol,SYMBOL_TRADE_FREEZE_LEVEL),
      DoubleToString(requested_sl,12),DoubleToString(p.observed_sl,12),r.protected_test_end_deal);FileFlush(g_protected_file);
  }
bool ProtectedRunnerOpen()
  {
   if(FileIsExist(g_tag+"_protected_runner.csv",FILE_COMMON) || FileIsExist(g_tag+"_protected_runner_end.csv",FILE_COMMON))return false;
   g_protected_file=FileOpen(g_tag+"_protected_runner.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
   if(g_protected_file==INVALID_HANDLE)return false;
   FileWrite(g_protected_file,"observed_at","time_msc","tick_order","sequence","setup_id","event","reason","direction","position_id",
      "entry","original_sl","risk_price","frozen_trigger","trigger_r","armed","peak_r","stage","desired_sl_r","desired_sl","broker_sl","broker_tp","volume",
      "bid","ask","sl_pending","close_pending","close_order","request_id","initial_risk_money","net_cash","first_fill_msc","deadline_msc","cutoff_msc",
      "tick_size","stops_points","freeze_points","requested_sl","confirmed_sl","forced_test_end_deal");
   FileFlush(g_protected_file);return true;
  }
bool ProtectedRunnerRequestClose(const int i,const string reason,const bool require_crossed_floor)
  {
   if(!InpProtectAndRun || !InpEnableTesterOrders || !TesterExecutionContext())return false;
   ulong ticket;if(!OwnedPosition(i,ticket) || !ScaleOutEntrySettled(i) || !ScaleOutLedgerMatchesPosition(i))return false;
   if(g_records[i].day_close_pending || g_records[i].opposite.request_pending || g_records[i].scale.request_pending || TimeCurrent()<g_records[i].protected_next_close_retry)return false;
   MqlTick tick;if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0 || tick.ask<tick.bid)return false;
   if(require_crossed_floor)
     {
      double size=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(size<=0)size=_Point;
      W33ProtectedRunnerSLPlan fresh=W33ProtectedStopPlan(g_records[i].protected_runner,PositionGetDouble(POSITION_SL),tick.bid,tick.ask,_Point,size,_Digits,
         SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL),SymbolInfoInteger(_Symbol,SYMBOL_TRADE_FREEZE_LEVEL));
      if(!fresh.valid || !fresh.floor_crossed)return false;
     }
   MqlTradeRequest request;MqlTradeResult result;MqlTradeCheckResult check;ZeroMemory(request);ZeroMemory(result);ZeroMemory(check);
   request.action=TRADE_ACTION_DEAL;request.position=ticket;request.symbol=_Symbol;request.magic=InpMagic;
   request.type=g_records[i].setup.direction>0?ORDER_TYPE_SELL:ORDER_TYPE_BUY;request.volume=PositionGetDouble(POSITION_VOLUME);
   request.price=g_records[i].setup.direction>0?tick.bid:tick.ask;request.deviation=InpDeviationPoints;
   request.comment=require_crossed_floor?"W33_RUN_FLOOR":"W33_RUN_INIT";
   long fill=SymbolInfoInteger(_Symbol,SYMBOL_FILLING_MODE);
   request.type_filling=(fill&SYMBOL_FILLING_FOK)!=0?ORDER_FILLING_FOK:((fill&SYMBOL_FILLING_IOC)!=0?ORDER_FILLING_IOC:ORDER_FILLING_RETURN);
   g_records[i].protected_next_close_retry=TimeCurrent()+2;
   if(!OrderCheck(request,check)){ProtectedRunnerLog(i,"FLOOR_CLOSE_REJECTED","check "+check.comment,tick);return false;}
   g_records[i].day_close_pending=true;g_records[i].day_close_prior_exit=g_records[i].exit_volume;g_records[i].day_close_reason=reason;
   ProtectedRunnerLog(i,"FLOOR_CLOSE_REQUEST",reason+"; requested at fresh quote, not desired floor",tick);
   bool sent=OrderSend(request,result);g_records[i].day_close_order=result.order;g_records[i].day_close_request_id=result.request_id;DayTradeRegisterClose(i,result.order);
   if(!sent || !AcceptedDeal(result.retcode))
     {g_records[i].day_close_pending=false;ProtectedRunnerLog(i,"FLOOR_CLOSE_REJECTED","send "+(string)result.retcode+" "+result.comment,tick,result.request_id);return false;}
   ProtectedRunnerLog(i,"FLOOR_CLOSE_ACCEPTED","await unique native deals; not a fill confirmation",tick,result.request_id);return true;
  }
bool ProtectedRunnerEnsure(const int i,const MqlTick &tick)
  {
   if(!InpProtectAndRun)return false;
   if(g_records[i].protected_runner.initialized)return true;
   ulong ticket;if(!OwnedPosition(i,ticket) || !ScaleOutEntrySettled(i) || !ScaleOutLedgerMatchesPosition(i) || !DayTradeEnsureState(i))return false;
   double entry=PositionGetDouble(POSITION_PRICE_OPEN),base=0,size=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(size<=0)size=_Point;
   bool calculated=W33RewardTarget(entry,g_records[i].initial_sl_price,g_records[i].setup.direction,InpRewardR,size,_Digits,base);
   W33Wave1CapResult cap=W33SelectFrozenWave1Cap(InpCapTPAtWave1,g_records[i].setup.direction,entry,base,g_records[i].cap_frozen_target,size);
   if(!calculated || !g_records[i].cap_frozen || !cap.valid || cap.fill_crossed ||
      !W33ProtectedInit(g_records[i].protected_runner,g_records[i].setup.direction,g_records[i].day_first_fill_msc,entry,g_records[i].initial_sl_price,cap.final_tp))
     {
      ProtectedRunnerLog(i,"RUNNER_INIT_INVALID","actual fill target invalid/crossed; no invented profitable trigger",tick);
      ProtectedRunnerRequestClose(i,"PROTECTED_RUNNER_INIT_INVALID",false);return false;
     }
   g_records[i].fixed_tp_confirmed=0;g_records[i].setup.tp_price=cap.final_tp;
   ProtectedRunnerLog(i,"RUNNER_FROZEN","actual settled weighted entry; immutable originalSL and order-known W1 cap; brokerTP remains zero",tick);return true;
  }
void ManageProtectedRunners()
  {
   if(!InpProtectAndRun || !InpEnableTesterOrders || !TesterExecutionContext())return;
   MqlTick tick;if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0 || tick.ask<tick.bid)return;
   for(int i=0;i<ArraySize(g_records);i++)
     {
      ulong ticket;if(!OwnedPosition(i,ticket))continue;
      if(g_records[i].day_first_fill_msc>0 && tick.time_msc>=g_records[i].day_first_fill_msc+86400000)continue; // Time exit has priority.
      if(!ProtectedRunnerEnsure(i,tick))continue;
      if(g_records[i].day_close_pending || g_records[i].opposite.request_pending || g_records[i].scale.request_pending)continue;
      bool old_armed=g_records[i].protected_runner.armed;
      bool changed=W33ProtectedObserve(g_records[i].protected_runner,tick.time_msc,tick.bid,tick.ask);
      if(changed)
        {
         g_records[i].day.stage_reached=g_records[i].protected_runner.stage;g_records[i].day.desired_sl_r=g_records[i].protected_runner.desired_sl_r;
         g_records[i].day.max_favorable_r=g_records[i].protected_runner.peak_r;
         ProtectedRunnerLog(i,!old_armed?"ARM":"STAGE","virtual target observed on executable side; desired floor is not confirmed protection",tick);
        }
      if(!PositionSelectByTicket(ticket))continue;
      double actual=PositionGetDouble(POSITION_SL),tp=PositionGetDouble(POSITION_TP),size=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);if(size<=0)size=_Point;
      if(MathAbs(actual-g_records[i].protected_runner.observed_sl)>size*1e-8)
        {g_records[i].protected_runner.observed_sl=actual;ProtectedRunnerLog(i,"SL_CONFIRMED","actual broker position SL observed; never inferred from request acceptance",tick);}
      W33ProtectedRunnerSLPlan plan=W33ProtectedStopPlan(g_records[i].protected_runner,actual,tick.bid,tick.ask,_Point,size,_Digits,
         SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL),SymbolInfoInteger(_Symbol,SYMBOL_TRADE_FREEZE_LEVEL));
      if(!plan.valid)continue;
      if(plan.floor_crossed){ProtectedRunnerRequestClose(i,"PROTECTED_RUNNER_FLOOR_CROSS",true);continue;}
      if(plan.already_protected || !plan.can_modify || g_records[i].day_sl_pending || TimeCurrent()<g_records[i].day_next_retry)continue;
      MqlTradeRequest request;MqlTradeResult result;MqlTradeCheckResult check;ZeroMemory(request);ZeroMemory(result);ZeroMemory(check);
      request.action=TRADE_ACTION_SLTP;request.position=ticket;request.symbol=_Symbol;request.magic=InpMagic;request.sl=plan.target_sl;request.tp=0;
      g_records[i].day_next_retry=TimeCurrent()+2;
      if(!OrderCheck(request,check)){ProtectedRunnerLog(i,"SL_REJECTED","check "+check.comment,tick,0,request.sl);continue;}
      g_records[i].day_sl_target=plan.target_sl;g_records[i].day_sl_pending=true;g_records[i].day_sl_sent_at=TimeCurrent();
      ProtectedRunnerLog(i,"SL_REQUEST","native confirmation required; current brokerTP="+DoubleToString(tp,_Digits),tick,0,request.sl);
      bool sent=OrderSend(request,result);g_records[i].day_sl_request_id=result.request_id;
      if(!sent || (result.retcode!=TRADE_RETCODE_DONE && result.retcode!=TRADE_RETCODE_PLACED && result.retcode!=TRADE_RETCODE_NO_CHANGES))
        {g_records[i].day_sl_pending=false;ProtectedRunnerLog(i,"SL_REJECTED","send "+(string)result.retcode+" "+result.comment,tick,result.request_id,request.sl);}
      else ProtectedRunnerLog(i,"SL_ACCEPTED","request accepted, protection still unconfirmed",tick,result.request_id,request.sl);
     }
  }
void ProtectedRunnerAfterDeal(const int i,const ENUM_DEAL_ENTRY entry,const ulong deal)
  {
   MqlTick tick;ZeroMemory(tick);SymbolInfoTick(_Symbol,tick);
   if(entry==DEAL_ENTRY_OUT || entry==DEAL_ENTRY_OUT_BY)
     {
      if(ProtectedRunnerTesterEndDeal(deal)){g_records[i].protected_test_end_deal=true;g_protected_test_end_deals++;}
      ProtectedRunnerLog(i,g_records[i].protected_test_end_deal?"TESTER_FORCED_EXIT_CENSORED":(g_records[i].exit_volume>=g_records[i].filled_volume-HalfExecutionTolerance(i)?"EXIT":"PARTIAL_EXECUTION"),
         "unique actual deal="+(string)deal+"; all costs remain native",tick);
     }
   else if(entry==DEAL_ENTRY_IN)ProtectedRunnerLog(i,"FILL","native fill; target frozen only after entry order settles",tick);
  }
void ProtectedRunnerEnd(const int reason)
  {
   if(g_protected_file==INVALID_HANDLE)return;
   int open=0,unsettled=0,pending_sl=0,pending_close=0,censored=0;double volume=0;
   for(int i=0;i<ArraySize(g_records);i++)
     {
      ulong ticket=0;bool owned=OwnedPosition(i,ticket);
      if(owned){open++;volume+=PositionGetDouble(POSITION_VOLUME);}
      bool entry_unsettled=g_records[i].entry_order_ticket>0 && OrderSelect(g_records[i].entry_order_ticket);
      if(entry_unsettled)unsettled++;
      if(g_records[i].day_sl_pending)pending_sl++;if(g_records[i].day_close_pending)pending_close++;
      bool unresolved=g_records[i].filled_volume-g_records[i].exit_volume>HalfExecutionTolerance(i);
      if(owned || entry_unsettled || unresolved || g_records[i].protected_test_end_deal)
        {censored++;ProtectedRunnerLog(i,g_records[i].protected_test_end_deal?"END_TESTER_FORCED_CLOSE_CENSORED":"END_UNFINISHED_CENSORED","EA stopped; never classify as ordinary completed exit",g_protected_last_tick);}
     }
   int file=FileOpen(g_tag+"_protected_runner_end.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
   if(file!=INVALID_HANDLE)
     {
      FileWrite(file,"observed_at","last_tick_msc","cutoff_msc","enabled","record_count","owned_open_positions","owned_open_volume","unsettled_entry_records","pending_sl_records","pending_close_records","tester_forced_exit_deals","end_reason","censored_records","scope");
      FileWrite(file,W33Time(TimeCurrent()),g_protected_last_tick.time_msc,(long)InpEntryCutoff*1000,InpProtectAndRun,ArraySize(g_records),open,DoubleToString(volume,8),unsettled,pending_sl,pending_close,g_protected_test_end_deals,reason,censored,
         ScaleCSV("NATIVE_END_SNAPSHOT; forced-end cash retained separately, not ordinary strategy profit"));FileClose(file);
     }
   Print("PROTECTED_RUNNER_END enabled=",InpProtectAndRun," open_positions=",open," forced_exit_deals=",g_protected_test_end_deals," censored_records=",censored," last_tick_msc=",g_protected_last_tick.time_msc);
   FileClose(g_protected_file);g_protected_file=INVALID_HANDLE;
  }
#endif
