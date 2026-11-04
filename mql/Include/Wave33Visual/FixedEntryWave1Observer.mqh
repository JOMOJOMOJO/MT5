#ifndef WAVE33_FIXED_ENTRY_WAVE1_OBSERVER_MQH
#define WAVE33_FIXED_ENTRY_WAVE1_OBSERVER_MQH
#include "RewardRatio.mqh"

// A fixed-cohort quote-path diagnostic, never an order or entry gate. Original
// fills/SL/volume/risk are frozen. Historical costs are PROXIES if exits change;
// an observed quote is not a promise of a broker stop/TP execution price.
struct W33FixedW1Row
  {
   string id,native_reason;
   long entry_msc,native_exit_msc,activation_msc,exit_msc,deadline_msc;
   double entry,sl,volume,risk_money,commission,swap,fee;
   double native_exit_price,native_net_cash,native_net_r,target;
   double wave1_peak,spread_points,extra_buffer_points,source_point,source_tick;
   double buffer_price,baseline_target,wave1_target,target_rr;
   long wave1_known_msc,signal_known_msc;
   int source_digits;
   bool target_placeable;
   string target_group,target_reason;
   int direction;
   bool started,done;
   long valid_ticks,invalid_at_activation;
   double activation_bid,activation_ask,last_bid,last_ask,mfe_r,mae_r;
   string outcome;
  };

bool W33FixedW1Number(const string raw,double &value)
  {
   int n=StringLen(raw),i=0,digits=0;
   if(n<=0)return false;
   ushort c=StringGetCharacter(raw,i);
   if(c==43 || c==45)i++;
   for(;i<n;i++)
     {
      c=StringGetCharacter(raw,i);
      if(c<48 || c>57)break;
      digits++;
     }
   if(i<n && StringGetCharacter(raw,i)==46)
     {
      i++;
      for(;i<n;i++)
        {c=StringGetCharacter(raw,i);if(c<48 || c>57)break;digits++;}
     }
   if(digits==0)return false;
   if(i<n && (StringGetCharacter(raw,i)==69 || StringGetCharacter(raw,i)==101))
     {
      i++;if(i<n && (StringGetCharacter(raw,i)==43 || StringGetCharacter(raw,i)==45))i++;
      int exponentDigits=0;
      for(;i<n;i++)
        {c=StringGetCharacter(raw,i);if(c<48 || c>57)return false;exponentDigits++;}
      if(exponentDigits==0)return false;
     }
   if(i!=n)return false;
   value=StringToDouble(raw);return MathIsValidNumber(value);
  }

bool W33FixedW1Milliseconds(const string raw,long &value)
  {
   if(StringLen(raw)==0 || StringLen(raw)>16)return false;
   for(int i=0;i<StringLen(raw);i++)
     {ushort c=StringGetCharacter(raw,i);if(c<48 || c>57)return false;}
   value=StringToInteger(raw);
   return value>0 && value<9000000000000000;
  }

// Pure policy: source endpoint and buffer are frozen, never updated by later ticks.
struct W33FixedW1TargetResult
  {
   double target,baseline_target,wave1_target,buffer_price,target_rr;
   bool placeable;
   string group,reason;
  };

string W33FixedW1ModeName(const int mode)
  {return mode==0?"RR1_BASELINE":(mode==1?"W1_TARGET":"INVALID_MODE");}

bool W33FixedW1Known(const long wave1Known,const long signalKnown,const long entryMsc)
  {return wave1Known>0 && signalKnown>0 && entryMsc>0 && wave1Known<=signalKnown && signalKnown<=entryMsc;}

W33FixedW1TargetResult W33FixedW1ChooseTarget(const int mode,const double entry,const double sl,
                                             const int direction,const double wave1Peak,
                                             const double point,const double size,const int digits,
                                             const double spreadPoints,const double extraPoints)
  {
   W33FixedW1TargetResult r;ZeroMemory(r);r.group="NOT_PLACEABLE";r.reason="INVALID_INPUT";
   if((mode!=0 && mode!=1) || (direction!=1 && direction!=-1) ||
      !MathIsValidNumber(entry) || !MathIsValidNumber(sl) || !MathIsValidNumber(wave1Peak) ||
      !MathIsValidNumber(point) || !MathIsValidNumber(size) ||
      !MathIsValidNumber(spreadPoints) || !MathIsValidNumber(extraPoints) ||
      entry<=0 || sl<=0 || wave1Peak<=0 || point<=0 || size<=0 ||
      spreadPoints<0 || extraPoints<0 || digits<0 || digits>8) return r;
   if(!W33RewardTarget(entry,sl,direction,1.0,size,digits,r.baseline_target))return r;
   double risk=direction*(entry-sl);
   r.buffer_price=MathMax(MathMax(extraPoints*point,spreadPoints*point),size);
   double raw=wave1Peak-direction*r.buffer_price,units=raw/size;
   if(!MathIsValidNumber(r.buffer_price) || !MathIsValidNumber(raw) ||
      !MathIsValidNumber(units) || MathAbs(units)>1e14)return r;
   double nearest=MathRound(units);
   double epsilon=MathMax(1e-9,MathAbs(units)*8.8817841970012523e-16);
   if(MathAbs(units-nearest)<=epsilon)units=nearest;
   r.wave1_target=NormalizeDouble((direction>0?MathFloor(units):MathCeil(units))*size,digits);
   bool w1Profitable=MathIsValidNumber(r.wave1_target) && r.wave1_target>0 && direction*(r.wave1_target-entry)>0;
   if(w1Profitable)
     {
      double delta=direction*(r.wave1_target-r.baseline_target);
      r.group=delta>size*.5?"EXTEND":(delta<-size*.5?"SHORTEN":"SAME");
     }
   r.target=mode==0?r.baseline_target:r.wave1_target;
   r.placeable=mode==0 || w1Profitable;
   if(!r.placeable){r.reason="W1_TARGET_NOT_PROFITABLE";return r;}
   r.target_rr=direction*(r.target-entry)/risk;
   if(!MathIsValidNumber(r.target_rr) || r.target_rr<=0)
     {r.placeable=false;r.reason="INVALID_TARGET_RR";return r;}
   r.reason=mode==0?(w1Profitable?"FIXED_1R":"FIXED_1R_W1_NOT_PLACEABLE"):"W1_INNER_TARGET";
   return r;
  }

// Broker-side TP/SL can execute before an EA time-close on the same tick. For
// this quote diagnostic the precedence is SL, TP, then first observed valid quote >=24h.
string W33FixedW1Hit(const int direction,const double quote,const double sl,
                     const double target,const long now,const long deadline)
  {
   if((direction!=1 && direction!=-1) || !MathIsValidNumber(quote) || !MathIsValidNumber(sl) ||
      !MathIsValidNumber(target) || quote<=0 || sl<=0 || target<=0 || now<=0 || deadline<=0 ||
      direction*(target-sl)<=0)return "";
   if(direction*(quote-sl)<=0)return "SL";
   if(direction*(quote-target)>=0)return "TP";
   if(now>=deadline)return "TIME_LIMIT_24H";
   return "";
  }

class CWave33FixedEntryWave1Observer
  {
private:
   W33FixedW1Row m_rows[];
   int m_active[],m_cursor,m_file;
   bool m_enabled;
   string m_tag,m_source,m_line;
   double m_tick_size,m_point;
   int m_mode;
   int m_digits,m_started,m_closed,m_unstarted,m_censored,m_profit_errors,m_unplaceable;
   long m_first_msc,m_last_msc,m_invalid_ticks,m_nonmonotonic_ticks,m_total_ticks;

   void Cell(string value)
     {
      StringReplace(value,"\"","\"\"");
      if(m_line!="")m_line+=";";
      m_line+="\""+value+"\"";
     }
   void Number(const double value){Cell(DoubleToString(value,12));}
   void Integer(const long value){Cell(IntegerToString(value));}
   bool InputFailure(const string why,const int row)
     {Print("FIXED_ENTRY_WAVE1_INPUT_FAILED row=",row," reason=",why);ArrayResize(m_rows,0);return false;}
   bool Parse(const string line,W33FixedW1Row &row,const int rowNumber)
     {
      string f[];if(StringSplit(line,';',f)!=23)return InputFailure("EXPECTED23_UNQUOTED_FIELDS",rowNumber);
      ZeroMemory(row);row.id=f[0];
      if(row.id=="" || StringFind(row.id,"\"")>=0)return InputFailure("INVALID_ID",rowNumber);
      if(!W33FixedW1Milliseconds(f[1],row.entry_msc) || !W33FixedW1Milliseconds(f[10],row.native_exit_msc))
         return InputFailure("INVALID_MILLISECONDS",rowNumber);
      if(f[6]=="LONG" || f[6]=="1" || f[6]=="+1")row.direction=1;
      else if(f[6]=="SHORT" || f[6]=="-1")row.direction=-1;
      else return InputFailure("INVALID_DIRECTION",rowNumber);
      if(!W33FixedW1Number(f[2],row.entry) || !W33FixedW1Number(f[3],row.sl) ||
         !W33FixedW1Number(f[4],row.volume) || !W33FixedW1Number(f[5],row.risk_money) ||
         !W33FixedW1Number(f[7],row.commission) || !W33FixedW1Number(f[8],row.swap) ||
         !W33FixedW1Number(f[9],row.fee) || !W33FixedW1Number(f[11],row.native_exit_price) ||
         !W33FixedW1Number(f[13],row.native_net_cash) || !W33FixedW1Number(f[14],row.native_net_r))
         return InputFailure("NONFINITE_OR_MALFORMED_NUMBER",rowNumber);
      row.native_reason=f[12];
      if(row.entry<=0 || row.sl<=0 || row.volume<=0 || row.risk_money<=0 || row.native_exit_price<=0 ||
         row.native_reason=="" || row.native_exit_msc<row.entry_msc || row.direction*(row.entry-row.sl)<=0)
         return InputFailure("INVALID_GEOMETRY_OR_NATIVE_REFERENCE",rowNumber);
      if(MathAbs(row.native_net_cash/row.risk_money-row.native_net_r)>1e-7)
         return InputFailure("NATIVE_CASH_R_MISMATCH",rowNumber);
      double sourceDigits=0;
      if(!W33FixedW1Number(f[15],row.wave1_peak) ||
         !W33FixedW1Milliseconds(f[16],row.wave1_known_msc) ||
         !W33FixedW1Milliseconds(f[17],row.signal_known_msc) ||
         !W33FixedW1Number(f[18],row.spread_points) || !W33FixedW1Number(f[19],row.extra_buffer_points) ||
         !W33FixedW1Number(f[20],row.source_point) || !W33FixedW1Number(f[21],row.source_tick) ||
         !W33FixedW1Number(f[22],sourceDigits))return InputFailure("INVALID_W1_SOURCE",rowNumber);
      if(!W33FixedW1Known(row.wave1_known_msc,row.signal_known_msc,row.entry_msc))
         return InputFailure("W1_OR_SIGNAL_NOT_KNOWN_AT_ENTRY",rowNumber);
      if(row.wave1_peak<=0 || row.spread_points<0 || row.extra_buffer_points<0 ||
         row.source_point<=0 || row.source_tick<=0 || sourceDigits<0 || sourceDigits>8 || sourceDigits!=(int)sourceDigits)
         return InputFailure("INVALID_W1_GEOMETRY",rowNumber);
      row.source_digits=(int)sourceDigits;
      if(MathAbs(row.source_point-m_point)>m_point*1e-9 ||
         MathAbs(row.source_tick-m_tick_size)>m_tick_size*1e-9 || row.source_digits!=m_digits)
         return InputFailure("NATIVE_POINT_TICK_DIGITS_MISMATCH",rowNumber);
      row.deadline_msc=row.entry_msc+86400000;
      W33FixedW1TargetResult target=W33FixedW1ChooseTarget(m_mode,row.entry,row.sl,row.direction,row.wave1_peak,
                            row.source_point,row.source_tick,row.source_digits,row.spread_points,row.extra_buffer_points);
      if(target.baseline_target<=0 || target.reason=="INVALID_INPUT" || target.reason=="INVALID_TARGET_RR")
         return InputFailure("INVALID_TARGET_ARITHMETIC",rowNumber);
      row.target=target.target;row.target_placeable=target.placeable;
      row.buffer_price=target.buffer_price;row.baseline_target=target.baseline_target;row.wave1_target=target.wave1_target;
      row.target_rr=target.target_rr;row.target_group=target.group;row.target_reason=target.reason;
      return true;
     }
   string CanonicalNativeReason(const string value)
     {
      if(value=="SL" || value=="DEAL_REASON_SL")return "SL";
      if(value=="TP" || value=="DEAL_REASON_TP")return "TP";
      if(value=="TIME_LIMIT_24H")return value;
      return "OTHER_NATIVE_EXIT";
     }
   void Write(const int index,const string outcome,const long exitMsc,const double quote)
     {
      W33FixedW1Row r=m_rows[index];bool terminal=exitMsc>0 && quote>0;
      double priceProfit=0;
      bool priced=terminal && OrderCalcProfit(r.direction>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL,
                                               _Symbol,r.volume,r.entry,quote,priceProfit);
      if(terminal && !priced)m_profit_errors++;
      bool same=priced && exitMsc==r.native_exit_msc && MathAbs(quote-r.native_exit_price)<=m_tick_size*0.5 &&
                outcome==CanonicalNativeReason(r.native_reason);
      string costStatus=outcome=="NOT_PLACEABLE_TARGET"?"NOT_PLACEABLE_TARGET":(!terminal?"CENSORED":(same?"SAME_EXIT_HISTORICAL_COSTS":"CHANGED_EXIT_COSTS_UNVERIFIED"));
      m_line="";
      Cell(r.id);Cell(_Symbol);Integer(r.direction);Number(r.target_rr);Cell(outcome);
      Integer(r.entry_msc);Number(r.entry);Number(r.sl);Number(r.target);Number(r.volume);Number(r.risk_money);
      Integer(r.deadline_msc);Integer(r.activation_msc);
      Cell(!r.started?"UNSTARTED":(r.activation_msc==r.entry_msc?"EXACT_TICK_TIMESTAMP":"FIRST_LATER_TICK"));
      if(r.started)Integer(r.activation_msc-r.entry_msc);else Cell("");
      Number(r.activation_bid);Number(r.activation_ask);Integer(exitMsc);
      if(terminal)Number(quote);else Cell("");
      if(terminal)Number((exitMsc-r.entry_msc)/3600000.0);else Cell("");
      if(terminal)Number(r.direction*(quote-r.entry)/(r.direction*(r.entry-r.sl)));else Cell("");
      if(priced)Number(priceProfit);else Cell("");
      if(priced)Number(priceProfit/r.risk_money);else Cell("");
      Number(r.commission);Number(r.swap);Number(r.fee);Cell(costStatus);
      if(priced)Number(priceProfit+r.commission+r.swap+r.fee);else Cell("");
      if(priced)Number((priceProfit+r.commission+r.swap+r.fee)/r.risk_money);else Cell("");
      Integer(r.native_exit_msc);Number(r.native_exit_price);Cell(r.native_reason);Number(r.native_net_cash);Number(r.native_net_r);
      if(terminal){Integer(exitMsc-r.native_exit_msc);Number(quote-r.native_exit_price);}else {Cell("");Cell("");}
      if(priced){Number(priceProfit+r.commission+r.swap+r.fee-r.native_net_cash);Number((priceProfit+r.commission+r.swap+r.fee)/r.risk_money-r.native_net_r);}
      else {Cell("");Cell("");}
      Cell(m_mode==0?"BASELINE1R_QUOTE_VS_NATIVE":"W1_TARGET_QUOTE_VS_NATIVE1R");
      Number(r.mfe_r);Number(r.mae_r);Integer(r.valid_ticks);
      Integer(r.started?m_invalid_ticks-r.invalid_at_activation:0);Integer(m_nonmonotonic_ticks);
      Cell(priced?"ORDERCALCPROFIT_OK":(terminal?"ORDERCALCPROFIT_FAILED":"NOT_PRICED_CENSORED"));
      Cell("QUOTE_PATH_ONLY_NO_ORDER;OBSERVED_QUOTE_NOT_BROKER_EXECUTION;HISTORICAL_SWAP_FEE_NOT_REESTIMATED");
      Integer(m_mode);Cell(W33FixedW1ModeName(m_mode));Number(r.wave1_peak);
      Integer(r.wave1_known_msc);Integer(r.signal_known_msc);Number(r.spread_points);Number(r.extra_buffer_points);
      Number(r.source_point);Number(r.source_tick);Integer(r.source_digits);Number(r.buffer_price);
      Number(r.baseline_target);Number(r.wave1_target);Cell(r.target_group);Cell(r.target_reason);Cell(r.target_placeable?"true":"false");
      FileWriteString(m_file,m_line+"\r\n");FileFlush(m_file);
     }

public:
   CWave33FixedEntryWave1Observer(void)
     {
      m_file=INVALID_HANDLE;m_enabled=false;m_cursor=0;m_mode=0;m_point=0;m_first_msc=0;m_last_msc=0;
      m_started=0;m_closed=0;m_unstarted=0;m_censored=0;m_profit_errors=0;m_unplaceable=0;
      m_invalid_ticks=0;m_nonmonotonic_ticks=0;m_total_ticks=0;
     }
   bool Open(const string tag,const string cohortCSV,const int mode,const bool enabled)
     {
      if(m_file!=INVALID_HANDLE)return false;
      m_enabled=false;if(!enabled)return true;
      if(tag=="" || cohortCSV=="" || (mode!=0 && mode!=1))return false;
      m_mode=mode;m_tag=tag;m_source=cohortCSV;m_point=_Point;m_tick_size=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);
      if(m_tick_size<=0)m_tick_size=_Point;m_digits=(int)SymbolInfoInteger(_Symbol,SYMBOL_DIGITS);
      if(m_tick_size<=0 || m_point<=0)return false;
      ArrayResize(m_rows,0);ArrayResize(m_active,0);m_cursor=0;m_first_msc=0;m_last_msc=0;
      m_started=0;m_closed=0;m_unstarted=0;m_censored=0;m_profit_errors=0;m_unplaceable=0;
      m_invalid_ticks=0;m_nonmonotonic_ticks=0;m_total_ticks=0;
      int file=FileOpen(cohortCSV,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
      if(file==INVALID_HANDLE){Print("FIXED_ENTRY_WAVE1_SOURCE_OPEN_FAILED ",cohortCSV);return false;}
      string header=FileReadString(file);
      if(StringLen(header)>0 && StringGetCharacter(header,0)==0xFEFF)header=StringSubstr(header,1);
      string expected="cohort_id;entry_msc;entry_price;sl_price;volume;initial_risk_money;direction;commission;swap;fee;native_exit_msc;native_exit_price;native_exit_reason;native_net_cash;native_net_r;wave1_peak_price;wave1_peak_known_msc;signal_known_msc;spread_points;extra_buffer_points;source_point;source_tick_size;source_digits";
      if(header!=expected){FileClose(file);return InputFailure("HEADER_MISMATCH",1);}
      int lineNumber=1;
      while(!FileIsEnding(file))
        {
         string line=FileReadString(file);lineNumber++;if(line=="")continue;
         W33FixedW1Row row;
         if(!Parse(line,row,lineNumber)){FileClose(file);return false;}
         int count=ArraySize(m_rows);
         if(count>0 && row.entry_msc<m_rows[count-1].entry_msc)
           {FileClose(file);return InputFailure("ENTRY_TIME_NOT_SORTED",lineNumber);}
         for(int j=0;j<count;j++)if(m_rows[j].id==row.id)
           {FileClose(file);return InputFailure("DUPLICATE_COHORT_ID",lineNumber);}
         ArrayResize(m_rows,count+1,512);m_rows[count]=row;
        }
      FileClose(file);
      if(ArraySize(m_rows)==0)return InputFailure("EMPTY_COHORT",lineNumber);
      if(FileIsExist(tag+"_fixed_entry_wave1.csv",FILE_COMMON) || FileIsExist(tag+"_fixed_entry_wave1_summary.csv",FILE_COMMON))
        {Print("FIXED_ENTRY_WAVE1_OUTPUT_ALREADY_EXISTS ",tag);ArrayResize(m_rows,0);return false;}
      m_file=FileOpen(tag+"_fixed_entry_wave1.csv",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
      if(m_file==INVALID_HANDLE)return false;
      string outHeader="cohort_id;symbol;direction;rr;outcome;entry_msc;entry_price;sl_price;target_price;volume;initial_risk_money;deadline_msc;activation_msc;activation_status;activation_lag_msc;activation_bid;activation_ask;quote_exit_msc;quote_exit_price;hold_hours;quote_exit_price_r;quote_price_profit;quote_price_profit_r;historical_commission;historical_swap;historical_fee;cost_status;net_cost_proxy;net_cost_proxy_r;native_exit_msc;native_exit_price;native_exit_reason;native_net_cash;native_net_r;exit_msc_residual;exit_price_residual;proxy_cash_minus_native;proxy_r_minus_native;reference_comparison;mfe_price_r;mae_price_r;valid_quote_ticks;invalid_quotes_during_path;nonmonotonic_ticks_global;profit_calculation;execution_scope;mode;mode_name;wave1_peak_price;wave1_peak_known_msc;signal_known_msc;spread_points;extra_buffer_points;source_point;source_tick_size;source_digits;buffer_price;baseline1r_target;wave1_inner_target;wave1_target_group;target_reason;target_placeable";
      FileWriteString(m_file,outHeader+"\r\n");FileFlush(m_file);m_enabled=true;
      Print("FIXED_ENTRY_WAVE1_OPEN rows=",ArraySize(m_rows)," mode=",W33FixedW1ModeName(mode)," source=",cohortCSV," orders_sent=0");
      return true;
     }
   void Tick(const MqlTick &tick)
     {
      if(!m_enabled || m_file==INVALID_HANDLE)return;
      m_total_ticks++;
      if(tick.time_msc<=0 || !MathIsValidNumber(tick.bid) || !MathIsValidNumber(tick.ask) || tick.bid<=0 || tick.ask<tick.bid)
        {m_invalid_ticks++;return;}
      if(m_last_msc>tick.time_msc){m_nonmonotonic_ticks++;return;}
      if(m_first_msc==0)m_first_msc=tick.time_msc;
      m_last_msc=tick.time_msc;
      while(m_cursor<ArraySize(m_rows) && m_rows[m_cursor].entry_msc<=tick.time_msc)
        {
         m_rows[m_cursor].started=true;m_rows[m_cursor].activation_msc=tick.time_msc;
         m_rows[m_cursor].activation_bid=tick.bid;m_rows[m_cursor].activation_ask=tick.ask;
         m_rows[m_cursor].invalid_at_activation=m_invalid_ticks;
         if(!m_rows[m_cursor].target_placeable)
           {
            m_rows[m_cursor].done=true;m_rows[m_cursor].outcome="NOT_PLACEABLE_TARGET";
            m_started++;m_unplaceable++;Write(m_cursor,"NOT_PLACEABLE_TARGET",0,0);m_cursor++;continue;
           }
         int count=ArraySize(m_active);ArrayResize(m_active,count+1,16);m_active[count]=m_cursor;
         m_started++;m_cursor++;
        }
      for(int j=ArraySize(m_active)-1;j>=0;j--)
        {
         int i=m_active[j];int direction=m_rows[i].direction;
         double quote=direction>0?tick.bid:tick.ask;
         double movement=direction*(quote-m_rows[i].entry)/(direction*(m_rows[i].entry-m_rows[i].sl));
         m_rows[i].mfe_r=MathMax(m_rows[i].mfe_r,movement);
         m_rows[i].mae_r=MathMax(m_rows[i].mae_r,-movement);
         m_rows[i].last_bid=tick.bid;m_rows[i].last_ask=tick.ask;m_rows[i].valid_ticks++;
         string hit=W33FixedW1Hit(direction,quote,m_rows[i].sl,m_rows[i].target,tick.time_msc,m_rows[i].deadline_msc);
         if(hit=="")continue;
         m_rows[i].done=true;m_rows[i].outcome=hit;m_rows[i].exit_msc=tick.time_msc;m_closed++;
         Write(i,hit,tick.time_msc,quote);
         int last=ArraySize(m_active)-1;m_active[j]=m_active[last];ArrayResize(m_active,last);
        }
     }
   void Close(void)
     {
      if(m_file==INVALID_HANDLE){m_enabled=false;return;}
      for(int i=0;i<ArraySize(m_rows);i++)if(!m_rows[i].done)
        {
         string reason=m_rows[i].started?"CENSORED_AT_STOP":"CENSORED_UNSTARTED";
         if(m_rows[i].started)m_censored++;else m_unstarted++;
         Write(i,reason,0,0);m_rows[i].done=true;
        }
      FileClose(m_file);m_file=INVALID_HANDLE;m_enabled=false;
      int summary=FileOpen(m_tag+"_fixed_entry_wave1_summary.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,';',CP_UTF8);
      if(summary!=INVALID_HANDLE)
        {
         FileWrite(summary,"parameter","value");FileWrite(summary,"schema","FIXED_ENTRY_WAVE1_QUOTES_V1");
         FileWrite(summary,"source_csv",m_source);FileWrite(summary,"mode",m_mode);FileWrite(summary,"mode_name",W33FixedW1ModeName(m_mode));
         FileWrite(summary,"cohort_rows",ArraySize(m_rows));FileWrite(summary,"started",m_started);
         FileWrite(summary,"closed",m_closed);FileWrite(summary,"unstarted_censored",m_unstarted);
         FileWrite(summary,"active_censored",m_censored);FileWrite(summary,"target_unplaceable",m_unplaceable);FileWrite(summary,"profit_calc_failures",m_profit_errors);
         FileWrite(summary,"observed_ticks",m_total_ticks);FileWrite(summary,"first_valid_tick_msc",m_first_msc);FileWrite(summary,"last_valid_tick_msc",m_last_msc);
         FileWrite(summary,"invalid_quote_ticks",m_invalid_ticks);FileWrite(summary,"nonmonotonic_ticks",m_nonmonotonic_ticks);
         FileWrite(summary,"orders_sent_by_observer",0);
         FileWrite(summary,"scope","OBSERVED_QUOTE_PATH|HISTORICAL_COST_PROXY|NOT_NATIVE_BROKER_FILL_PNL");
         FileClose(summary);
        }
      Print("FIXED_ENTRY_WAVE1_SUMMARY rows=",ArraySize(m_rows)," started=",m_started," closed=",m_closed,
            " censored=",m_censored+m_unstarted," not_placeable=",m_unplaceable," profit_errors=",m_profit_errors," orders_sent=0");
     }
  };
#endif
