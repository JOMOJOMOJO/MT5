#ifndef W33_EMA_RUNNER_MQH
#define W33_EMA_RUNNER_MQH

// Included only by Wave33EmaRunner. PositionBusy permits one position per symbol.
int g_runner_index=-1,g_runner_file=INVALID_HANDLE,g_ema_count=0;
double g_ema[4];
datetime g_ema_bar=0;

void RunnerBar(const MqlRates &bar)
  {
   if(bar.time<=g_ema_bar || bar.time+60>TimeCurrent())return;
   for(int k=3;k>0;k--)g_ema[k]=g_ema[k-1];
   g_ema[0]=g_ema_count==0 ? bar.close : (2.0/21.0)*bar.close+(19.0/21.0)*g_ema[1];
   g_ema_count++;g_ema_bar=bar.time;
  }

double RunnerMultiple(const int i){return g_records[i].runner?5.0:1.0;}

bool RunnerOpen()
  {
   g_runner_file=FileOpen(g_tag+"_runner.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
   if(g_runner_file==INVALID_HANDLE)return false;
   FileWrite(g_runner_file,"event","ms","setup_id","position","ema_bar","ema20","lag3","runner","bid","ask",
             "initial_sl","trigger","lock","broker_sl","broker_tp","reason");
   return true;
  }

void RunnerLog(const int i,const string event,const string reason)
  {
   MqlTick tick={};SymbolInfoTick(_Symbol,tick);
   ulong ticket;bool owned=OwnedPosition(i,ticket);
   FileWrite(g_runner_file,event,tick.time_msc,g_records[i].setup.setup_id,g_records[i].position_id,
             (long)g_records[i].ema_bar,DoubleToString(g_records[i].ema_now,12),DoubleToString(g_records[i].ema_prior,12),
             (int)g_records[i].runner,tick.bid,tick.ask,g_records[i].initial_sl_price,g_records[i].runner_trigger,
             g_records[i].runner_stop,owned?PositionGetDouble(POSITION_SL):0,owned?PositionGetDouble(POSITION_TP):0,reason);
   FileFlush(g_runner_file);
  }

bool RunnerEligible(const int side,const int count,const double latest,const double lag3)
  {
   return InpShortRunner && side<0 && count>=4 && latest<lag3;
  }

#ifdef W33_EMA_SHORT_ONLY
bool RunnerEligibilityTests()
  {
   return RunnerEligible(-1,4,1,2) && !RunnerEligible(-1,3,1,2) &&
          !RunnerEligible(1,4,1,2) && !RunnerEligible(1,4,2,1) &&
          !RunnerEligible(-1,4,2,2) && !RunnerEligible(-1,4,2,1);
  }
#endif

bool RunnerPlan(const int i,W33Setup &s)
  {
   g_records[i].ema_bar=g_ema_bar;g_records[i].ema_now=g_ema[0];g_records[i].ema_prior=g_ema[3];
   g_records[i].runner=RunnerEligible(s.direction,g_ema_count,g_ema[0],g_ema[3]);
   if(!g_records[i].runner)return true;
   // The original 1R room test is already complete. Do not move the structural stop.
   if(!W33RewardTarget(s.entry_price,g_records[i].initial_sl_price,-1,5.0,
                       SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE),_Digits,s.tp_price))return false;
   s.intended_rr=5;s.actual_rr=(s.entry_price-s.tp_price)/(s.sl_price-s.entry_price);
   s.tp_adjustment_reason="SHORT_EMA20_DOWN_5R";
   return true;
  }

void RunnerConfirm(const int i,const double actual)
  {
   double previous=g_records[i].setup.sl_price;
   g_records[i].lock_confirmed=true;g_records[i].setup.sl_price=actual;
   RunnerLog(i,"LOCK_CONFIRMED","observed");
   DayTradeDrawSL(i,previous);
   if(g_effective_draw)
     {
      string label=g_prefix+W33Hash(g_records[i].setup.setup_id)+"_SL_label";
      ObjectSetString(0,label,OBJPROP_TEXT,"SL +"+DoubleToString(InpLockR,2)+"R 確認");
     }
  }

void RunnerProtect(const int i,const MqlTick &tick)
  {
   if(!g_records[i].runner || g_records[i].lock_confirmed)return;
   if(!g_records[i].lock_due && tick.ask>g_records[i].runner_trigger)return;
   if(!g_records[i].lock_due)
     {
      g_records[i].lock_due=true;
      RunnerLog(i,"ONE_R","Ask <= 1R");
     }
   if(tick.time_msc<g_records[i].runner_retry_ms)return;
   ulong ticket;if(!OwnedPosition(i,ticket) || !ScaleOutLedgerMatchesPosition(i))return;
   double sl=PositionGetDouble(POSITION_SL),tp=PositionGetDouble(POSITION_TP);
   double unit=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);
   double target=g_records[i].runner_stop;
   if(sl>0 && sl<=target+unit*0.1){RunnerConfirm(i,sl);return;}
   g_records[i].runner_retry_ms=tick.time_msc+1000;
   double distance=MathMax(SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL),
                           SymbolInfoInteger(_Symbol,SYMBOL_TRADE_FREEZE_LEVEL))*_Point;
   if(tp<=0 || target-tick.ask<=distance || tick.ask-tp<=distance)
     {RunnerLog(i,"LOCK_WAIT","stops/freeze or missing TP");return;}
   MqlTradeRequest req={};MqlTradeCheckResult check={};MqlTradeResult res={};
   req.action=TRADE_ACTION_SLTP;req.symbol=_Symbol;req.position=ticket;req.magic=InpMagic;
   req.sl=target;req.tp=tp;
   if(!OrderCheck(req,check))
     {RunnerLog(i,"LOCK_CHECK_FAILED",(string)check.retcode+" "+check.comment);return;}
   if(!OrderSend(req,res) || (res.retcode!=TRADE_RETCODE_DONE && res.retcode!=TRADE_RETCODE_NO_CHANGES && res.retcode!=TRADE_RETCODE_PLACED))
     {RunnerLog(i,"LOCK_REJECTED",(string)res.retcode+" "+res.comment);return;}
   if(OwnedPosition(i,ticket))
     {
      double actual=PositionGetDouble(POSITION_SL);
      if(actual>0 && actual<=target+unit*0.1 && MathAbs(PositionGetDouble(POSITION_TP)-tp)<unit*0.1)
        {RunnerConfirm(i,actual);return;}
     }
   RunnerLog(i,"LOCK_WAIT","awaiting broker observation");
  }

void RunnerTick()
  {
   int i=g_runner_index;
   if(i<0 || !TesterExecutionContext())return;
   MqlTick tick;if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0 || tick.ask<tick.bid)return;
   if(g_records[i].day_close_pending)DayTradeReconcile();
   if(tick.time_msc>=g_records[i].day_first_fill_msc+86400000)
     {ManageDayTradeTimeExits();return;}
   if(g_records[i].day_close_pending)return;
   if(g_records[i].fixed_tp_confirmed<=0)
     {
      ReconcileRewardRatio();
      if(g_records[i].fixed_tp_confirmed<=0)return;
     }
   if(!g_records[i].runner)return;
   if(g_records[i].runner_trigger<=0)
     {
      ulong ticket;if(!OwnedPosition(i,ticket))return;
      double entry=PositionGetDouble(POSITION_PRICE_OPEN),initial=g_records[i].initial_sl_price;
      double unit=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);
      if(!W33RewardTarget(entry,initial,-1,1.0,unit,_Digits,g_records[i].runner_trigger))return;
      // Round the amount locked down to the quote grid (towards entry).
      g_records[i].runner_stop=PriceRound(entry-InpLockR*(initial-entry),1);
      RunnerLog(i,"ARMED","confirmed 5R TP");
      if(g_effective_draw)
        {
         string base=g_prefix+W33Hash(g_records[i].setup.setup_id)+"_";
         string id=base+"runner1R";
         ObjectCreate(0,id,OBJ_TREND,0,TimeCurrent(),g_records[i].runner_trigger,TimeCurrent()+900,g_records[i].runner_trigger);
         ObjectSetInteger(0,id,OBJPROP_COLOR,clrGold);ObjectSetInteger(0,id,OBJPROP_STYLE,STYLE_DASH);
         ObjectSetInteger(0,id,OBJPROP_RAY_RIGHT,false);
         ObjectSetString(0,id,OBJPROP_TOOLTIP,"1R Ask → SL +"+DoubleToString(InpLockR,2)+"R");
         ObjectSetString(0,base+"entry_text",OBJPROP_TEXT,"売り EMA20↓ TP5R");
        }
     }
   RunnerProtect(i,tick);
  }
#endif
