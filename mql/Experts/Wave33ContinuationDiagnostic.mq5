#property strict
#property version "2.06"
#property description "Frozen fill continuation quote diagnostic; strictly after fill, original SL/strict24h; no orders."
#include "../Include/Wave33Visual/ContinuationPathTests.mqh"

input string InpRunTag="wave33_continuation_v206";
input string InpCohortFile="";
input double InpMaxHours=24.0;

CWave33ContinuationPath g_path;
bool g_ready=false;

bool ContinuationTagValid(const string value)
  {
   if(StringLen(value)<1 || StringLen(value)>60)return false;
   for(int i=0;i<StringLen(value);i++)
     {ushort c=StringGetCharacter(value,i);if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'))return false;}
   return true;
  }
bool ContinuationConfig()
  {
   int file=FileOpen(InpRunTag+"_config.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);if(file==INVALID_HANDLE)return false;
   FileWrite(file,"parameter","value");FileWrite(file,"ea_version","2.06");FileWrite(file,"symbol",_Symbol);FileWrite(file,"chart_tf",EnumToString((ENUM_TIMEFRAMES)_Period));
   FileWrite(file,"cohort_file",InpCohortFile);FileWrite(file,"resolved_run_tag",InpRunTag);FileWrite(file,"max_hours",InpMaxHours);FileWrite(file,"orders_sent",0);
   FileWrite(file,"tester",MQLInfoInteger(MQL_TESTER));FileWrite(file,"optimization",MQLInfoInteger(MQL_OPTIMIZATION));FileWrite(file,"tick_size",SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE));
   FileWrite(file,"point",_Point);FileWrite(file,"digits",_Digits);FileWrite(file,"terminal_build",TerminalInfoInteger(TERMINAL_BUILD));
   FileWrite(file,"activation_policy","first valid quote STRICTLY later than actual fill timestamp; all equal-ms quotes excluded/count logged; no assumed intra-ms order");
   FileWrite(file,"horizon_policy","originalSL first if observed at/before exact24h; MFE/hits only at/before deadline; first later quote recorded separately and excluded");
   FileWrite(file,"target_policy","descriptive CURRENT_TP,1,1.25,1.5,2,3,5R absolute levels; unbounded MFE; no optimization and no simulated orders");
   FileWrite(file,"giveback_policy","after currentTP firstcross, max running peakR minus later currentR; not wholeinterval max-min");
   FileWrite(file,"native_exit_probe","continues after path endpoint; first quote at/after source native exit timestamp; same-ms nativefillorder unresolved");
   FileWrite(file,"cost_policy","native money/charges retained as references only; no changed-exit swap/commission or monetary forecast");FileClose(file);return true;
  }
int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION) || _Symbol!="XAUUSD+" || _Period!=PERIOD_M1 ||
      !MathIsValidNumber(InpMaxHours) || MathAbs(InpMaxHours-24.0)>1e-12 || !ContinuationTagValid(InpRunTag) || InpCohortFile=="")
     {Print("INIT_CONTINUATION_PARAMETERS_FAILED");return INIT_PARAMETERS_INCORRECT;}
   if(W33RunContinuationPathTests()!=0){Print("INIT_CONTINUATION_TESTS_FAILED");return INIT_FAILED;}
   if(FileIsExist(InpRunTag+"_config.csv",FILE_COMMON)){Print("INIT_CONTINUATION_OUTPUT_EXISTS");return INIT_FAILED;}
   if(!g_path.Open(InpRunTag,InpCohortFile)){Print("INIT_CONTINUATION_COHORT_FAILED");return INIT_FAILED;}
   if(!ContinuationConfig()){g_path.Close();Print("INIT_CONTINUATION_CONFIG_FAILED");return INIT_FAILED;}
   g_ready=true;Print("CONTINUATION_DIAGNOSTIC_READY orders_sent=0");return INIT_SUCCEEDED;
  }
void OnTick()
  {if(!g_ready)return;MqlTick tick;if(SymbolInfoTick(_Symbol,tick))g_path.Tick(tick);}
void OnDeinit(const int reason)
  {g_path.Close();g_ready=false;Print("CONTINUATION_DIAGNOSTIC_CLOSED reason=",reason," orders_sent=0");}
