#property strict
#property version "2.02"
#property description "Frozen347 paired quote-path diagnostic: full1R versus inside Wave1 endpoint; no orders."
#include "../Include/Wave33Visual/RewardRatioTests.mqh"
#include "../Include/Wave33Visual/FixedEntryWave1ObserverTests.mqh"

input string InpRunTag="wave33_w1_target_diag_v202";
input string InpCohortFile="";
input double InpMaxHoldHours=24.0;

CWave33FixedEntryWave1Observer g_rr1,g_w1;
bool g_ready=false;

bool ValidDiagnosticTag(const string value)
  {
   if(StringLen(value)<1 || StringLen(value)>64)return false;
   for(int i=0;i<StringLen(value);i++)
     {
      ushort c=StringGetCharacter(value,i);
      if(!((c>='a' && c<='z') || (c>='A' && c<='Z') || (c>='0' && c<='9') || c=='_' || c=='-'))return false;
     }
   return true;
  }
bool DiagnosticConfig()
  {
   int file=FileOpen(InpRunTag+"_config.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
   if(file==INVALID_HANDLE)return false;
   FileWrite(file,"parameter","value");FileWrite(file,"ea_version","2.02");
   FileWrite(file,"symbol",_Symbol);FileWrite(file,"chart_tf",EnumToString((ENUM_TIMEFRAMES)_Period));
   FileWrite(file,"cohort_file",InpCohortFile);FileWrite(file,"max_hold_hours",InpMaxHoldHours);
   FileWrite(file,"resolved_run_tag",InpRunTag);FileWrite(file,"orders_sent",0);
   FileWrite(file,"diagnostic_scope","QUOTE_PATH_ONLY_NO_NATIVE_BROKER_ORDER");
   FileWrite(file,"optimization",MQLInfoInteger(MQL_OPTIMIZATION));FileWrite(file,"tester",MQLInfoInteger(MQL_TESTER));
   FileWrite(file,"point",_Point);FileWrite(file,"tick_size",SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE));
   FileWrite(file,"digits",_Digits);FileWrite(file,"contract_size",SymbolInfoDouble(_Symbol,SYMBOL_TRADE_CONTRACT_SIZE));
   FileWrite(file,"account_currency",AccountInfoString(ACCOUNT_CURRENCY));
   FileWrite(file,"symbol_currency_profit",SymbolInfoString(_Symbol,SYMBOL_CURRENCY_PROFIT));
   FileWrite(file,"terminal_build",TerminalInfoInteger(TERMINAL_BUILD));
   FileWrite(file,"mode_rr1",W33FixedW1ModeName(0));FileWrite(file,"mode_w1",W33FixedW1ModeName(1));
   FileWrite(file,"target_policy","frozen known W1 endpoint with original extra10points,ORDER spread,1tick buffer | inside rounding");
   FileWrite(file,"cost_policy","historical-cost proxy | changed swap/fee and broker execution not guaranteed");
   FileWrite(file,"quote_policy","first observed valid quote at/after source fill | same millisecond execution order unknown");
   FileClose(file);return true;
  }
int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION) || _Symbol!="XAUUSD+" || _Period!=PERIOD_M1 ||
      !MathIsValidNumber(InpMaxHoldHours) || MathAbs(InpMaxHoldHours-24.0)>1e-12 ||
      !ValidDiagnosticTag(InpRunTag) || InpCohortFile=="")
     {Print("INIT_W1_DIAGNOSTIC_PARAMETERS_FAILED");return INIT_PARAMETERS_INCORRECT;}
   if(W33RunRewardRatioTests()!=0 || W33RunFixedEntryWave1Tests()!=0)
     {Print("INIT_W1_DIAGNOSTIC_TEST_FAILED");return INIT_FAILED;}
   if(FileIsExist(InpRunTag+"_config.csv",FILE_COMMON))
     {Print("INIT_W1_DIAGNOSTIC_EXISTING_OUTPUT_FAILED");return INIT_FAILED;}
   if(!g_rr1.Open(InpRunTag+"_rr1",InpCohortFile,0,true))
     {Print("INIT_W1_DIAGNOSTIC_RR1_OPEN_FAILED");return INIT_FAILED;}
   if(!g_w1.Open(InpRunTag+"_w1",InpCohortFile,1,true))
     {g_rr1.Close();Print("INIT_W1_DIAGNOSTIC_TARGET_OPEN_FAILED");return INIT_FAILED;}
   if(!DiagnosticConfig())
     {g_rr1.Close();g_w1.Close();Print("INIT_W1_DIAGNOSTIC_CONFIG_FAILED");return INIT_FAILED;}
   g_ready=true;Print("W1_DIAGNOSTIC_READY paired RR1/W1 fixed source; orders_sent=0");return INIT_SUCCEEDED;
  }
void OnTick()
  {
   if(!g_ready)return;
   MqlTick tick;if(!SymbolInfoTick(_Symbol,tick))return;
   g_rr1.Tick(tick);g_w1.Tick(tick);
  }
void OnDeinit(const int reason)
  {
   g_rr1.Close();g_w1.Close();g_ready=false;
   Print("W1_DIAGNOSTIC_CLOSED reason=",reason," orders_sent=0");
  }
