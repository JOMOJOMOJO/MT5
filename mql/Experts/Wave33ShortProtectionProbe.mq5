#property strict
#property version "1.01"
#property description "Tester-only Ask observations after verified 1R short exits. No orders."

input string InpTag="";
input bool InpFineStops=false; // Only first downward touches of 0.25R through 0.05R

struct ShortPath
  {
   int id,entry,risk,fill,lower,upper;
   long start,deadline;
   bool seen;
  };

ShortPath paths[];
int active[];
int next_row=0,completed=0,output=INVALID_HANDLE;

int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION) ||
      _Symbol!="XAUUSD+" || _Period!=PERIOD_M1 || _Digits!=2 || InpTag=="" ||
      FileIsExist(InpTag+"_paths.csv",FILE_COMMON))
      return INIT_PARAMETERS_INCORRECT;
   int file=FileOpen(InpTag+"_shorts.csv",FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(file==INVALID_HANDLE)return INIT_FAILED;
   if(FileReadString(file)!="pid;entry_ms;exit_ms;entry;risk;exit_price")return INIT_FAILED;
   while(!FileIsEnding(file))
     {
      string row=FileReadString(file),cells[];
      if(row=="")continue;
      if(StringSplit(row,';',cells)!=6)return INIT_FAILED;
      ShortPath p={};
      p.id=(int)StringToInteger(cells[0]);
      p.deadline=StringToInteger(cells[1])+86400000;
      p.start=StringToInteger(cells[2]);
      p.entry=(int)StringToInteger(cells[3]);
      p.risk=(int)StringToInteger(cells[4]);
      p.fill=(int)StringToInteger(cells[5]);
      int i=ArraySize(paths);
      if(p.risk<=0 || p.start>=p.deadline || p.entry-p.fill<p.risk ||
         (i>0 && paths[i-1].start>p.start))return INIT_FAILED;
      ArrayResize(paths,i+1);
      paths[i]=p;
     }
   FileClose(file);
   if(ArraySize(paths)!=60)return INIT_FAILED;
   output=FileOpen(InpTag+"_paths.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';');
   if(output==INVALID_HANDLE)return INIT_FAILED;
   FileWrite(output,"pid","ms","ask_points","terminal");
   FileFlush(output);
   Print("SHORT_PROBE_READY n=",ArraySize(paths));
   return INIT_SUCCEEDED;
  }

bool Observe(ShortPath &p,const MqlTick &tick)
  {
   int ask=(int)MathRound(tick.ask*100);
   int move=p.entry-ask;
   bool done=move<=0 || move>=5*p.risk || tick.time_msc>=p.deadline;
   // Fine mode records only new lows in the stop bands. A gap may cross several at once.
   // The first quote and the BE, 5R or time boundary are always written.
   int lower=0,upper=0;
   if(InpFineStops)
     {
      upper=6;
      while(upper>1 && 20*move<=(upper-1)*p.risk)upper--;
      if(p.seen && upper>p.upper)upper=p.upper;
     }
   else
     {
      lower=(int)MathFloor(4.0*move/p.risk);
      upper=(int)MathCeil(4.0*move/p.risk);
     }
   if(!p.seen || done || lower!=p.lower || upper!=p.upper)
     {
      FileWrite(output,p.id,tick.time_msc,ask,(int)done);
      p.lower=lower;
      p.upper=upper;
      p.seen=true;
     }
   if(done)
     {
      completed++;
      FileFlush(output);
     }
   return done;
  }

void OnTick()
  {
   if(ArraySize(active)==0 && (next_row>=ArraySize(paths) ||
      (long)TimeCurrent()<paths[next_row].start/1000))return;
   MqlTick tick;
   if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0 || tick.ask<tick.bid)return;
   while(next_row<ArraySize(paths) && paths[next_row].start<=tick.time_msc)
     {
      int n=ArraySize(active);
      ArrayResize(active,n+1);
      active[n]=next_row++;
     }
   for(int i=ArraySize(active)-1;i>=0;i--)
      if(Observe(paths[active[i]],tick))
        {
         int last=ArraySize(active)-1;
         active[i]=active[last];
         ArrayResize(active,last);
        }
  }

void OnDeinit(const int reason)
  {
   if(output!=INVALID_HANDLE)FileClose(output);
   Print("SHORT_PROBE_CLOSED completed=",completed," reason=",reason);
  }
