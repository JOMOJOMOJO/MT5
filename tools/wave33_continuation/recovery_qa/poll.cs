// R06 translator appends W33SortClosedBars, FeedClosed through dispatch,
// the series monotonic guard, and BothSourcesCurrent. Synthetic clocks only.
using System;
using System.Collections.Generic;
using System.Linq;
public class Poll20 {
    struct MqlRates { public int time,high,low,close; }
    int[] g_frames={3600,900,300,60}, g_lastOpen={32400,35100,35700,35880};
    int _Symbol=1,clock;
    bool g_h1_wait_source_ready=true;
    int g_h1_wait_source_open;
    Poll20 g_htf;
    bool CurrentAt(int t){return true;}
    int TimeCurrent(){return clock;}
    int PeriodSeconds(int tf){return tf;}
    int ArraySize(Array a){return a.Length;}
    Dictionary<int,int[]> window=new Dictionary<int,int[]>();
    Dictionary<int,List<MqlRates>> seen=new Dictionary<int,List<MqlRates>>();
    int iTime(int symbol,int tf,int shift){return window[tf][1];}
    int CopyRates(int symbol,int tf,int start,int end,ref MqlRates[] bars){
        int[] x=window[tf];
        if(x[2]<0)return -1;
        List<MqlRates> received=new List<MqlRates>();
        for(int i=3;i<x.Length;i+=4)
            if(x[i]>=start && x[i]<=end)
                received.Add(new MqlRates{time=x[i],high=x[i+1],low=x[i+2],close=x[i+3]});
        bars=received.ToArray();
        return bars.Length;
    }
    void Dispatch(int tf,MqlRates b,int now){
        if(!seen.ContainsKey(tf))seen[tf]=new List<MqlRates>();
        var list=seen[tf];
        bool ok=Accept(tf,b,now,list,list.Count);
        if(ok)list.Add(b);
        Console.WriteLine(String.Join(",",clock,tf,b.time,b.high,b.low,b.close,ok?1:0));
    }
    public static void Run(string input){
        foreach(string scenario in input.Trim().Split('\n')){
            var state=new Poll20();
            state.g_htf=state;
            int processed=-1;
            Console.WriteLine("#");
            foreach(string tick in scenario.Split('|')){
                var chunks=tick.Split('/');
                state.clock=int.Parse(chunks[0]);
                int minute=state.clock/60;
                bool poll=processed!=minute;
                if(poll){
                    state.g_h1_wait_source_open=state.clock/3600*3600;
                    foreach(var part in chunks.Skip(1)){
                        var data=part.Split(',').Select(int.Parse).ToArray();
                        state.window[data[0]]=data;
                    }
                    state.FeedClosed();
                    processed=state.BothSourcesCurrent(state.clock)?minute:-1;
                }
                Console.WriteLine(state.clock+",0,"+String.Join(",",state.g_lastOpen)+","+(poll?1:0));
            }
        }
    }
