// Offline adapter, no terminal calls. Methods at SOURCE are translated by replay.py.
using System;
using System.Collections.Generic;
public class DeadlineModel {
    const int POSITION_IDENTIFIER=1, POSITION_MAGIC=2, POSITION_TYPE=3, POSITION_TYPE_BUY=0,
        POSITION_SYMBOL=4, POSITION_VOLUME=5, POSITION_SL=6, SYMBOL_TRADE_TICK_SIZE=7,
        SYMBOL_FILLING_MODE=8, SYMBOL_FILLING_FOK=1, SYMBOL_FILLING_IOC=2,
        ORDER_FILLING_FOK=0, ORDER_FILLING_IOC=1, ORDER_FILLING_RETURN=2,
        TRADE_ACTION_DEAL=1, TRADE_ACTION_REMOVE=2, TRADE_ACTION_SLTP=3,
        ORDER_TYPE_SELL=1, ORDER_TYPE_BUY=0, ORDER_VOLUME_INITIAL=0, ORDER_VOLUME_CURRENT=1,
        ORDER_STATE=0, ORDER_STATE_FILLED=1, ORDER_STATE_CANCELED=2,
        ORDER_STATE_REJECTED=3, ORDER_STATE_EXPIRED=4,
        DEAL_ENTRY_IN=0, DEAL_ENTRY_OUT=1, DEAL_ENTRY_OUT_BY=3,
        TRADE_RETCODE_DONE=10009, TRADE_RETCODE_DONE_PARTIAL=10010,
        TRADE_RETCODE_PLACED=10008, TRADE_RETCODE_NO_CHANGES=10025;
    readonly bool InpEnableTesterOrders=true;
    const int InpMagic=33, InpDeviationPoints=5;
    const double InpMaxHoldHours=24, _Point=.01;
    const string _Symbol="S";
    const long D=100000000;
    class Record {
        public int position_id, direction=1, day_close_order, day_close_request_id, entry_order_ticket,
            day_sl_request_id=0;
        public long day_first_fill_msc=D-86400000, day_sl_sent_at=0, day_next_retry;
        public bool day_close_pending, day_sl_pending, request_pending=false;
        public double day_sl_target=0, sl_price, day_close_prior_exit, exit_volume, filled_volume=1;
        public string day_close_reason,exit_reason="";
        public Record setup {get{return this;}}
        public Record scale,opposite;
    }
    class MqlTradeRequest {
        public int action,order,magic,type,position,deviation,type_filling;
        public string comment,symbol;
        public double volume,price;
    }
    class MqlTradeResult {public int order,request_id,retcode; public string comment=""; }
    class MqlTradeCheckResult {public string comment="";}
    class MqlTick {public long time_msc; public double bid=1,ask=2;}
    Record[] g_records;
    Record r;
    int g_last_fill_record=1,live=1, id=42, magic=33, nextOrder=80, sends,cancels,checks,
        response=10009,historyState=1;
    double executed=1,lastVolume;
    bool hasTick=true, entryActive, working,history=true,valid=true,sendOK=true,selectOK=true;
    long now=D;
    List<string> log=new List<string>();
    public DeadlineModel(){
        r=new Record{position_id=42,scale=new Record(),opposite=new Record()};
        g_records=new[]{new Record(),r};
    }
    long TimeCurrent(){return now/1000;}
    bool TesterExecutionContext(){return true;}
    bool DayTradeWeekendDue(){return false;}
    string DayTradeTimeReason(){return "TIME_LIMIT_24H";}
    int ArraySize(Record[] arr){return arr.Length;}
    int PositionsTotal(){return live;}
    int PositionGetTicket(int i){return i==0?17:0;}
    int PositionGetInteger(int k){return k==POSITION_IDENTIFIER?id:k==POSITION_MAGIC?magic:0;}
    string PositionGetString(int k){return _Symbol;}
    double PositionGetDouble(int k){return k==POSITION_VOLUME?1-r.exit_volume:0;}
    bool PositionSelectByTicket(int t){return selectOK && t==17 && live>0;}
    bool SymbolInfoTick(string s,MqlTick t){t.time_msc=now;return hasTick;}
    double SymbolInfoDouble(string s,int k){return .01;}
    int SymbolInfoInteger(string s,int k){return 1;}
    bool OrderSelect(int t){return t==90?entryActive:working;}
    bool HistoryOrderSelect(int t){return history && t>0;}
    int HistoryOrderGetInteger(int t,int k){return historyState;}
    double HistoryOrderGetDouble(int t,int k){return k==ORDER_VOLUME_INITIAL?1:1-executed;}
    double HalfExecutionTolerance(int i){return .005;}
    void DayTradeDrawSL(int i,double old){}
    void DayTradeRegisterClose(int i,int t){}
    void DayTradeEnsureState(int i){}
    void DayTradeEvent(int i,string name,string reason){log.Add(name);}
    bool OrderCheck(MqlTradeRequest q,MqlTradeCheckResult result){checks++;return valid;}
    bool OrderSend(MqlTradeRequest q,MqlTradeResult v){
        if(q.action==TRADE_ACTION_REMOVE){cancels++;v.retcode=response;return sendOK;}
        sends++; v.request_id=sends; v.order=nextOrder; v.retcode=response;
        lastVolume=q.volume;
        return sendOK;
    }
    // SOURCE
    void Tick(long offset){
        now=D+offset;
        int first=0,limit=0;
        TickPositionRange(ref first,ref limit);
        if(first<limit){DayTradeReconcile(first,limit);ManageDayTradeTimeExits(first,limit);}
    }
    void Callback(int order,int code,int request=1){
        DayTradeRequestResult(new MqlTradeRequest{action=TRADE_ACTION_DEAL},
          new MqlTradeResult{order=order,retcode=code,request_id=request});
    }
    void Fill(double v){
        r.exit_volume+=v;
        if(r.exit_volume>=1)live=0;
        DayTradeAfterDeal(1,DEAL_ENTRY_OUT);
    }
    static List<string> results;
    void Check(string name,bool ok){
        if(!ok)throw new Exception(name+" "+string.Join("/",log));
        results.Add(name+","+sends+","+checks+","+cancels+","+r.day_close_pending+","+r.day_close_order+","+string.Join("|",log));
    }
    public static string[] Run(){
        results=new List<string>{"case,sends,checks,cancels,pending,order,trace"};
        var m=new DeadlineModel();
        m.Tick(-1);m.Tick(0);m.Check("boundary",m.sends==1&&m.r.day_close_pending);
        m=new DeadlineModel();m.Tick(-10);m.hasTick=false;m.Tick(0);m.hasTick=true;
        m.Tick(86400000);m.Check("first_after_gap",m.sends==1);
        m=new DeadlineModel();m.live=0;m.Tick(0);m.Check("protective_already_closed",m.sends==0);
        m=new DeadlineModel();m.g_last_fill_record=0;m.Tick(0);m.Check("stale_index_fallback",m.sends==1);
        m=new DeadlineModel();m.live=2;m.Tick(0);m.Check("multi_fallback",m.sends==1);
        m=new DeadlineModel();m.magic=34;m.Tick(0);m.Check("wrong_owner",m.sends==0);
        m=new DeadlineModel();m.selectOK=false;m.Tick(0);m.selectOK=true;m.Tick(1);m.Check("reselect",m.sends==1);
        m=new DeadlineModel();m.valid=false;m.Tick(999);m.valid=true;m.Tick(1999);m.Tick(2000);
        m.Check("check_failed_second_clock",m.sends==1&&m.checks==2);
        m=new DeadlineModel();m.response=10018;m.Tick(758);m.response=10009;m.Tick(1999);m.Tick(2000);
        m.Check("retcode_retry_1242ms",m.sends==2);
        m=new DeadlineModel();m.sendOK=false;m.Tick(0);m.sendOK=true;m.Tick(1999);m.Tick(2000);
        m.Check("send_failed",m.sends==2);
        m=new DeadlineModel();m.r.entry_order_ticket=90;m.entryActive=true;m.response=10018;
        m.Tick(0);m.Tick(1999);m.Tick(2000);m.entryActive=false;m.response=10009;m.Tick(4000);
        m.Check("cancel_bool_true_rejected",m.cancels==2&&m.sends==1);
        m=new DeadlineModel();m.Tick(0);m.Fill(1);m.Callback(80,10009);m.Tick(5000);
        m.Check("full_before_callback",m.sends==1&&!m.r.day_close_pending);
        m=new DeadlineModel();m.response=10008;m.Tick(0);m.working=true;m.Tick(60000);
        m.Check("placed_still_working",m.sends==1&&m.r.day_close_pending);
        m.Callback(80,10018,99);m.Check("ignore_other_callback",m.r.day_close_pending);
        m.Callback(80,10018);m.Tick(61999);m.Tick(62000);m.Check("callback_reject",m.sends==2);
        m=new DeadlineModel();m.response=10010;m.executed=.4;m.historyState=2;
        m.Tick(0);m.history=false;m.Fill(.4);m.Tick(3000);m.history=true;m.Tick(4000);m.Tick(4999);m.Tick(5000);
        m.Check("partial_history_late",m.sends==2&&m.lastVolume==.6);
        m=new DeadlineModel();m.Tick(0);m.Tick(5000);
        m.Check("history_before_deal",m.sends==1&&m.r.day_close_pending);
        m.Fill(1);m.Tick(6000);m.Check("deal_catches_up",!m.r.day_close_pending&&m.sends==1);
        m=new DeadlineModel();m.nextOrder=0;m.Tick(0);m.Fill(1);m.Tick(60000);
        m.Check("zero_with_full_fill",m.sends==1&&!m.r.day_close_pending);
        m=new DeadlineModel();m.nextOrder=0;m.response=10010;m.executed=.4;m.historyState=2;
        m.Tick(0);m.Fill(.4);m.Callback(0,10010);m.Tick(2000);m.Tick(3600000);
        m.Check("conditional_stall_zero",m.sends==1&&m.r.day_close_pending&&m.r.day_close_order==0);
        m.Callback(80,10010);m.Tick(3600001);m.Tick(3601000);
        m.Check("counterexample_nonzero_callback",m.sends==2&&m.lastVolume==.6);
        m=new DeadlineModel();m.response=10010;m.executed=.4;m.historyState=2;
        m.Tick(0);m.Fill(.4);m.Callback(0,10010);m.Tick(60000);
        m.Check("conditional_stall_overwrite",m.sends==1&&m.r.day_close_pending&&m.r.day_close_order==0);
        return results.ToArray();
    }
}
