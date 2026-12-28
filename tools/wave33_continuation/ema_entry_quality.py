"""Causal short-entry snapshots, v2.09. Offline only. Use M1 records from the same MT5 runs."""
import csv
import json
from collections import Counter
import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, false_discovery_control
from apex_after_one_r import COMMON, ROOT, cents
from native_ema import rows, sha
from ema_prior import SOURCES, read

OUT = ROOT/"reports/backtest/analysis/wave33_entry_quality_20261228"
FMT = "%Y.%m.%d %H:%M:%S"
T = pd.Timestamp
# None means split by the prior period median, without looking at outcomes.
RULES = {
    "progress": 1/3, "delay_min": None, "room_r": 2,
    "body_atr": None, "body_share": .6, "drop3_atr": None, "close_location": .25,
    "wave1_atr": None, "wave1_min": None, "wave1_eff": None,
    "wave2_atr": None, "wave2_min": None, "wave2_eff": None, "retracement": .5,
    "h1_down": .5, "h4_down": .5, "both_down": .5,
    "h1_vol": 1, "h4_vol": 1,
    "inside": .5, "prior_range": .5, "pre_down": .5, "extended": .5,
    "near_low": .5, "near_high": .5, "path_support": .5,
}


def frames(source):
    m = pd.read_csv(source, sep=";", usecols=["bar_time","known_at","open","high","low","close"])
    m.index = pd.to_datetime(m.pop("bar_time"),format=FMT)
    m["known_at"] = pd.to_datetime(m.known_at,format=FMT)
    assert m.index.is_monotonic_increasing and m.index.is_unique and m.known_at.is_monotonic_increasing
    assert (m.known_at>=m.index+pd.Timedelta(minutes=1)).all()
    def aggregate(n):
        b=m.resample(f"{n}min",label="right",closed="left").agg(
            dict(open="first",high="max",low="min",close="last",known_at="max")).dropna()
        b["available"]=b.known_at.where(b.known_at>=b.index,b.index)
        tr=(b.high-b.low).to_numpy()
        c=b.close.shift()
        b["atr"]=np.fmax(tr,np.fmax((b.high-c).abs(),(b.low-c).abs())).rolling(14).mean()
        b["ema"]=b.close.ewm(span=20,adjust=False).mean()
        b["slope"]=b.ema.diff(3)
        b["vol"]=b.atr/b.atr.shift().rolling(60,min_periods=20).median()
        b["er"]=b.close.diff(12).abs()/b.close.diff().abs().rolling(12).sum()
        assert b.available.is_monotonic_increasing
        return b
    return m,aggregate(1),aggregate(5),aggregate(60),aggregate(240)


def signals(path, keys):
    selected={}
    with path.open("rb") as stream:
        names=next(stream).decode("utf-8-sig").strip().split(";")
        filtered=(line.decode("utf8") for line in stream if b';"SIGNAL";' in line)
        for e in csv.DictReader(filtered, fieldnames=names, delimiter=";"):
            if e["event_type"]=="SIGNAL" and e["setup_id"] in keys:
                assert e["setup_id"] not in selected
                selected[e["setup_id"]]=e
    assert selected.keys()==keys
    return selected


def features(label,folder):
    trades=read(folder)
    path=COMMON/(folder.name+"_events.csv")
    source=COMMON/(folder.name+"_lower_bars.csv")
    assert sha(source)==json.loads((folder/"native.json").read_text(encoding="utf8"))["lower_sha256"]
    sig=signals(path,{t["setup"] for t in trades})
    costs=Counter()
    for r in rows(folder/"raw_deals.csv"):
        costs[r["position_id"]]+=cents(r["commission"])+cents(r["fee"])
    m,one,five,h1,h4=frames(source)
    sessions=len(set(m.index.date))
    available={id(b):pd.DatetimeIndex(b.available) for b in (one,five,h1,h4)}
    def past(b,time,n):
        end=available[id(b)].searchsorted(time,side="right")
        return b.iloc[max(end-n,0):end]

    for t in trades:
        e=sig[t["setup"]]
        at=pd.to_datetime(int(t["entry_ms"]),unit="ms")
        now=T(e["event_at"].replace(".","-"))
        assert now<=at and (at-now).total_seconds()<60
        for key in ["signal_known_at","wave1_peak_known_at","wave1_start_known_at","wave2_extreme_known_at"]:
            assert e[key] and e[key]<=e["event_at"],(t["pid"],key,e[key])
        start,peak,pull=[T(e[k].replace(".","-")) for k in ["wave1_start_time","wave1_peak_time","wave2_extreme_time"]]
        a,b,c=[float(e[k]) for k in ["wave1_start_price","wave1_peak_price","wave2_extreme_price"]]
        entry=int(t["entry"])/100
        risk=int(t["risk"])/100
        assert start<peak<=pull<now and a>b and c>b and entry-b>=risk-1e-7
        assert abs(entry-float(e["entry_price"]))<1e-6
        bars=past(one,now,5)
        last=bars.iloc[-1]
        assert bars.index[-1]<=now and last.known_at<=now
        assert bars.index[-1]-pd.Timedelta(minutes=1)==T(e["trigger_bar_time"].replace(".","-"))
        pre=past(h1,start,24)
        hour=past(h1,now,72)
        four=past(h4,now,1).iloc[-1]
        h=hour.iloc[-1]
        m5=past(five,now,1).iloc[-1]
        assert len(pre)==24
        # M5 endpoint timestamps may be bar opens. Use the stored prices, not a later pivot revision.
        def efficiency(start_time,end_time,x,y):
            bars=five.loc[(five.index>start_time+pd.Timedelta(minutes=5)) &
                          (five.index<=end_time) & (five.available<=now),"close"]
            return abs(y-x)/abs(np.diff(np.r_[x,bars.to_numpy(),y])).sum()
        def pivot(frame,col):
            z=frame[col].to_numpy()*(1 if col=="low" else -1)
            return np.array([v for i,v in enumerate(z) if 2<=i<len(z)-2 and
                             v<min(z[i-2:i]) and v<=min(z[i+1:i+3])])*(1 if col=="low" else -1)
        before=past(h1,start,72)
        lows,highs=pivot(before,"low"),pivot(before,"high")
        gap=(b-lows[np.argmin(abs(b-lows))])/pre.atr.iloc[-1] if len(lows) else np.nan
        # Confirmed H1 reaction levels in the path of this short, excluding the 1st-wave low itself.
        floors=pivot(hour,"low")
        hdown=int(h.slope<0)
        fdown=int(four.slope<0)
        hit=int(t["hit"])
        units=cents(t["volume"])
        risk_cash=int(t["risk"])*units
        # Fixed +1R, no positive slippage on winners. Retain actual missed exits, omit swaps for both.
        cash=(risk_cash if hit else (int(t["entry"])-int(t["exit_price"]))*units)+costs[t["pid"]]
        span=last.high-last.low
        yield dict(sample=label,pid=t["pid"],at=at,days=sessions,hit=hit,net_R=cash/risk_cash,
            net_usd=cash/100,spread_R=t["spread_ratio"],entry=entry,risk=risk,
            start=start,peak=peak,pull=pull,start_price=a,peak_price=b,pull_price=c,
            progress=(c-entry)/(c-b),delay_min=(now-pull).total_seconds()/60,
            room_r=(entry-b)/risk,body_atr=(last.open-last.close)/bars.atr.iloc[-2],
            body_share=(last.open-last.close)/span if span else 0,
            close_location=(last.close-last.low)/span if span else .5,
            drop3_atr=(bars.close.iloc[-4]-last.close)/bars.atr.iloc[-4],
            wave1_atr=(a-b)/m5.atr,wave1_min=(peak-start).total_seconds()/60,
            wave1_eff=efficiency(start,peak,a,b),wave2_atr=(c-b)/m5.atr,
            wave2_min=(pull-peak).total_seconds()/60,wave2_eff=efficiency(peak,pull,b,c),
            retracement=(c-b)/(a-b),h1_down=hdown,h4_down=fdown,both_down=hdown*fdown,
            h1_vol=h.vol,h4_vol=four.vol,inside=int(b>=pre.low.min() and a<=pre.high.max()),
            prior_range=int(pre.er.iloc[-1]<.3),pre_down=int(pre.slope.iloc[-1]<0),
            extended=int(pre.close.iloc[-13]-pre.close.iloc[-1]>=2*pre.atr.iloc[-1]),
            prev_low_gap=gap,prior_hours=len(before),
            near_low=int(any(abs(lows-b)<=.25*pre.atr.iloc[-1])),
            near_high=int(any(abs(highs-a)<=.25*pre.atr.iloc[-1])),
            path_support=int(any((floors<entry)&(floors>=entry-risk)&(abs(floors-b)>.005))),
            h1_end=hour.index[-1],h4_end=four.name,prev_h1_end=pre.index[-1])

def extract():
    OUT.mkdir(parents=True,exist_ok=True)
    records=[]
    for sample,folder in SOURCES.items():
        records.extend(features(sample,folder))
    data=pd.DataFrame(records)
    assert len(data)==243 and data.hit.sum()==112
    print(data[list(RULES)].isnull().sum().loc[lambda s:s>0])
    data.to_csv(OUT/"features.csv",index=False)

def stats(g):
    hit=int(g.hit.sum())
    n=len(g)
    r=g.net_R
    d=g.net_usd
    return dict(n=n,hits=hit,miss=n-hit,rate=hit/n,mean_R=r.mean(),net_usd=d.sum(),
                pf=d[d>0].sum()/-d[d<0].sum(),pf_R=r[r>0].sum()/-r[r<0].sum(),
                stress_R=(r-.01).mean(),trades_per_day=n/g.groupby("sample").days.first().sum())


def followup(data):
    """Post hoc diagnostics. These were informed by the results from BOTH periods."""
    details=[]
    for label,g in (("prior",data[data["sample"]=="prior"]),("recent",data[data["sample"]=="recent"]),("all",data)):
        gap=g.prev_low_gap
        shallow=(gap<0)&(gap>=-.25)
        early=g.delay_min<=8
        groups={"slightly_below":shallow,"same_or_just_above":(gap>=0)&(gap<=.25),
                "other":~shallow,"early_not_shallow":early&~shallow,
                "exclude_near_both_sides_early":early&(g.near_low==0),
                "full_history_early_not_shallow":early&~shallow&(g.prior_hours==72)}
        for radius in (.2,.3):
            groups[f"slightly_below_{radius}"]=(gap<0)&(gap>=-radius)
            groups[f"early_not_shallow_{radius}"]=early&~groups[f"slightly_below_{radius}"]
        for minutes in (7,9):
            groups[f"not_shallow_{minutes}min"]=(g.delay_min<=minutes)&~shallow
        for name,mask in groups.items():
            s=stats(g[mask])
            n,p=s["n"],s["rate"]
            z=1.96
            center=(p+z*z/(2*n))/(1+z*z/n)
            half=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
            details.append(dict(sample=label,group=name,**s,low=center-half,high=center+half,
                                removed_hits=g[~mask].hit.sum(),removed_miss=(1-g[~mask].hit).sum()))
    pd.DataFrame(details).to_csv(OUT/"followup.csv",index=False,float_format="%.6f")


def evaluate():
    data=pd.read_csv(OUT/"features.csv").round(9)
    followup(data)
    prior=data[data["sample"]=="prior"]
    assert len(data)==243 and data.hit.sum()==112
    results,tests=[],[]
    for label,frame in (("prior",prior),("recent",data[data["sample"]=="recent"]),("all",data)):
        results.append(dict(sample=label,feature="all",group="all",**stats(frame)))
        for k,cut in RULES.items():
            cut=prior[k].median() if cut is None else cut
            g=frame[frame[k].notna()]
            pair=[]
            for side,b in (("lt",g[g[k]<cut]),("ge",g[g[k]>=cut])):
                s=stats(b)
                pair.append(s)
                results.append(dict(sample=label,feature=k,cut=cut,group=side,**s,
                                    removed_hits=int(g.hit.sum())-s["hits"],
                                    removed_miss=len(g)-int(g.hit.sum())-s["miss"]))
            p=fisher_exact([[v["hits"],v["miss"]] for v in pair]).pvalue
            tests.append(dict(sample=label,feature=k,p=p,rate_delta=pair[1]["rate"]-pair[0]["rate"]))
    results=pd.DataFrame(results)
    tests=pd.DataFrame(tests)
    tests["bh_q"]=tests.groupby("sample").p.transform(lambda x:false_discovery_control(x))
    tests.to_csv(OUT/"tests.csv",index=False,float_format="%.6f")
    results.to_csv(OUT/"groups.csv",index=False,float_format="%.6f")
    for k in RULES:
        pairs=results[results.feature==k]
        print(f"{k:16} {pairs.cut.iloc[0]:6.3f}", " ".join(
            f"{r.hits:2}/{r.n:3} {100*r.rate:4.1f}" for r in pairs.itertuples()))
    print(tests.groupby("sample")[["p","bh_q"]].min())
    print(results[results.feature=="all"].to_string(index=False))


if __name__=="__main__":
    import sys
    if "--reuse" not in sys.argv:
        extract()
    evaluate()
