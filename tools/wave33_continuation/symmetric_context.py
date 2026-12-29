"""Wave33: direction-symmetric, entry-known H1/H4 context for fixed 1R trades."""
import sys
import json
from pathlib import Path
import pandas as pd
import numpy as np
from scipy.stats import fisher_exact, false_discovery_control
from apex_after_one_r import ROOT, COMMON, SOURCE
from native_ema import sha
from ema_entry_quality import signals, FMT

RUNS=ROOT/"reports/backtest/runs"
BOTH=RUNS/"wave33_both_1r_20261228"
OLD=RUNS/"wave33_ema5r_20261226/w33er_fixed_cf5ca4b7"
PART=BOTH/"w33both_3f51ce28"
OUT=ROOT/"reports/backtest/analysis/wave33_symmetric_20261229"
PERIODS={"prior":OLD, "recent":SOURCE, "partial":PART}


def trades(label,folder):
    if label=="prior":
        d=pd.read_csv(folder/"trades.csv",sep=";")
        d["at"]=pd.to_datetime(d.entry_ms,unit="ms")
        d["profit"]=d.net_cents/100
        d["tp"]=d.kind.eq("TP").astype(int)
        d["side"]=d.side.map({"long":"buy","short":"sell"})
        assert (d.runner==0).all()
    else:
        path={"recent":BOTH/"baseline_positions.csv","partial":PART/"partial/positions.csv"}.get(label)
        if path is None: path=folder.parent/"both_positions.csv"
        d=pd.read_csv(path)
        d["at"]=pd.to_datetime(d["at"],format="mixed")
    if label in PERIODS:
        n,net={"prior":(400,-1754.36),"recent":(467,-956.05),"partial":(313,-18.96)}[label]
        assert len(d)==n and round(d.profit.sum(),2)==net
    assert d.setup.is_unique and set(d.side)=={"buy","sell"}
    return d


def candles(m,period):
    f=m.resample(period,label="right",closed="left").agg(
        dict(high="max",low="min",close="last",known_at="max")).dropna()
    f["known_at"]=f.known_at.where(f.known_at>=f.index,f.index)
    assert f.known_at.is_monotonic_increasing
    c=f.close.shift()
    f["atr"]=(np.maximum(c,f.high)-np.minimum(c,f.low)).rolling(14).mean()
    f["ema"]=f.close.ewm(span=20,adjust=False).mean().diff(3)
    # A strict 2+2 swing is known only on the close of the second right-hand bar.
    for k,sign in [("high",1),("low",-1)]:
        v=f[k]*sign
        confirmed=pd.concat([v.shift(2)>v.shift(i) for i in [0,1,3,4]],axis=1).all(axis=1)
        x=f[k].shift(2).loc[confirmed]
        for j in [0,1]:
            f[k+str(j)]=x.shift(j).reindex(f.index).ffill()
        f[k+"_i"]=pd.Series(np.arange(len(f))-2,index=f.index).where(confirmed).ffill()
        f[k+"_j"]=pd.Series((np.flatnonzero(confirmed)-2),index=x.index).shift().reindex(f.index).ffill()
        f[k+"_dir"]=np.sign(f[k+"0"]-f[k+"1"])
    f["dir"]=np.where(f.high_dir==f.low_dir,f.high_dir,0.)
    f.loc[f.low_dir.isna() | f.high_dir.isna(),"dir"]=np.nan
    f["age"]=f.groupby(f.dir.ne(f.dir.shift()).cumsum()).cumcount()+1
    f["prev_trend"]=f.dir.where(f.dir.abs()==1).ffill()
    return f


def context(frame,when,origin,d,peak,start_price):
    # Orient a short by mirroring price. A directional high is a physical low for a short.
    end=frame.known_at.searchsorted(when,side="right")
    start=frame.known_at.searchsorted(origin,side="right")
    if not end:return {"state":"missing"}
    b=frame.iloc[end-1]
    assert b.known_at<=when
    s,r=("low","high") if d==1 else ("high","low")
    out=dict(end=frame.index[end-1],known=b.known_at,ema=int(b.ema*d>0) if end>=23 else np.nan)
    if pd.isna(b.dir):
        return dict(out,state="missing")
    # The two mixed states are different: contracting versus expanding swing range.
    trend=b.dir*d
    state="aligned" if trend==1 else "opposed" if trend==-1 else (
        "contract" if b.high_dir<0 and b.low_dir>0 else
        "expand" if b.high_dir>0 and b.low_dir<0 else "equal")
    out.update(state=state,aligned=int(trend==1),neutral=int(trend==0),age=b.age,
               turning=int(trend==0 and b.prev_trend*d==-1 and b[s+"_dir"]*d>0),
               early=int(trend==1 and b.age<=4),middle=int(trend==1 and 4<b.age<=12),
               late=int(trend==1 and b.age>12),
               pullback=int(trend==1 and d*b[s+"0"]<d*b.close<d*frame.close.iloc[max(end-4,0)]))
    if not pd.isna(b.atr) and b.atr>0:
        for name,k,sign in [("double_reversal",s,-d),("double_barrier",r,d)]:
            i,j=int(b[k+"_j"]),int(b[k+"_i"])
            assert 0<=i<j<end-2
            between=frame.iloc[i+1:j]
            reaction=(min(b[k+"0"],b[k+"1"])-between.low.min() if sign>0 else
                      between.high.max()-max(b[k+"0"],b[k+"1"]))
            out[name]=int(abs(b[k+"0"]-b[k+"1"])<=.25*b.atr and reaction>=.5*b.atr)
    if start:
        before=frame.iloc[start-1]
        if pd.notna(before.dir):
            out["start_state"]=before.dir*d
            out["new_turn"]=int(before.dir*d!=1 and trend==1)
            level=before[r+"0"]
            out["level"]=level
            out["w1_beyond"]=int(d*(start_price-level)<=0 and d*(peak-level)>0)
            out["w1_in_pullback"]=int(before.dir*d==1 and d*before[s+"0"]<d*start_price<d*level)
            if pd.notna(before.atr):
                out["retraced_start"]=int(out["w1_in_pullback"] and
                    d*(level-start_price)>=.5*before.atr and d*(before.close-start_price)>0)
    return out


def extract(label,folder):
    data=trades(label,folder)
    events=signals(COMMON/(folder.name+"_events.csv"),set(data.setup))
    source=COMMON/(folder.name+"_lower_bars.csv")
    if label=="prior":
        assert sha(source)==json.loads((folder/"native.json").read_text(encoding="utf8"))["lower_sha256"]
    if label=="recent":
        meta=RUNS/"wave33_ema5r_20261228/w33er_only_a69d81ad/native.json"
        assert sha(source)==json.loads(meta.read_text(encoding="utf8"))["lower_sha256"]
    m=pd.read_csv(source,sep=";",usecols=["bar_time","known_at","high","low","close"])
    m.index=pd.to_datetime(m.pop("bar_time"),format=FMT)
    m["known_at"]=pd.to_datetime(m.known_at,format=FMT)
    assert m.index.is_unique and m.index.is_monotonic_increasing and (m.known_at>m.index).all()
    days=m.index.normalize().nunique()
    frames={k:candles(m,k[1]+"h") for k in ["h1","h4"]}
    result=[]
    for t in data.itertuples():
        e=events[t.setup]
        now=pd.Timestamp(e["event_at"].replace(".","-"))
        origin=pd.Timestamp(e["wave1_start_time"].replace(".","-"))
        assert origin<now<=t.at and (t.at-now).total_seconds()<60
        assert all(e[k] and e[k]<=e["event_at"] for k in ["signal_known_at","wave1_start_known_at","wave1_peak_known_at","wave2_extreme_known_at"])
        d=1 if t.side=="buy" else -1
        assert e["direction"]==("LONG" if d==1 else "SHORT")
        row=dict(sample=label,days=days,setup=t.setup,at=t.at,side=t.side,net_r=t.net_r,usd=t.profit,
                 tp=t.tp,year=t.at.year-(label!="prior" and t.at.month<12),mode=e["lower_recognition"],
                 signal=now,origin=origin,actual_h1=e["h1_direction"],
                 delay=(now-pd.Timestamp(e["wave2_extreme_time"].replace(".","-"))).total_seconds()/60)
        for k,frame in frames.items():
            ctx=context(frame,now,origin,d,float(e["wave1_peak_price"]),float(e["wave1_start_price"]))
            row.update({k+"_"+key:value for key,value in ctx.items()})
        result.append(row)
    df=pd.DataFrame(result)
    print(label,len(df),pd.crosstab(df.actual_h1,df.h1_state).to_string(),flush=True)
    df.to_csv(OUT/(label+".csv"),index=False)
    return df

def compare(samples):
    summary,tests,years=[],[],[]
    for label,df in samples.items():
        assert len(df)==df.setup.nunique()
        same=df.h1_state.map({"aligned":"WITH_H1","opposed":"AGAINST_H1"}).fillna("H1_RANGE")
        assert (same==df.actual_h1).all()
        masks={"all":pd.Series(True,index=df.index)}
        for tf in ("h1","h4"):
            for k in ("aligned","neutral","turning","new_turn","early","middle","late",
                      "pullback","w1_in_pullback","retraced_start","w1_beyond","double_reversal","double_barrier","ema"):
                masks[tf+"_"+k]=df[tf+"_"+k].astype("boolean")
            for k in ("contract","expand","opposed"):
                masks[tf+"_"+k]=(df[tf+"_state"]==k).where(df[tf+"_state"]!="missing").astype("boolean")
        for k in ["aligned","neutral","ema"]:
            masks["both_"+k]=masks["h1_"+k]&masks["h4_"+k]
        masks["h4_with_h1_neutral"]=masks["h4_aligned"]&masks["h1_neutral"]
        masks["h1_with_h4_neutral"]=masks["h1_aligned"]&masks["h4_neutral"]
        masks["early8"]=df.delay<=8
        masks["h1_neutral_early8"]=masks["early8"]&masks["h1_neutral"]
        for name,mask in masks.items():
            g=df[mask.fillna(False)]
            other=df[(~mask).fillna(False)]
            if len(other) and len(g):
                table=[[(a.tp==1).sum(),(a.tp==0).sum()] for a in [g,other]]
                tests.append(dict(sample=label,feature=name,p=fisher_exact(table).pvalue,
                                  versus_rest_pp=100*(g.tp.mean()-other.tp.mean())))
            for side,v in [("both",g),*g.groupby("side")]:
                if v.empty: continue
                money=v.usd
                summary.append(dict(sample=label,feature=name,side=side,n=len(v),tp=int(v.tp.sum()),
                    rate=v.tp.mean()*100,wins=int((money>0).sum()),mean_r=v.net_r.mean(),
                    net=money.sum(),pf=money[money>0].sum()/-money[money<0].sum() if (money<0).any() else None,
                    stress_r=v.net_r.mean()-.01,days=int(df.days.iloc[0]),per_day=len(v)/df.days.iloc[0],
                    skipped_tp=other.tp.sum() if side=="both" else None,
                    skipped_miss=len(other)-other.tp.sum() if side=="both" else None,
                    missing=int(mask.isna().sum()) if side=="both" else None))
            for y in sorted(df.year.unique()):
                v=g[g.year==y]
                years.append(dict(sample=label,year_start=y,feature=name,n=len(v),tp=v.tp.sum(),
                                  buy=len(v[v.side=="buy"]),sell=len(v[v.side=="sell"]),
                                  rate=v.tp.mean()*100,net=v.usd.sum(),mean_r=v.net_r.mean()))
    tests=pd.DataFrame(tests)
    tests["q"]=tests.groupby("sample").p.transform(lambda v:false_discovery_control(v))
    for filename,table in [("summary",summary),("tests",tests),("years",years)]:
        pd.DataFrame(table).to_csv(OUT/(filename+".csv"),index=False,float_format="%.6f")


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    sources=PERIODS.copy()
    if "--symmetric" in sys.argv:
        sources["symmetric"]=Path(sys.argv[sys.argv.index("--symmetric")+1])
    samples={}
    for label,folder in sources.items():
        file=OUT/(label+".csv")
        samples[label]=pd.read_csv(file) if "--reuse" in sys.argv and file.exists() else extract(label,folder)
    compare(samples)
