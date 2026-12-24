#ifndef WAVE33_CONTINUATION_PATH_MQH
#define WAVE33_CONTINUATION_PATH_MQH
#include "RewardRatio.mqh"

// Price-path observation only. No order submission or monetary counterfactual.
// Strictly later-than-fill quote activation avoids inventing intra-ms fill order.
// Metrics/hits exclude every quote after the exact 24h deadline; that first later
// quote is retained separately, never backdated to the deadline.
#define W33_CONT_TARGETS 7

bool W33ContinuationNumber(const string raw,double &value)
  {
   int n=StringLen(raw),i=0,digits=0;if(n<=0)return false;
   ushort c=StringGetCharacter(raw,i);if(c==43 || c==45)i++;
   for(;i<n;i++){c=StringGetCharacter(raw,i);if(c<48 || c>57)break;digits++;}
   if(i<n && StringGetCharacter(raw,i)==46)
     {i++;for(;i<n;i++){c=StringGetCharacter(raw,i);if(c<48 || c>57)break;digits++;}}
   if(digits==0)return false;
   if(i<n && (StringGetCharacter(raw,i)==69 || StringGetCharacter(raw,i)==101))
     {
      i++;if(i<n && (StringGetCharacter(raw,i)==43 || StringGetCharacter(raw,i)==45))i++;
      int exponent=0;for(;i<n;i++){c=StringGetCharacter(raw,i);if(c<48 || c>57)return false;exponent++;}
      if(exponent==0)return false;
     }
   if(i!=n)return false;value=StringToDouble(raw);return MathIsValidNumber(value);
  }
bool W33ContinuationMSC(const string raw,long &value)
  {
   if(StringLen(raw)<1 || StringLen(raw)>16)return false;
   for(int i=0;i<StringLen(raw);i++){ushort c=StringGetCharacter(raw,i);if(c<48 || c>57)return false;}
   value=StringToInteger(raw);return value>0 && value<9000000000000000;
  }
bool W33ContinuationValidQuote(const MqlTick &tick)
  {return tick.time_msc>0 && MathIsValidNumber(tick.bid) && MathIsValidNumber(tick.ask) && tick.bid>0 && tick.ask>=tick.bid;}
double W33ContinuationQuote(const int direction,const MqlTick &tick){return direction>0?tick.bid:tick.ask;}
bool W33ContinuationMayStart(const long fill_msc,const long quote_msc){return quote_msc>fill_msc;}
bool W33ContinuationWithin(const long quote_msc,const long deadline){return quote_msc<=deadline;}
int W33ContinuationEndpoint(const int direction,const double quote,const double original_sl,const long now,const long deadline)
  {
   if((direction!=1 && direction!=-1) || !MathIsValidNumber(quote) || !MathIsValidNumber(original_sl) || quote<=0 || original_sl<=0 || now<=0 || deadline<=0)return -1;
   if(now>deadline)return 2; // Late quote is an annotation, even when beyond SL.
   if(direction*(quote-original_sl)<=0)return 1;
   if(now==deadline)return 3;
   return 0;
  }
double W33ContinuationGiveback(const double previous,const double rolling_peak,const double current_r)
  {return MathMax(previous,rolling_peak-current_r);}

struct W33ContinuationRow
  {
   string id,native_reason,outcome;
   long entry_msc,native_exit_msc,deadline_msc;
   double entry,sl,volume,risk_money,current_tp,native_exit_price,native_net_cash,native_net_r,commission,swap,fee;
   int direction;
   bool started,path_done,native_probed,written;
   long activation_msc,activation_seq,same_msc_excluded,valid_ticks,invalid_at_activation,nonmonotonic_at_activation;
   double activation_bid,activation_ask,activation_entry_residual;
   long last_msc,last_seq,max_interval_msc;
   double last_bid,last_ask,last_r,mfe_r,mae_r;
   long mfe_msc,mae_msc;
   double pre_tp_mfe_r,pre_tp_mae_r,pre_native_mfe_r,pre_native_mae_r;
   long pre_native_ticks;
   double post_tp_max_r,post_tp_min_r,post_tp_giveback_r,post_tp_end_r;
   long post_tp_ticks,post_tp_peak_msc;
   long boundary_msc,boundary_seq;
   double boundary_bid,boundary_ask;
   long native_probe_msc,native_probe_seq;
   double native_probe_bid,native_probe_ask,native_probe_r,native_probe_residual;
   double target_price[W33_CONT_TARGETS];
   long target_msc[W33_CONT_TARGETS],target_seq[W33_CONT_TARGETS];
   double target_quote_r[W33_CONT_TARGETS],target_mae_r[W33_CONT_TARGETS],target_giveback_r[W33_CONT_TARGETS];
  };

class CWave33ContinuationPath
  {
private:
   W33ContinuationRow m_rows[];
   int m_active[],m_cursor,m_file,m_targets_file,m_columns,m_target_columns,m_cells,m_schema_errors;
   string m_tag,m_source,m_line;
   double m_tick;
   int m_digits;
   long m_last_msc,m_total_ticks,m_invalid_ticks,m_nonmonotonic_ticks,m_seq;
   bool m_open;

   string TargetName(const int k)
     {switch(k){case 0:return "CURRENT_TP";case 1:return "R1";case 2:return "R1_25";case 3:return "R1_5";case 4:return "R2";case 5:return "R3";case 6:return "R5";}return "INVALID";}
   double TargetRR(const int k)
     {switch(k){case 1:return 1.0;case 2:return 1.25;case 3:return 1.5;case 4:return 2.0;case 5:return 3.0;case 6:return 5.0;}return 0;}
   void ResetLine(){m_line="";m_cells=0;}
   void Cell(string value)
     {StringReplace(value,"\"","\"\"");if(m_cells>0)m_line+=";";m_line+="\""+value+"\"";m_cells++;}
   void N(const double value){Cell(DoubleToString(value,12));}
   void I(const long value){Cell(IntegerToString(value));}
   void MaybeN(const bool available,const double value){if(available)N(value);else Cell("");}
   void MaybeI(const bool available,const long value){if(available)I(value);else Cell("");}
   void FlushLine(const int handle,const int expected)
     {
      if(m_cells!=expected){m_schema_errors++;Print("CONTINUATION_CSV_SCHEMA_ERROR expected=",expected," actual=",m_cells);}
      FileWriteString(handle,m_line+"\r\n");
     }
   bool InputFail(const string reason,const int line)
     {Print("CONTINUATION_INPUT_FAILED line=",line," reason=",reason);return false;}
   bool Parse(const string line,W33ContinuationRow &r,const int number)
     {
      string f[];if(StringSplit(line,';',f)!=16)return InputFail("EXPECTED16_FIELDS",number);
      ZeroMemory(r);r.id=f[0];if(r.id=="" || StringFind(r.id,"\"")>=0)return InputFail("INVALID_ID",number);
      if(!W33ContinuationMSC(f[1],r.entry_msc) || !W33ContinuationMSC(f[8],r.native_exit_msc))return InputFail("INVALID_MSC",number);
      if(f[4]=="LONG" || f[4]=="1" || f[4]=="+1")r.direction=1;
      else if(f[4]=="SHORT" || f[4]=="-1")r.direction=-1;else return InputFail("INVALID_DIRECTION",number);
      if(!W33ContinuationNumber(f[2],r.entry) || !W33ContinuationNumber(f[3],r.sl) ||
         !W33ContinuationNumber(f[5],r.volume) || !W33ContinuationNumber(f[6],r.risk_money) ||
         !W33ContinuationNumber(f[7],r.current_tp) || !W33ContinuationNumber(f[9],r.native_exit_price) ||
         !W33ContinuationNumber(f[11],r.native_net_cash) || !W33ContinuationNumber(f[12],r.native_net_r) ||
         !W33ContinuationNumber(f[13],r.commission) || !W33ContinuationNumber(f[14],r.swap) || !W33ContinuationNumber(f[15],r.fee))
         return InputFail("INVALID_NUMBER",number);
      r.native_reason=f[10];
      if(r.entry<=0 || r.sl<=0 || r.volume<=0 || r.risk_money<=0 || r.current_tp<=0 || r.native_exit_price<=0 ||
         r.native_exit_msc<r.entry_msc || r.native_reason=="" || r.direction*(r.entry-r.sl)<=0 || r.direction*(r.current_tp-r.entry)<=0)
         return InputFail("INVALID_GEOMETRY_REFERENCE",number);
      if(MathAbs(r.native_net_cash/r.risk_money-r.native_net_r)>1e-7)return InputFail("NATIVE_CASH_R_MISMATCH",number);
      r.deadline_msc=r.entry_msc+86400000;r.target_price[0]=r.current_tp;
      for(int k=1;k<W33_CONT_TARGETS;k++)if(!W33RewardTarget(r.entry,r.sl,r.direction,TargetRR(k),m_tick,m_digits,r.target_price[k]))
         return InputFail("INVALID_ROUNDED_R_TARGET",number);
      return true;
     }
   double R(const int i,const double quote){return m_rows[i].direction*(quote-m_rows[i].entry)/(m_rows[i].direction*(m_rows[i].entry-m_rows[i].sl));}
   void ProbeNative(const int i,const MqlTick &tick)
     {
      if(m_rows[i].native_probed || tick.time_msc<m_rows[i].native_exit_msc)return;
      m_rows[i].native_probed=true;m_rows[i].native_probe_msc=tick.time_msc;m_rows[i].native_probe_seq=m_seq;
      m_rows[i].native_probe_bid=tick.bid;m_rows[i].native_probe_ask=tick.ask;
      double quote=W33ContinuationQuote(m_rows[i].direction,tick);
      m_rows[i].native_probe_r=R(i,quote);m_rows[i].native_probe_residual=quote-m_rows[i].native_exit_price;
     }
   void Observe(const int i,const MqlTick &tick)
     {
      ProbeNative(i,tick);if(m_rows[i].path_done)return;
      double quote=W33ContinuationQuote(m_rows[i].direction,tick);
      int endpoint=W33ContinuationEndpoint(m_rows[i].direction,quote,m_rows[i].sl,tick.time_msc,m_rows[i].deadline_msc);
      if(endpoint==2)
        {
         m_rows[i].boundary_msc=tick.time_msc;m_rows[i].boundary_seq=m_seq;
         m_rows[i].boundary_bid=tick.bid;m_rows[i].boundary_ask=tick.ask;
         m_rows[i].path_done=true;m_rows[i].outcome=m_rows[i].valid_ticks>0?"TIME_BOUNDARY_NEXT_QUOTE_EXCLUDED":"CENSORED_NO_IN_HORIZON_QUOTES";return;
        }
      double r=R(i,quote);
      if(m_rows[i].last_msc>0)m_rows[i].max_interval_msc=MathMax(m_rows[i].max_interval_msc,tick.time_msc-m_rows[i].last_msc);
      if(r>m_rows[i].mfe_r){m_rows[i].mfe_r=r;m_rows[i].mfe_msc=tick.time_msc;}
      if(-r>m_rows[i].mae_r){m_rows[i].mae_r=-r;m_rows[i].mae_msc=tick.time_msc;}
      m_rows[i].last_msc=tick.time_msc;m_rows[i].last_seq=m_seq;m_rows[i].last_bid=tick.bid;m_rows[i].last_ask=tick.ask;m_rows[i].last_r=r;m_rows[i].valid_ticks++;
      if(tick.time_msc<=m_rows[i].native_exit_msc)
        {m_rows[i].pre_native_ticks++;m_rows[i].pre_native_mfe_r=MathMax(m_rows[i].pre_native_mfe_r,r);m_rows[i].pre_native_mae_r=MathMax(m_rows[i].pre_native_mae_r,-r);}
      bool oldTP=m_rows[i].target_msc[0]>0;
      if(!oldTP){m_rows[i].pre_tp_mfe_r=MathMax(m_rows[i].pre_tp_mfe_r,r);m_rows[i].pre_tp_mae_r=MathMax(m_rows[i].pre_tp_mae_r,-r);}
      for(int k=0;k<W33_CONT_TARGETS;k++)if(m_rows[i].target_msc[k]==0 && W33RewardTargetReached(m_rows[i].direction,quote,m_rows[i].target_price[k]))
        {
         m_rows[i].target_msc[k]=tick.time_msc;m_rows[i].target_seq[k]=m_seq;
         m_rows[i].target_quote_r[k]=r;m_rows[i].target_mae_r[k]=m_rows[i].mae_r;
         if(k==0){m_rows[i].post_tp_max_r=r;m_rows[i].post_tp_min_r=r;m_rows[i].post_tp_peak_msc=tick.time_msc;}
        }
      if(m_rows[i].target_msc[0]>0)
        {
         m_rows[i].post_tp_ticks++;
         if(r>m_rows[i].post_tp_max_r){m_rows[i].post_tp_max_r=r;m_rows[i].post_tp_peak_msc=tick.time_msc;}
         m_rows[i].post_tp_min_r=MathMin(m_rows[i].post_tp_min_r,r);
         m_rows[i].post_tp_giveback_r=W33ContinuationGiveback(m_rows[i].post_tp_giveback_r,m_rows[i].post_tp_max_r,r);
         m_rows[i].post_tp_end_r=r;
        }
      for(int k=0;k<W33_CONT_TARGETS;k++)if(m_rows[i].target_msc[k]==tick.time_msc && m_rows[i].target_seq[k]==m_seq)
         m_rows[i].target_giveback_r[k]=m_rows[i].post_tp_giveback_r;
      if(endpoint==1){m_rows[i].path_done=true;m_rows[i].outcome="ORIGINAL_SL_QUOTE_REACHED";}
      else if(endpoint==3){m_rows[i].path_done=true;m_rows[i].outcome="TIME_EXACT_QUOTE_24H";}
     }
   void Write(const int i)
     {
      bool seen=m_rows[i].valid_ticks>0,tp=m_rows[i].target_msc[0]>0,probe=m_rows[i].native_probed;
      ResetLine();Cell(m_rows[i].id);Cell(_Symbol);I(m_rows[i].direction);I(m_rows[i].entry_msc);N(m_rows[i].entry);N(m_rows[i].sl);
      N(m_rows[i].current_tp);N(m_rows[i].volume);N(m_rows[i].risk_money);I(m_rows[i].deadline_msc);
      I(m_rows[i].native_exit_msc);N(m_rows[i].native_exit_price);Cell(m_rows[i].native_reason);N(m_rows[i].native_net_cash);N(m_rows[i].native_net_r);
      N(m_rows[i].commission);N(m_rows[i].swap);N(m_rows[i].fee);Cell(m_rows[i].outcome);
      Cell(m_rows[i].started?"FIRST_STRICTLY_LATER_THAN_FILL_MSC":"UNSTARTED");
      MaybeI(m_rows[i].started,m_rows[i].activation_msc);MaybeI(m_rows[i].started,m_rows[i].activation_seq);
      MaybeI(m_rows[i].started,m_rows[i].activation_msc-m_rows[i].entry_msc);I(m_rows[i].same_msc_excluded);
      MaybeN(m_rows[i].started,m_rows[i].activation_bid);MaybeN(m_rows[i].started,m_rows[i].activation_ask);MaybeN(m_rows[i].started,m_rows[i].activation_entry_residual);
      I(m_rows[i].valid_ticks);I(m_rows[i].started?m_invalid_ticks-m_rows[i].invalid_at_activation:0);I(m_rows[i].started?m_nonmonotonic_ticks-m_rows[i].nonmonotonic_at_activation:0);
      MaybeI(seen,m_rows[i].last_msc);MaybeI(seen,m_rows[i].last_seq);MaybeN(seen,m_rows[i].last_bid);MaybeN(seen,m_rows[i].last_ask);MaybeN(seen,m_rows[i].last_r);
      MaybeN(seen,m_rows[i].mfe_r);MaybeN(seen,m_rows[i].mae_r);MaybeI(m_rows[i].mfe_msc>0,m_rows[i].mfe_msc);MaybeI(m_rows[i].mae_msc>0,m_rows[i].mae_msc);
      MaybeN(seen,m_rows[i].pre_tp_mfe_r);MaybeN(seen,m_rows[i].pre_tp_mae_r);I(m_rows[i].pre_native_ticks);
      MaybeN(m_rows[i].pre_native_ticks>0,m_rows[i].pre_native_mfe_r);MaybeN(m_rows[i].pre_native_ticks>0,m_rows[i].pre_native_mae_r);
      MaybeI(tp,m_rows[i].target_msc[0]);MaybeI(tp,m_rows[i].target_seq[0]);MaybeN(tp,m_rows[i].target_quote_r[0]);
      MaybeN(tp,m_rows[i].post_tp_max_r);MaybeN(tp,m_rows[i].post_tp_min_r);MaybeN(tp,m_rows[i].post_tp_giveback_r);MaybeN(tp,m_rows[i].post_tp_end_r);I(m_rows[i].post_tp_ticks);
      MaybeI(tp,m_rows[i].post_tp_peak_msc);MaybeI(m_rows[i].boundary_msc>0,m_rows[i].boundary_msc);MaybeI(m_rows[i].boundary_msc>0,m_rows[i].boundary_seq);
      MaybeN(m_rows[i].boundary_msc>0,m_rows[i].boundary_bid);MaybeN(m_rows[i].boundary_msc>0,m_rows[i].boundary_ask);
      MaybeI(m_rows[i].boundary_msc>0,m_rows[i].boundary_msc-m_rows[i].deadline_msc);
      MaybeI(seen,m_rows[i].deadline_msc-m_rows[i].last_msc);I(m_rows[i].max_interval_msc);
      Cell(!probe?"NATIVE_EXIT_PROBE_UNAVAILABLE":(m_rows[i].native_probe_msc==m_rows[i].native_exit_msc?"SAME_TIMESTAMP_ORDER_UNRESOLVED":"FIRST_LATER_NATIVE_EXIT_QUOTE"));
      MaybeI(probe,m_rows[i].native_probe_msc);MaybeI(probe,m_rows[i].native_probe_seq);MaybeI(probe,m_rows[i].native_probe_msc-m_rows[i].native_exit_msc);
      MaybeN(probe,m_rows[i].native_probe_bid);MaybeN(probe,m_rows[i].native_probe_ask);MaybeN(probe,m_rows[i].native_probe_r);MaybeN(probe,m_rows[i].native_probe_residual);
      MaybeN(probe,m_rows[i].native_probe_residual/m_tick);
      Cell(m_rows[i].native_reason=="DEAL_REASON_TP"?(tp?"TP_QUOTE_OBSERVED_WITHIN_HORIZON":"NATIVE_TP_WITHOUT_OBSERVED_IN_HORIZON_CROSSING"):"NATIVE_EXIT_NOT_TP");
      Cell("QUOTE_PATH_ONLY_NO_ORDERS_NO_CHANGED_EXIT_COST_FORECAST");FlushLine(m_file,m_columns);
      for(int k=0;k<W33_CONT_TARGETS;k++)
        {
         bool hit=m_rows[i].target_msc[k]>0;ResetLine();Cell(m_rows[i].id);Cell(_Symbol);I(m_rows[i].direction);Cell(TargetName(k));
         N(m_rows[i].target_price[k]);N(R(i,m_rows[i].target_price[k]));
         Cell(hit?"HIT_WITHIN_STRICT_HORIZON":(!m_rows[i].started?"UNSTARTED_CENSORED":(StringFind(m_rows[i].outcome,"CENSORED")>=0?"NOT_OBSERVED_CENSORED":"NOT_OBSERVED_BEFORE_PATH_ENDPOINT")));
         MaybeI(hit,m_rows[i].target_msc[k]);MaybeI(hit,m_rows[i].target_seq[k]);MaybeN(hit,m_rows[i].target_quote_r[k]);MaybeN(hit,m_rows[i].target_mae_r[k]);MaybeN(hit,m_rows[i].target_giveback_r[k]);
         MaybeI(hit,m_rows[i].target_msc[k]-m_rows[i].entry_msc);MaybeI(hit && tp,m_rows[i].target_msc[k]-m_rows[i].target_msc[0]);
         Cell(m_rows[i].outcome);MaybeN(seen,m_rows[i].mfe_r);MaybeN(seen,m_rows[i].mae_r);Cell("FIXED_DESCRIPTIVE_LEVEL_NOT_AN_OPTIMIZED_EXIT");
         FlushLine(m_targets_file,m_target_columns);
        }
      m_rows[i].written=true;
     }

public:
   CWave33ContinuationPath(void)
     {m_file=INVALID_HANDLE;m_targets_file=INVALID_HANDLE;m_cursor=0;m_open=false;m_schema_errors=0;m_last_msc=0;m_total_ticks=0;m_invalid_ticks=0;m_nonmonotonic_ticks=0;m_seq=0;}
   bool Open(const string tag,const string cohort)
     {
      if(m_open || tag=="" || cohort=="")return false;m_tag=tag;m_source=cohort;
      m_tick=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);m_digits=_Digits;if(m_tick<=0)m_tick=_Point;if(m_tick<=0)return false;
      ArrayResize(m_rows,0);ArrayResize(m_active,0);m_cursor=0;
      int source_file=FileOpen(cohort,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);if(source_file==INVALID_HANDLE)return InputFail("SOURCE_OPEN",1);
      string header=FileReadString(source_file);if(StringLen(header)>0 && StringGetCharacter(header,0)==0xFEFF)header=StringSubstr(header,1);
      string expected="setup_id;entry_msc;entry_price;original_sl;direction;volume;risk_money;current_tp;native_exit_msc;native_exit_price;native_exit_reason;native_net_cash;native_net_r;commission;swap;fee";
      if(header!=expected){FileClose(source_file);return InputFail("HEADER",1);}
      int number=1;
      while(!FileIsEnding(source_file))
        {
         string line=FileReadString(source_file);number++;if(line=="")continue;W33ContinuationRow row;if(!Parse(line,row,number)){FileClose(source_file);return false;}
         int n=ArraySize(m_rows);if(n>0 && row.entry_msc<m_rows[n-1].entry_msc){FileClose(source_file);return InputFail("UNSORTED",number);}
         for(int j=0;j<n;j++)if(m_rows[j].id==row.id){FileClose(source_file);return InputFail("DUPLICATE_ID",number);}
         ArrayResize(m_rows,n+1,512);m_rows[n]=row;
        }
      FileClose(source_file);if(ArraySize(m_rows)==0)return InputFail("EMPTY",number);
      if(FileIsExist(tag+"_continuation.csv",FILE_COMMON) || FileIsExist(tag+"_targets.csv",FILE_COMMON) || FileIsExist(tag+"_summary.csv",FILE_COMMON))return InputFail("OUTPUT_ALREADY_EXISTS",0);
      m_file=FileOpen(tag+"_continuation.csv",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
      m_targets_file=FileOpen(tag+"_targets.csv",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
      if(m_file==INVALID_HANDLE || m_targets_file==INVALID_HANDLE){if(m_file!=INVALID_HANDLE)FileClose(m_file);if(m_targets_file!=INVALID_HANDLE)FileClose(m_targets_file);m_file=INVALID_HANDLE;m_targets_file=INVALID_HANDLE;return false;}
      string fields="setup_id;symbol;direction;entry_msc;entry_price;original_sl;current_tp;volume;risk_money;deadline_msc;native_exit_msc;native_exit_price;native_exit_reason;native_net_cash;native_net_r;historical_commission;historical_swap;historical_fee;path_outcome;activation_status;activation_msc;activation_seq;activation_lag_msc;same_fill_msc_quotes_excluded;activation_bid;activation_ask;activation_entry_side_price_residual;valid_quotes_within_horizon;invalid_quotes_since_activation;nonmonotonic_quotes_since_activation;strict_last_msc;strict_last_seq;strict_last_bid;strict_last_ask;strict_last_r;mfe_r;mae_r;mfe_msc;mae_msc;through_first_current_tp_mfe_r;through_first_current_tp_mae_r;pre_native_exit_quotes;pre_native_exit_mfe_r;pre_native_exit_mae_r;current_tp_hit_msc;current_tp_hit_seq;current_tp_hit_quote_r;post_tp_max_r;post_tp_min_r;post_tp_max_ordered_giveback_r;post_tp_end_r;post_tp_valid_quotes;post_tp_peak_msc;first_after_deadline_msc;first_after_deadline_seq;first_after_deadline_bid;first_after_deadline_ask;after_deadline_lag_msc;strict_endpoint_to_deadline_msc;max_observed_interval_within_horizon_msc;native_probe_status;native_probe_msc;native_probe_seq;native_probe_lag_msc;native_probe_bid;native_probe_ask;native_probe_r;native_probe_exit_price_residual;native_probe_exit_tick_residual;current_tp_reference_status;scope";
      string split[];m_columns=StringSplit(fields,';',split);FileWriteString(m_file,fields+"\r\n");
      string targets="setup_id;symbol;direction;target_name;target_price;target_price_r;target_status;first_hit_msc;first_hit_seq;first_hit_quote_r;mae_through_first_hit_r;post_tp_ordered_giveback_through_hit_r;entry_to_hit_msc;current_tp_to_hit_msc;path_outcome;mfe_r;mae_r;scope";
      m_target_columns=StringSplit(targets,';',split);FileWriteString(m_targets_file,targets+"\r\n");FileFlush(m_file);FileFlush(m_targets_file);
      m_open=true;Print("CONTINUATION_READY rows=",ArraySize(m_rows)," source=",cohort," orders_sent=0");return true;
     }
   void Tick(const MqlTick &tick)
     {
      if(!m_open)return;m_total_ticks++;m_seq++;
      if(!W33ContinuationValidQuote(tick)){m_invalid_ticks++;return;}
      if(tick.time_msc<m_last_msc){m_nonmonotonic_ticks++;return;}m_last_msc=tick.time_msc;
      // Input sorted by fill timestamp. Activate earlier rows BEFORE counting
      // equal-ms rows, including when a previous fill had no intervening quote.
      while(m_cursor<ArraySize(m_rows) && W33ContinuationMayStart(m_rows[m_cursor].entry_msc,tick.time_msc))
        {
         int i=m_cursor;m_rows[i].started=true;m_rows[i].activation_msc=tick.time_msc;m_rows[i].activation_seq=m_seq;
         m_rows[i].activation_bid=tick.bid;m_rows[i].activation_ask=tick.ask;
         m_rows[i].activation_entry_residual=(m_rows[i].direction>0?tick.ask:tick.bid)-m_rows[i].entry;
         m_rows[i].invalid_at_activation=m_invalid_ticks;m_rows[i].nonmonotonic_at_activation=m_nonmonotonic_ticks;
         int n=ArraySize(m_active);ArrayResize(m_active,n+1,16);m_active[n]=i;m_cursor++;
        }
      for(int p=m_cursor;p<ArraySize(m_rows) && m_rows[p].entry_msc==tick.time_msc;p++)m_rows[p].same_msc_excluded++;
      for(int p=ArraySize(m_active)-1;p>=0;p--)
        {
         int i=m_active[p];Observe(i,tick);
         if(!m_rows[i].path_done || !m_rows[i].native_probed)continue;
         Write(i);int last=ArraySize(m_active)-1;m_active[p]=m_active[last];ArrayResize(m_active,last);
        }
     }
   void Close(void)
     {
      if(!m_open)return;int started=0,sl=0,time_exact=0,time_gap=0,censored=0,tp=0,unprobed=0;long excluded=0;
      for(int i=0;i<ArraySize(m_rows);i++)
        {
         if(!m_rows[i].path_done)m_rows[i].outcome=m_rows[i].started?"CENSORED_AT_STOP_BEFORE_HORIZON":"CENSORED_UNSTARTED";
         if(!m_rows[i].written)Write(i);
         if(m_rows[i].started)started++;if(m_rows[i].outcome=="ORIGINAL_SL_QUOTE_REACHED")sl++;
         if(m_rows[i].outcome=="TIME_EXACT_QUOTE_24H")time_exact++;if(m_rows[i].outcome=="TIME_BOUNDARY_NEXT_QUOTE_EXCLUDED")time_gap++;
         if(StringFind(m_rows[i].outcome,"CENSORED")>=0)censored++;if(m_rows[i].target_msc[0]>0)tp++;if(!m_rows[i].native_probed)unprobed++;
         excluded+=m_rows[i].same_msc_excluded;
        }
      FileFlush(m_file);FileFlush(m_targets_file);FileClose(m_file);FileClose(m_targets_file);m_file=INVALID_HANDLE;m_targets_file=INVALID_HANDLE;m_open=false;
      int summary=FileOpen(m_tag+"_summary.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
      if(summary!=INVALID_HANDLE)
        {
         FileWrite(summary,"parameter","value");FileWrite(summary,"schema","CONTINUATION_STRICT_QUOTES_V1");FileWrite(summary,"source_csv",m_source);
         FileWrite(summary,"cohort_rows",ArraySize(m_rows));FileWrite(summary,"started",started);FileWrite(summary,"original_sl_endpoints",sl);
         FileWrite(summary,"exact_deadline_endpoints",time_exact);FileWrite(summary,"between_quotes_deadline_endpoints",time_gap);FileWrite(summary,"censored",censored);
         FileWrite(summary,"current_tp_crossed_within_horizon",tp);FileWrite(summary,"native_exit_unprobed",unprobed);
         FileWrite(summary,"same_fill_msc_quotes_excluded",excluded);FileWrite(summary,"observed_ticks",m_total_ticks);FileWrite(summary,"last_valid_msc",m_last_msc);
         FileWrite(summary,"invalid_quotes",m_invalid_ticks);FileWrite(summary,"nonmonotonic_quotes",m_nonmonotonic_ticks);FileWrite(summary,"csv_schema_errors",m_schema_errors);
         FileWrite(summary,"target_rows",ArraySize(m_rows)*W33_CONT_TARGETS);FileWrite(summary,"orders_sent_by_observer",0);
         FileWrite(summary,"scope","STRICTLY_AFTER_FILL_MSC_AND_AT_OR_BEFORE24H|ORIGINAL_SL_FIRST|QUOTE_ONLY_NO_NEW_EXIT_COSTS");FileClose(summary);
        }
      Print("CONTINUATION_SUMMARY rows=",ArraySize(m_rows)," started=",started," SL=",sl," time_exact=",time_exact," time_gap=",time_gap," censored=",censored," schema_errors=",m_schema_errors," orders_sent=0");
     }
  };
#endif
