// Diagnostic observer only. No history, quote, clock, order or file calls on the poll path.
#ifdef W33_ENTRY_OBSERVER
#define OBS_ROWS 120000
#define OBS_BYTES 16777216
#define OBS_DEPTH 4
struct ObsWindow
  {
   datetime before,current,after,first,last;
   int rc,err,eligible,accepted,rejected;
   bool gap;
  };
struct ObsBatch
  {
   ulong id,tick;
   datetime now;
   ObsWindow w[4];
   bool saved;
  };
struct ObsMonth
  {
   long polls,copies,failed,zero,gaps,accepted,rejected,stale,unknown,unprocessed,open_failed;
   int sampled;
  };
ObsMonth ob_m[36][4];
ObsBatch ob_buf[OBS_DEPTH];
ulong ob_poll=0,ob_ledger=0;
int ob_slot=0,ob_month=0,ob_step=0,ob_tail=0;
bool ob_busy=false,ob_bad=false,ob_trace=false;
datetime ob_m5=0,ob_bar=0;
int ob_m5_step=0;
ulong ob_m5_poll=0;
string ob_state="UNKNOWN",ob_lines[];
int ob_count=0,ob_bytes=0;
long ob_drop=0;

bool ObsAllowed()
  {
   if(!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION) ||
      MQLInfoInteger(MQL_FORWARD) || MQLInfoInteger(MQL_VISUAL_MODE))return false;
   if(_Symbol!="XAUUSD+" || (int)InpMaturityArm!=3 || !InpEnableTesterOrders)return false;
   if(StringLen(InpRunTag)!=16 || StringFind(InpRunTag,"w33obs7_")!=0)return false;
   for(int i=8;i<16;i++)
      if(StringFind("0123456789abcdef",StringSubstr(InpRunTag,i,1))<0)return false;
   return !FileIsExist(InpRunTag+"_observer.csv",FILE_COMMON) &&
          !FileIsExist(InpRunTag+"_events.csv",FILE_COMMON);
  }

void ObsLine(const string s)
  {
   // Fields are ASCII for the locked symbol and tag. Reserve space for footer.
   int size=StringLen(s)+12;
   if(ob_count>=OBS_ROWS || ob_bytes+size>OBS_BYTES-128 ||
      ArrayResize(ob_lines,ob_count+1,1024)!=ob_count+1)
     {ob_drop++;return;}
   ob_lines[ob_count]=(string)(ob_count+1)+";"+s+"\r\n";
   ob_count++;ob_bytes+=size;
  }

void ObsSave(const int k)
  {
   if(ob_buf[k].id==0 || ob_buf[k].saved)return;
   ob_buf[k].saved=true;
   for(int f=2;f<4;f++)
     {
      ObsWindow a=ob_buf[k].w[f];
      ObsLine("W;"+(string)ob_buf[k].id+";"+(string)ob_buf[k].tick+";"+(string)(long)ob_buf[k].now+
              ";"+(string)f+";"+(string)(long)a.before+";"+(string)(long)a.current+";"+(string)(long)a.after+
              ";"+(string)a.rc+";"+(string)a.err+";"+(string)(long)a.first+";"+(string)(long)a.last+
              ";"+(string)a.eligible+";"+(string)(int)a.gap);
     }
  }
void ObsContext()
  {
   for(int i=1;i<=OBS_DEPTH;i++)ObsSave((ob_slot+i)%OBS_DEPTH);
  }
void ObsBegin(const datetime now)
  {
   ob_busy=true;ob_bad=false;ob_step=0;ob_bar=0;ob_state="UNKNOWN";
   ob_poll++;ob_slot=(int)(ob_poll%OBS_DEPTH);
   ZeroMemory(ob_buf[ob_slot]);
   ob_buf[ob_slot].id=ob_poll;ob_buf[ob_slot].tick=g_tick_order;ob_buf[ob_slot].now=now;
   MqlDateTime tm;
   if(!TimeToStruct(now,tm)){ob_drop++;ob_month=0;return;}
   ob_month=(tm.year-2023)*12+tm.mon-12;
   if(ob_month<0 || ob_month>=36){ob_drop++;ob_month=0;}
  }
void ObsOpen(const int f,const datetime current,const int prior,const int err)
  {
   ObsWindow a;ZeroMemory(a);
   a.before=g_lastOpen[f];a.after=a.before;a.current=current;
   a.rc=-2; // not called
   ob_m[ob_month][f].polls++;
   if(current==0)
     {
      ob_m[ob_month][f].open_failed++;
      if(err!=0 && prior!=err)a.err=err;
      ob_bad=true;
     }
   else if(current==a.before && ob_buf[ob_slot].now>=current+PeriodSeconds(g_frames[f]))
     {ob_m[ob_month][f].stale++;ob_bad=true;}
   ob_buf[ob_slot].w[f]=a;
  }
void ObsResult(const int f,const int n,const MqlRates &bars[],const int prior,const int err)
  {
   ObsWindow a=ob_buf[ob_slot].w[f];a.rc=n;
   int span=PeriodSeconds(g_frames[f]);
   ob_m[ob_month][f].copies++;
   if(n<0)ob_m[ob_month][f].failed++;
   if(n==0)ob_m[ob_month][f].zero++;
   if(n<=0 && err!=0 && prior!=err)a.err=err;
   if(n>0)
     {
      a.first=bars[0].time;a.last=bars[n-1].time;
      a.gap=(a.first!=a.before || a.last!=a.current || a.current<a.before);
      for(int j=0;j<n;j++)
        {
         if(j>0 && bars[j].time!=bars[j-1].time+span)a.gap=true;
         if(bars[j].time>=a.before && bars[j].time+span<=ob_buf[ob_slot].now)a.eligible++;
        }
      if(a.eligible==0)a.gap=true;
      if(a.gap)ob_m[ob_month][f].gaps++;
     }
   if(n<=0 || a.gap)ob_bad=true;
   ob_buf[ob_slot].w[f]=a;
  }
void ObsSorted()
  {
   ob_trace=ob_bad || ob_tail>0;
   if(ob_tail>0)ob_tail--;
   if(ob_bad){ob_tail=2;ObsContext();}
   else if(ob_trace)ObsSave(ob_slot);
  }
void ObsBar(const ENUM_TIMEFRAMES tf,const MqlRates &bar,const bool ok)
  {
   int f=(tf==PERIOD_M1?3:(tf==PERIOD_M5?2:(tf==PERIOD_M15?1:0)));
   ob_step++;ob_bar=bar.time+PeriodSeconds(tf);
   if(ok)
     {
      ob_m[ob_month][f].accepted++;ob_buf[ob_slot].w[f].accepted++;
      if(f==2){ob_m5=ob_bar;ob_m5_step=ob_step;ob_m5_poll=ob_poll;}
     }
   else
     {
      ob_m[ob_month][f].rejected++;ob_buf[ob_slot].w[f].rejected++;
      ob_trace=true;ob_tail=2;ObsContext();
     }
   ob_state="NA";
   if(f==3 && ok)
     {
      datetime due=ob_bar-ob_bar%300;
      ObsWindow upper=ob_buf[ob_slot].w[2];
      if(ob_m5==due)ob_state="PROCESSED";
      else if(ob_m5<due && (upper.current==0 || upper.rc==-1 || upper.current<due))
        {ob_state="UNPROCESSED";ob_m[ob_month][f].unprocessed++;}
      else {ob_state="UNKNOWN";ob_m[ob_month][f].unknown++;}
      if(ob_state!="PROCESSED" && ob_m5!=0)
        {ob_trace=true;ob_tail=2;ObsContext();}
      if(ob_bar==ob_m5 && ob_m5_poll==ob_poll && ob_m[ob_month][f].sampled<10)
        {
         ob_m[ob_month][f].sampled++;ObsSave(ob_slot);
         ObsLine("S;"+(string)ob_poll+";"+(string)ob_month+";"+(string)(long)ob_bar+";"+(string)ob_m5_step+";"+(string)ob_step);
         ob_trace=true;
        }
     }
   if(ob_trace && f>=2)
      ObsLine("B;"+(string)ob_poll+";"+(string)ob_step+";"+(string)f+";"+(string)(long)ob_bar+
              ";"+(string)(int)ok+";"+(string)(long)ob_m5+";"+ob_state);
  }
void ObsEvent(const W33Event &e)
  {
   ob_ledger++;
   string k=e.event_type;
   if(k!="SIGNAL" && k!="INVALIDATE" && k!="SKIP" && k!="RISK_CHECK" &&
      k!="MATURITY_CHECK" && k!="H1_PREORDER" && k!="ORDER" && k!="FILL" &&
      k!="ORDER_REJECTED" && k!="SIGNAL_CONFLICT_BLOCKED" && k!="OPPOSITE_W1_CONFLICT" &&
      k!="LOWER_STRUCTURE_LOST" && k!="WAVE1_EXTENSION_STARTED" && k!="LOWER_STRUCTURE_CONFIRMED")return;
   if(ob_busy && k!="LOWER_STRUCTURE_CONFIRMED" && k!="LOWER_STRUCTURE_LOST")ObsSave(ob_slot);
   ObsLine("E;"+(string)(ob_busy?ob_poll:0)+";"+(string)g_tick_order+";"+(string)(long)e.at+
           ";"+(string)ob_ledger+";"+(string)(ob_busy?ob_step:0)+";"+(string)(long)(ob_busy?ob_bar:0)+
           ";"+(string)(long)ob_m5+";"+(ob_busy?ob_state:"NA")+";"+k+";"+e.setup.setup_id+
           ";"+(string)e.setup.wave1_revision+";"+(string)g_knowledge_order+";"+(string)ob_m5_poll+";"+(string)ob_m5_step);
  }
void ObsEnd()
  {
   for(int f=2;f<=3;f++)
     {
      ObsWindow a=ob_buf[ob_slot].w[f];
      if(a.accepted+a.rejected!=a.eligible)ob_drop++;
     }
   ob_busy=false;
  }
void ObsClose()
  {
   for(int m=0;m<36;m++)for(int f=0;f<4;f++)
     {
      ObsMonth a=ob_m[m][f];
      ObsLine("M;"+(string)m+";"+(string)f+";"+(string)a.polls+";"+(string)a.copies+
              ";"+(string)a.failed+";"+(string)a.zero+";"+(string)a.gaps+";"+(string)a.accepted+
              ";"+(string)a.rejected+";"+(string)a.stale+";"+(string)a.unknown+
              ";"+(string)a.unprocessed+";"+(string)a.open_failed+";"+(string)a.sampled);
     }
   int h=FileOpen(g_tag+"_observer.csv",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(h==INVALID_HANDLE){Print("OBSERVER INCOMPLETE: output unavailable");return;}
   // Emit blocks only after the last regular event. A missing footer always fails QA.
   string block="";
   int rows=0;
   for(int i=0;i<ob_count;i++)
     {
      block+=ob_lines[i];rows++;
      if(StringLen(block)>=32768 || i==ob_count-1)
        {
         if(FileWriteString(h,block)!=(uint)StringLen(block))ob_drop+=rows;
         block="";rows=0;
        }
     }
   string footer="END;"+(string)ob_count+";"+(string)ob_drop+";"+(string)ob_poll+";"+(string)ob_ledger+
                 ";"+(ob_drop==0?"COMPLETE":"INCOMPLETE")+";"+g_tag+"\r\n";
   if(FileWriteString(h,footer)!=(uint)StringLen(footer) || ob_drop!=0)Print("OBSERVER INCOMPLETE");
   FileClose(h);
  }
#endif
