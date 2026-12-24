#ifndef WAVE33_CURRENT_COST_OBSERVATION_MQH
#define WAVE33_CURRENT_COST_OBSERVATION_MQH

// Per resolved run tag only. No cross-run FILE_COMMON contract/lock and no
// entry veto. Currency conversion tick values may change during a normal run.
int g_cost_file=INVALID_HANDLE;
ulong g_cost_seq=0;
bool g_cost_drift=false;
string g_cost_initial="",g_cost_initial_hash="",g_cost_guard="";
string g_cost_guard_status="RUN_LOCAL_OBSERVATION_ONLY";
bool W33CostI(string &p,const string name,const ENUM_SYMBOL_INFO_INTEGER key)
  {long v=0;if(!SymbolInfoInteger(_Symbol,key,v))return false;p+=name+"="+(string)v+"|";return true;}
bool W33CostD(string &p,const string name,const ENUM_SYMBOL_INFO_DOUBLE key)
  {double v=0;if(!SymbolInfoDouble(_Symbol,key,v) || !MathIsValidNumber(v))return false;p+=name+"="+DoubleToString(v,16)+"|";return true;}
bool W33CostS(string &p,const string name,const ENUM_SYMBOL_INFO_STRING key)
  {string v="";if(!SymbolInfoString(_Symbol,key,v) || v=="")return false;p+=name+"="+v+"|";return true;}
bool W33CostPayload(string &p)
  {
   p="W33_CURRENT_COST_V205|symbol="+_Symbol+"|account_currency="+AccountInfoString(ACCOUNT_CURRENCY)+"|leverage="+(string)AccountInfoInteger(ACCOUNT_LEVERAGE)+"|";
   bool ok=true;
   ok=W33CostI(p,"swap_mode",SYMBOL_SWAP_MODE)&&ok;
   ok=W33CostI(p,"swap_rollover3days",SYMBOL_SWAP_ROLLOVER3DAYS)&&ok;
   ok=W33CostI(p,"calc_mode",SYMBOL_TRADE_CALC_MODE)&&ok;
   ok=W33CostI(p,"digits",SYMBOL_DIGITS)&&ok;
   ok=W33CostI(p,"stops_level",SYMBOL_TRADE_STOPS_LEVEL)&&ok;
   ok=W33CostI(p,"freeze_level",SYMBOL_TRADE_FREEZE_LEVEL)&&ok;
   ok=W33CostI(p,"filling_mode",SYMBOL_FILLING_MODE)&&ok;
   ok=W33CostD(p,"swap_long",SYMBOL_SWAP_LONG)&&ok;
   ok=W33CostD(p,"swap_short",SYMBOL_SWAP_SHORT)&&ok;
   ok=W33CostD(p,"swap_sunday",SYMBOL_SWAP_SUNDAY)&&ok;
   ok=W33CostD(p,"swap_monday",SYMBOL_SWAP_MONDAY)&&ok;
   ok=W33CostD(p,"swap_tuesday",SYMBOL_SWAP_TUESDAY)&&ok;
   ok=W33CostD(p,"swap_wednesday",SYMBOL_SWAP_WEDNESDAY)&&ok;
   ok=W33CostD(p,"swap_thursday",SYMBOL_SWAP_THURSDAY)&&ok;
   ok=W33CostD(p,"swap_friday",SYMBOL_SWAP_FRIDAY)&&ok;
   ok=W33CostD(p,"swap_saturday",SYMBOL_SWAP_SATURDAY)&&ok;
   ok=W33CostD(p,"point",SYMBOL_POINT)&&ok;
   ok=W33CostD(p,"tick_size",SYMBOL_TRADE_TICK_SIZE)&&ok;
   ok=W33CostD(p,"tick_value_profit",SYMBOL_TRADE_TICK_VALUE_PROFIT)&&ok;
   ok=W33CostD(p,"tick_value_loss",SYMBOL_TRADE_TICK_VALUE_LOSS)&&ok;
   ok=W33CostD(p,"contract_size",SYMBOL_TRADE_CONTRACT_SIZE)&&ok;
   ok=W33CostD(p,"volume_min",SYMBOL_VOLUME_MIN)&&ok;
   ok=W33CostD(p,"volume_step",SYMBOL_VOLUME_STEP)&&ok;
   ok=W33CostD(p,"volume_max",SYMBOL_VOLUME_MAX)&&ok;
   ok=W33CostS(p,"currency_base",SYMBOL_CURRENCY_BASE)&&ok;
   ok=W33CostS(p,"currency_profit",SYMBOL_CURRENCY_PROFIT)&&ok;
   ok=W33CostS(p,"currency_margin",SYMBOL_CURRENCY_MARGIN)&&ok;
   for(int d=0;d<7;d++)
     {
      datetime from=0,to=0;int n=0;
      for(int j=0;j<16;j++)
        {
         if(!SymbolInfoSessionTrade(_Symbol,(ENUM_DAY_OF_WEEK)d,j,from,to))break;
         // Session dates are ignored by MT5; retain normalized time and duration.
         p+="trade_session_"+(string)d+"_"+(string)j+"="+(string)((long)from%86400)+":"+(string)((long)to%86400)+":"+(string)((long)to-(long)from)+"|";n++;
        }
      p+="trade_session_count_"+(string)d+"="+(string)n+"|";
     }
   return ok;
  }

bool W33CostObserve(const string phase,const string setup_id="")
  {
   string current="";bool ok=W33CostPayload(current);
   bool changed=!ok || current!=g_cost_initial;
   bool first_change=changed && !g_cost_drift;
   g_cost_drift=g_cost_drift || changed;
   string status=!ok?"READ_INCOMPLETE":(changed?"CHANGED_FROM_INIT":"MATCH");
   if(g_cost_file!=INVALID_HANDLE)
     {
      FileWrite(g_cost_file,W33Time(TimeCurrent()),++g_cost_seq,phase,setup_id,W33Hash(current),g_cost_initial_hash,status,g_cost_drift,current);
      FileFlush(g_cost_file);
     }
   if(first_change)Print("CURRENT_COST_SPEC_CHANGED_OBSERVATION_ONLY phase=",phase," status=",status);
   return ok;
  }
bool W33CostOpen(const string tag,const string requested_prefix)
  {
   // requested_prefix is retained for adapter call compatibility; it is not
   // used as a shared guard key. The unique resolved tag owns this CSV.
   W33CostPayload(g_cost_initial);g_cost_initial_hash=W33Hash(g_cost_initial);
   if(tag=="" || FileIsExist(tag+"_cost_contract.csv",FILE_COMMON))return false;
   g_cost_file=FileOpen(tag+"_cost_contract.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
   if(g_cost_file==INVALID_HANDLE)return false;
   FileWrite(g_cost_file,"observed_at","sequence","phase","setup_id","fingerprint","initial_fingerprint","status","sticky_drift","payload");
   W33CostObserve("INIT");return true;
  }
void W33CostClose()
  {
   if(g_cost_file==INVALID_HANDLE)return;
   W33CostObserve("END");FileClose(g_cost_file);g_cost_file=INVALID_HANDLE;
  }
#endif
