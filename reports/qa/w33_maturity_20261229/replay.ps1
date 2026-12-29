# Compile the numerical MQL functions with C# stubs, then feed the recorded M1 prefix
# and the executable signal snapshots. This does not simulate replacement trades.
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../../..").Path
$path=Join-Path $root 'mql/Include/Wave33Visual/MaturityFilter.mqh'
$common=Join-Path $env:APPDATA 'MetaQuotes/Terminal/Common/Files'
$text=Get-Content -LiteralPath $path -Encoding UTF8 -Raw
$body=$text.Substring($text.IndexOf('struct W33MaturityHour')).Replace('#endif','')
$body=$body.Replace('long start,known;','public long start,known;').Replace('double high,low,close;','public double high,low,close;')
$body=$body.Replace('long elapsed,last_known;','public long elapsed,last_known;').Replace('double progress,edge,level,atr;','public double progress,edge,level,atr;').Replace('bool available_a,available_b,late_weak,beyond;','public bool available_a,available_b,late_weak,beyond;')
$body=$body.Replace('W33MaturityHour g_maturity_hours[];', 'W33MaturityHour[] g_maturity_hours=new W33MaturityHour[0];')
$body=$body.Replace('const ','').Replace('&bar','bar').Replace('&hours[]','[] hours').Replace('&r)','r)').Replace('datetime','long')
$body=$body.Replace('&r,','r,').Replace('ZeroMemory(r);','r=new W33MaturityObservation();').Replace('MathMax','Math.Max').Replace('MathMin','Math.Min')
$body=$body.Replace('ArrayResize(g_maturity_hours,n+1,512);','if(n==g_maturity_hours.Length)Array.Resize(ref g_maturity_hours,n+512);used++;')
Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Globalization;
public class MaturityReplay {
    int used;
    int ArraySize(W33MaturityHour[] a){return a==g_maturity_hours?used:a.Length;}
    struct MqlRates { public long time; public double high,low,close; }
    bool MathIsValidNumber(double x){return !double.IsNaN(x)&&!double.IsInfinity(x);}
    $body
    static double Num(string x){return double.Parse(x,CultureInfo.InvariantCulture);}
    static long Sec(string x){return (DateTime.ParseExact(x,"yyyy.MM.dd HH:mm:ss",CultureInfo.InvariantCulture).Ticks-621355968000000000L)/10000000L;}
    void Check(bool ok){if(!ok)throw new Exception("Replay mismatch");}
    public string Run(string bars,string[] lines){
        int n=0,a=0,b=0,both=0;
        var h=new W33MaturityHour[24];
        for(int i=0;i<24;i++){h[i].known=1000+i;h[i].high=102;h[i].low=98;h[i].close=100;}
        foreach(int d in new int[]{1,-1}){
            var eq=W33MeasureMaturity(h,d,1023,1200,1680,100+3*d,100,100+d);
            Check(eq.available_a && eq.available_b && !eq.late_weak && !eq.beyond);
            var slow=W33MeasureMaturity(h,d,1023,1200,1681,100+3*d,100,100+d);
            Check(slow.late_weak && W33MaturityDecision(0,slow)==0 && W33MaturityDecision(1,slow)==1);
            var fast=W33MeasureMaturity(h,d,1023,1200,1681,100+4*d,100,100+2*d);
            Check(!fast.late_weak && fast.beyond && W33MaturityDecision(1,fast)==0 && W33MaturityDecision(2,fast)==2);
            var missing=W33MeasureMaturity(h,d,1022,0,1681,100+4*d,100,100+2*d);
            Check(!missing.available_a && !missing.available_b && W33MaturityDecision(2,missing)==0);
            Check(W33MaturityDecision(3,slow)==1 && W33MaturityDecision(3,fast)==0);
            Check(W33MaturityLocation(missing,d,100)==0 && !W33SkipInside(3,missing,1));
            Check(W33MaturityLocation(fast,d,double.NaN)==0 && !W33SkipInside(3,fast,0));
            Check(W33MaturityLocation(fast,d,fast.level)==2 && !W33SkipInside(3,fast,2));
            Check(W33MaturityLocation(fast,d,fast.level+d*.01)==3 && !W33SkipInside(3,fast,3));
            Check(W33MaturityLocation(fast,d,fast.level-d*.01)==1 && W33SkipInside(3,fast,1));
            Check(!W33SkipInside(3,eq,1) && !W33SkipInside(1,fast,1) && !W33SkipInside(2,fast,1));
            // Poison the next H1 observation. It is closed after origin, before signal.
            var future=new W33MaturityHour[25];
            Array.Copy(h,future,24);
            future[24]=new W33MaturityHour{known=1024,high=9000,low=1,close=2};
            var unchanged=W33MeasureMaturity(future,d,1023,1200,1681,100+4*d,100,100+2*d);
            Check(unchanged.last_known==1023 && unchanged.level==fast.level && unchanged.atr==fast.atr && unchanged.beyond);
        }
        using(var stream=new StreamReader(bars)){
            stream.ReadLine();
            string next=stream.ReadLine();
            foreach(string line in lines){
                var v=line.Split(',');
                long now=long.Parse(v[3]);
                while(next!=null){
                    var f=next.Split(';');
                    long known=Sec(f[4]);
                    if(known>now)break;
                    W33MaturityBar(new MqlRates{time=Sec(f[2]),high=Num(f[6]),low=Num(f[7]),close=Num(f[8])},known);
                    next=stream.ReadLine();
                }
                var r=W33MeasureMaturity(g_maturity_hours,int.Parse(v[0]),long.Parse(v[1]),long.Parse(v[2]),now,Num(v[4]),Num(v[5]),Num(v[6]));
                Check(r.available_a && r.available_b && r.last_known<=long.Parse(v[1]));
                Check(Math.Abs(r.progress-Num(v[7]))<1e-9 && Math.Abs(r.edge-Num(v[8]))<1e-9);
                bool weak=Num(v[9])>8 && Num(v[7])<=1.0/3+1e-10, beyond=Num(v[8])>.25;
                Check(r.late_weak==weak && r.beyond==beyond && W33MaturityDecision(0,r)==0);
                Check(W33MaturityDecision(1,r)==(weak?1:0) && W33MaturityDecision(2,r)==(weak?1:beyond?2:0));
                n++;if(weak)a++;if(beyond)b++;if(weak&&beyond)both++;
            }
        }
        Check(n==740 && a==171 && b==156 && both==44);
        return "PASS boundaries on both sides; matched "+n+" decisions; A="+a+", B="+b+", overlap="+both+", A+B="+(a+b-both);
    }
}
"@
Push-Location $root
try {
    $signals=@'
import sys,csv
from datetime import datetime,timezone
sys.path.insert(0,"tools/wave33_continuation")
from ema_entry_quality import signals,FMT
from apex_after_one_r import COMMON
with open("reports/backtest/analysis/wave33_maturity_20261229/features.csv",encoding="utf8") as f:
    rows=list(csv.DictReader(f))
events=signals(COMMON/"w33both_8560fc01_events.csv",{r["setup"] for r in rows})
for r in rows:
    e=events[r["setup"]]
    seconds=[int(datetime.strptime(e[x],FMT).replace(tzinfo=timezone.utc).timestamp()) for x in
             ["wave1_start_time","wave2_extreme_time","event_at"]]
    print(1 if e["direction"]=="LONG" else -1,*seconds,e["wave1_peak_price"],e["wave2_extreme_price"],e["entry_price"],
          r["progress"],r["prior_edge_atr"],r["delay"],sep=",")
'@ | python -B -
    if($LASTEXITCODE -ne 0){throw 'signal extraction failed'}
    (New-Object MaturityReplay).Run("$common/w33both_8560fc01_lower_bars.csv",$signals)
} finally {Pop-Location}
