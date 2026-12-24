#property strict
#property version "1.00"
#property description "Tester only. Observe exit quotes from frozen 1R fills without orders."

input string InpTag="";

struct Probe
  {
   int id,side,entry,fill,apex,target,best,probe_price,exit_move;
   long start,deadline,probe_time,exit_time,apex_time;
   string outcome;
  };

Probe cohort[];
int active[];
int next_row=0,completed=0,output=INVALID_HANDLE;

int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION) ||
      _Symbol!="XAUUSD+" || _Period!=PERIOD_M1 || _Digits!=2 || InpTag=="" ||
      FileIsExist(InpTag+"_quotes.csv",FILE_COMMON))
      return INIT_PARAMETERS_INCORRECT;
   int input_file=FileOpen(InpTag+"_winners.csv",FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(input_file==INVALID_HANDLE)return INIT_FAILED;
   string header=FileReadString(input_file);
   if(header!="pid;side;entry_ms;exit_ms;entry;tp;exit_price;apex;target;spread;units;risk;net")
      return INIT_FAILED;
   while(!FileIsEnding(input_file))
     {
      string fields[];
      string row=FileReadString(input_file);
      if(row=="")continue;
      if(StringSplit(row,';',fields)!=13)return INIT_FAILED;
      Probe p={};
      p.id=(int)StringToInteger(fields[0]);
      p.side=(int)StringToInteger(fields[1]);
      p.deadline=StringToInteger(fields[2])+86400000;
      p.start=StringToInteger(fields[3]);
      p.entry=(int)StringToInteger(fields[4]);
      p.fill=(int)StringToInteger(fields[6]);
      p.apex=(int)StringToInteger(fields[7]);
      p.target=(int)StringToInteger(fields[8]);
      p.best=p.side*(p.fill-p.entry);
      int i=ArraySize(cohort);
      if(MathAbs(p.side)!=1 || p.best<=0 || p.start>=p.deadline ||
         (i>0 && cohort[i-1].start>p.start))return INIT_FAILED;
      ArrayResize(cohort,i+1);
      cohort[i]=p;
     }
   FileClose(input_file);
   if(ArraySize(cohort)!=228)return INIT_FAILED;
   output=FileOpen(InpTag+"_quotes.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';');
   if(output==INVALID_HANDLE)return INIT_FAILED;
   FileWrite(output,"pid","probe_time","probe_price","kind","exit_time","exit_move",
             "best_points","apex_time","end_time","end_reason");
   FileFlush(output);
   Print("APEX_PROBE_READY winners=",ArraySize(cohort));
   return INIT_SUCCEEDED;
  }

bool UpdatePath(Probe &p,const MqlTick &tick)
  {
   int price=(int)MathRound((p.side>0 ? tick.bid : tick.ask)*100);
   int move=p.side*(price-p.entry);
   if(p.probe_time==0)
     {
      p.probe_time=tick.time_msc;
      p.probe_price=price;
     }
   bool timeout=tick.time_msc>=p.deadline;
   if(tick.time_msc<=p.deadline)
     {
      if(move>p.best)p.best=move;
      if(p.apex_time==0 && p.side*(price-p.apex)>=0)p.apex_time=tick.time_msc;
     }
   if(p.exit_time==0)
     {
      if(move<=0)p.outcome="BE";
      else if(p.side*(price-p.target)>=0)p.outcome="TARGET";
      else if(timeout)p.outcome="TIME";
      if(p.outcome!="")
        {
         p.exit_time=tick.time_msc;
         p.exit_move=move;
        }
     }
   // Continue after the hypothetical TP to measure uncapped MFE before the first return to entry.
   if(move>0 && !timeout)return false;
   FileWrite(output,p.id,p.probe_time,p.probe_price,p.outcome,p.exit_time,p.exit_move,
             p.best,p.apex_time,tick.time_msc,timeout?"TIME":"BE");
   FileFlush(output);
   completed++;
   return true;
  }

void OnTick()
  {
   if(ArraySize(active)==0 && (next_row>=ArraySize(cohort) ||
      (long)TimeCurrent()<cohort[next_row].start/1000))return;
   MqlTick tick;
   if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0 || tick.ask<tick.bid)return;
   while(next_row<ArraySize(cohort) && cohort[next_row].start<=tick.time_msc)
     {
      int count=ArraySize(active);
      ArrayResize(active,count+1);
      active[count]=next_row++;
     }
   for(int i=ArraySize(active)-1;i>=0;i--)
      if(UpdatePath(cohort[active[i]],tick))
        {
         int last=ArraySize(active)-1;
         active[i]=active[last];
         ArrayResize(active,last);
        }
  }

void OnDeinit(const int reason)
  {
   if(output!=INVALID_HANDLE)FileClose(output);
   Print("APEX_PROBE_CLOSED completed=",completed," reason=",reason);
  }
