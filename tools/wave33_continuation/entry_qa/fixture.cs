// Synthetic clock in seconds from a fixed hour. Stub history and receipt only.
using System;
using System.Collections.Generic;
using System.Linq;
public class Replay {
    struct MqlRates { public int time,high,low,close; }
    int[] g_frames={3600,900,300,60},g_lastOpen={3600,3600,3600,3600};
    int _Symbol=1,clock;
    bool g_h1_wait_source_ready=true;
    int g_h1_wait_source_open=3600;
    Replay g_htf;
    bool CurrentAt(int t){return true;}
    int TimeCurrent(){return clock;}
    int PeriodSeconds(int f){return f;}
    int ArraySize(Array a){return a.Length;}
    string fault;
    int iTime(int symbol,int f,int shift){
        if(f==300 && fault=="no_open")return 0;
        return clock/f*f;
    }
    int[] tape;
    int CopyRates(int symbol,int f,int start,int end,ref MqlRates[] bars){
        string tf=f==300?"m5":f==60?"m1":"other";
        if(fault==tf+"_fail")return -1;
        var batch=new List<MqlRates>();
        for(int t=start;t<=end;t+=f){
            if(t<3600)throw new Exception("unexpected warmup");
            // Forming bar is present with sentinel prices. FeedClosed must ignore it.
            var a=t+f>end ? new int[]{-99999} : tape.Skip((t-3600)/60).Take(f/60).ToArray();
            batch.Add(new MqlRates{time=t,high=a.Max(),low=a.Min(),close=a.Last()});
        }
        if(fault==tf+"_zero")batch.Clear();
        if(fault==tf+"_recent")batch=batch.Skip(1).ToList();
        if(fault==tf+"_old")batch=batch.Take(1).ToList();
        if(fault==tf+"_dup")batch.Insert(0,batch[0]);
        bars=batch.ToArray();
        return bars.Length;
    }
    Dictionary<int,List<MqlRates>> received=new Dictionary<int,List<MqlRates>>();
    void Dispatch(int tf,MqlRates bar,int knownAt){
        if(!received.ContainsKey(tf))received[tf]=new List<MqlRates>();
        var bars=received[tf];int n=bars.Count;
        bool ok=Accept(tf,bar,knownAt,bars,n);
        if(ok)bars.Add(bar);
        Console.WriteLine(String.Join(",",knownAt,tf,bar.time,bar.high,bar.low,bar.close,ok?1:0));
    }
    public static void Run(int[] data,int[] times,string[] faults,int from){
        var r=new Replay();
        r.tape=data;r.g_htf=r;r.g_lastOpen[3]+=from*60;r.g_lastOpen[2]+=from/5*300;
        for(int i=0;i<times.Length;i++){
            r.clock=3600+times[i];r.fault=faults[i];r.FeedClosed();
            Console.WriteLine(String.Join(",",r.clock,0,r.g_lastOpen[2],r.g_lastOpen[3],r.BothSourcesCurrent(r.clock)?1:0,0,0));
        }
    }
