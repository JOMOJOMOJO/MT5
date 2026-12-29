"""Fixed 1R symmetric cohort. Condition on recorded SIGNAL fields, never exit data."""
import sys
import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, false_discovery_control
from scipy.stats.contingency import chi2_contingency
from scipy.stats import binomtest
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from apex_after_one_r import ROOT, COMMON
from ema_entry_quality import FMT, signals
from symmetric_context import OUT as ENV, OLD

TAG = "w33both_8560fc01"
RUN = ROOT / "reports/backtest/runs/wave33_symmetric_20261229" / TAG
OUT = ENV.parent / "wave33_maturity_20261229"


def bars(key):
    df = pd.read_csv(COMMON / f"{TAG}_{key}_bars.csv", sep=";",
                     usecols=["bar_time","known_at","closed_at","open","high","low","close"])
    df.index = pd.to_datetime(df.pop("bar_time"),format=FMT)
    for k in ("known_at","closed_at"):
        df[k]=pd.to_datetime(df[k],format=FMT)
    assert df.index.is_unique and df.index.is_monotonic_increasing
    assert df.known_at.is_monotonic_increasing and (df.known_at>=df.closed_at).all()
    c=df.close.shift()
    df["atr"]=(np.maximum(df.high,c)-np.minimum(df.low,c)).rolling(14).mean()
    return df


def extract():
    df=pd.read_csv(ENV/"symmetric.csv",parse_dates=["signal","origin"],index_col="setup")
    events=signals(COMMON/f"{TAG}_events.csv",set(df.index))
    chop=pd.read_csv(COMMON/f"{TAG}_chop.csv",sep=";",usecols=["source_event","setup_id","wave1_revision",
        "normalized_pivots","status","backtrack_ratio","evaluation_at"])
    chop=chop[chop.source_event=="SIGNAL"].set_index("setup_id")
    costs=pd.read_csv(RUN/f"{TAG}_relative_cost_risk.csv",sep=";")
    costs=costs[costs.phase=="SIZE_READY"].set_index("setup_id")
    fills=pd.read_csv(RUN/f"{TAG}_raw_deals.csv",sep=";")
    exits=fills[fills.entry=="DEAL_ENTRY_OUT"].set_index("setup_id")
    fills=fills[fills.entry=="DEAL_ENTRY_IN"].set_index("setup_id")
    assert all(t.index.is_unique for t in (df,chop,exits,costs,fills))
    one,five=bars("lower"),bars("upper")
    days=one.index.normalize().unique()
    # Strict 2+2 swings on the M5 bar stream. Both extremes on one bar count as one turning bar.
    hi,lo=five.high,five.low
    piv=((hi==hi.rolling(5,center=True).max()) & (hi>pd.concat([hi.shift(j) for j in (-2,-1,1,2)],axis=1).max(axis=1))) | (
        (lo==lo.rolling(5,center=True).min()) & (lo<pd.concat([lo.shift(j) for j in (-2,-1,1,2)],axis=1).min(axis=1)))
    confirmed=five.known_at.shift(-2)
    hour=one.resample("1h",closed="left",label="right").agg(dict(high="max",low="min",close="last",known_at="max")).dropna()
    hour["known_at"]=hour.known_at.where(hour.known_at>=hour.index,hour.index)
    prev=hour.close.shift()
    hour["atr"]=(np.maximum(hour.high,prev)-np.minimum(hour.low,prev)).rolling(14).mean()
    hour["vol"]=hour.atr/hour.atr.rolling(72).median()
    hour["er"]=hour.close.diff(12).abs()/hour.close.diff().abs().rolling(12).sum()
    assert hour.known_at.is_monotonic_increasing
    out=[]
    for k,t in df.iterrows():
        e=events[k]
        def stamp(key):
            return pd.Timestamp(e[key].replace(".","-"))
        now=t.signal
        start,peak,pull=[stamp(x) for x in ["wave1_start_time","wave1_peak_time","wave2_extreme_time"]]
        a,b,c,entry,sl,tp=[float(e[x]) for x in ["wave1_start_price","wave1_peak_price","wave2_extreme_price",
                                                "entry_price","sl_price","tp_price"]]
        d=1 if t.side=="buy" else -1
        risk=d*(entry-sl)
        assert start==t.origin and start<peak<pull<now and now==stamp("event_at")
        assert risk>0 and abs(d*(tp-entry)-risk)<1e-6 and d*(b-entry)>=risk-1e-6
        assert abs(entry-fills.loc[k,"price"])<1e-6 and abs(t.usd/(risk*100*fills.loc[k,"volume"])-t.net_r)<1e-6
        z=chop.loc[k]
        assert z.evaluation_at==e["event_at"] and int(e["wave1_revision"])==z.wave1_revision
        assert all(stamp(x)<=now for x in ("wave1_peak_known_at","wave2_extreme_known_at","lower_structure_known_at"))
        i,j=five.index.get_indexer([start,peak])
        last=one.known_at.searchsorted(now,side="right")-1
        assert 14<=i<j and five.known_at.iloc[j]<=now and one.index[last]==stamp("trigger_bar_time")
        m=one.iloc[last]
        pre=hour.iloc[:hour.known_at.searchsorted(start,side="right")].tail(24)
        assert len(pre)==24
        h=hour.iloc[hour.known_at.searchsorted(now,side="right")-1]
        w1_min=(peak-start).total_seconds()/60
        w2_min=(pull-peak).total_seconds()/60
        interval=slice(i+1,j)
        internal=(piv.iloc[interval] & (confirmed.iloc[interval]<=now)).sum()
        trigger_atr=one.atr.iloc[last-1]
        out.append(dict(setup=k,peak=peak,pull=pull,revision=z.wave1_revision,w1_min=w1_min,w1_bars=j-i,
            w2_min=w2_min,w2_relative=w2_min/w1_min,w1_atr=abs(b-a)/five.atr.iloc[i-1],
            w2_atr=abs(c-b)/five.atr.iloc[i-1],m5_turns=internal,
            m1_turns=z.normalized_pivots if z.status!="UNAVAILABLE" else np.nan,
            backtrack=z.backtrack_ratio if z.status!="UNAVAILABLE" else np.nan,
            pull_depth=(b-c)/(b-a),progress=(entry-c)/(b-c),room=d*(b-entry)/risk,
            free_delay=(now-max(stamp("wave1_peak_known_at"),stamp("wave2_extreme_known_at"))).total_seconds()/60,
            body_atr=d*(m.close-m.open)/trigger_atr,impulse3=d*(m.close-one.close.iloc[last-3])/trigger_atr,
            range24=int(a>=pre.low.min() and a<=pre.high.max() and b>=pre.low.min() and b<=pre.high.max()),
            prior_er=pre.er.iloc[-1],prior_move=d*(pre.close.iloc[-1]-pre.close.iloc[-13])/pre.atr.iloc[-1],
            prior_edge_atr=d*(b-(pre.high.max() if d==1 else pre.low.min()))/pre.atr.iloc[-1],
            vol=h.vol,cost=costs.loc[k,"ratio"],hour=now.hour,
            exit_at=pd.to_datetime(exits.loc[k,"time_msc"],unit="ms"),reason=exits.loc[k,"reason"]))
    data=df.join(pd.DataFrame(out).set_index("setup"),validate="one_to_one").sort_values("signal")
    assert (data.tp==data.reason.eq("DEAL_REASON_TP")).all() and (data.tp==(data.usd>0)).all()
    assert len(data)==740 and round(data.usd.sum(),2)==-1146.75
    pd.Series(days).to_csv(OUT/"days.csv",index=False,header=["date"])
    data.to_csv(OUT/"features.csv")


def stats(g,days):
    n=len(g)
    if not n:return dict(n=0)
    p=g.usd
    ci=binomtest(int(g.tp.sum()),n).proportion_ci(method="wilson")
    return dict(n=n,tp=int(g.tp.sum()),pct=g.tp.mean()*100,lo=100*ci.low,hi=100*ci.high,
        avg_r=g.net_r.mean(),sum_r=g.net_r.sum(),usd=p.sum(),pf=p[p>0].sum()/-p[p<0].sum() if (p<0).any() else np.nan,
        trades_day=n/days if days else np.nan)


def analyze():
    x=pd.read_csv(OUT/"features.csv",parse_dates=["signal","exit_at"])
    dates=pd.read_csv(OUT/"days.csv",parse_dates=["date"]).date
    year=dates.dt.year-(dates.dt.month<12).astype(int)
    # Ordered categories with right-inclusive boundaries. Missing values never fill a category.
    bins=dict(revision=[0,1],w1_min=[60,120,180],w1_bars=[12,24,36],w1_atr=[3,5,8],m5_turns=[0,2,4],
              backtrack=[.5,1,2],w2_relative=[.25,.5,1],pull_depth=[.5,.618],progress=[.25,1/3,.4],
              delay=[5,8,12,20],free_delay=[2,5,10],room=[1.5,2,3],body_atr=[0,.5,1],
              impulse3=[0,1,2],prior_er=[.3],prior_move=[-2,2],prior_edge_atr=[-.25,.25],
              vol=[.8,1.2],cost=[.0305],hour=[5,11,17])
    groups={k:pd.cut(x[k].round(9),[-np.inf,*edges,np.inf]).astype("string") for k,edges in bins.items()}
    groups.update({k:x[k].astype("string") for k in ["side","mode","h1_state","h4_state","range24","h1_double_barrier","h4_double_barrier"]})
    tests=[]
    masks={"base":x.tp.notna(),"early8":x.delay<=8,"no_extension":x.revision==0,"one_or_less":x.revision<=1,
           "simple":x["mode"]=="SIMPLE_REACTION_BREAK","h4_directed":x.h4_neutral==0,
           "h1_neutral":x.h1_neutral==1,"progress_third":x.progress<=1/3,"room_1.5":x.room>=1.5,
           "min_2_room":x.room>=2,"avoid_3h":x.w1_min<=180,"avoid_8atr":x.w1_atr<=8}
    for k,v in groups.items():
        table=pd.crosstab(v,x.tp)
        # Merge very sparse edge bins only for the omnibus test.
        if k in ("body_atr","impulse3"):
            table=pd.crosstab(pd.cut(x[k],[-np.inf,*bins[k][1:],np.inf]),x.tp)
        if k in ("h1_state","h4_state"):
            table=pd.crosstab(v.where(~v.isin(["missing","equal"])),x.tp)
        if len(table)>1:
            p=fisher_exact(table).pvalue if len(table)==2 else chi2_contingency(table).pvalue
            tests.append(dict(feature=k,n=table.values.sum(),p=p))
        for level in v.dropna().unique():
            masks[k+"="+str(level)]=(v==level).fillna(False)
    tests=pd.DataFrame(tests)
    tests["q"]=false_discovery_control(tests.p)
    tests.sort_values("p").to_csv(OUT/"tests.csv",index=False)
    rows=[]
    for label,ys in [("all",[2023,2024,2025]),("first2",[2023,2024]),("first",[2023]),("second",[2024]),("last",[2025])]:
        period=x.year.isin(ys)
        days=year.isin(ys).sum()
        for name,mask in masks.items():
            a=x[period & mask]
            for side in ["both","buy","sell"]:
                sub=a if side=="both" else a[a.side==side]
                rows.append(dict(period=label,feature=name,side=side,**stats(sub,days)))
    pd.DataFrame(rows).to_csv(OUT/"summary.csv",index=False,float_format="%.6f")
    # Low-dimensional, regularized ranking. Cut only the bottom fifth of training scores.
    # Refit on the preceding years only, with exits already known at the boundary.
    families=dict(wave=["revision","w1_bars","w1_atr","m5_turns","w2_relative","pull_depth"],
                  timing=["progress","delay","body_atr","impulse3","cost"],
                  context=["prior_er","prior_move","prior_edge_atr","vol","h1_neutral","h4_neutral","h1_aligned","h4_aligned"])
    families["joint"]=sum(families.values(),[])
    results=[]
    for test in [2024,2025]:
        train=x[(x.year<test)&(x.exit_at<pd.Timestamp(test,12,1))]
        future=x[x.year==test]
        for family,features in families.items():
            base=train[features]
            median=base.median()
            scale=StandardScaler().fit(base.fillna(median))
            def transform(g):
                return np.clip(scale.transform(g[features].fillna(median)),-3,3)
            model=LogisticRegression(C=.05).fit(transform(train),train.tp)
            score=model.decision_function(transform(train))
            cut=np.quantile(score,.2)
            for split,s,df,days in [("train",score,train,(year<test).sum()),
                      ("test",model.decision_function(transform(future)),future,(year==test).sum())]:
                results.append(dict(year=test,family=family,split=split,**stats(df[s>=cut],days)))
    pd.DataFrame(results).to_csv(OUT/"forward.csv",index=False,float_format="%.6f")


def contrasts():
    # Post-hoc. The older period uses generated ticks and the original 4-pivot entry only.
    x=pd.read_csv(OUT/"features.csv",parse_dates=["signal","exit_at"])
    old=pd.read_csv(ENV/"prior.csv",index_col="setup")
    prev=signals(COMMON/(OLD.name+"_events.csv"),set(old.index))
    rows=[]
    for k,e in prev.items():
        b,c,entry=[float(e[i]) for i in ("wave1_peak_price","wave2_extreme_price","entry_price")]
        assert e["lower_recognition"]=="NORMALIZED_COUNTERTREND"
        rows.append(dict(setup=k,revision=int(e["wave1_revision"]),progress=(entry-c)/(b-c)))
    old=old.join(pd.DataFrame(rows).set_index("setup"),validate="one_to_one")
    assert len(old)==400 and old.tp.sum()==176
    out=[]
    for label,g in [("current",x),("prior_4pivot",old)]:
        # Equality at 1/3 belongs to the low progress group, including floating-point ties.
        slow=g.delay>8
        weak=g.progress<=1/3+1e-10
        late_weak=slow & weak
        masks={"base":g.tp.notna(),"late_weak":late_weak,"keep":~late_weak,
               "late_strong":slow&~weak,"early_weak":~slow&weak,"early_strong":~slow&~weak,
               "rev0":g.revision==0,"rev1":g.revision==1,"rev2plus":g.revision>=2}
        if label=="current":
            beyond=g.prior_edge_atr>.25
            masks.update(avoid_break=~beyond,beyond=beyond,avoid_both=~(late_weak|beyond),
                         avoid_three=~(late_weak|beyond|(g.revision==1)))
        periods={"all":g.tp.notna(),**{str(y):g.year==y for y in g.year.unique()},
                 **{side:g.side==side for side in ["buy","sell"]}}
        if label=="current":
            periods.update(first2=g.year<2025,real_period=g.signal>=pd.Timestamp("2024-06-24"),
                           no_gap=g.delay<=60,**{m:g["mode"]==m for m in g["mode"].unique()})
        for k,mask in masks.items():
            for seg,j in periods.items():
                out.append(dict(sample=label,segment=seg,filter=k,**stats(g[j&mask],g.days.iloc[0] if seg=="all" else None)))
    pd.DataFrame(out).to_csv(OUT/"contrasts.csv",index=False,float_format="%.6f")
    sensitivity=[]
    for time in [6,8,10]:
        for pct in [.30,1/3,.36]:
            weak=(x.delay>time)&(x.progress<=pct+1e-10)
            for k,m in [("drop",weak),("keep",~weak)]:
                sensitivity.append(dict(minutes=time,progress=pct,group=k,
                    min_annual=x[m].groupby("year").size().min(),**stats(x[m],x.days.iloc[0])))
    pd.DataFrame(sensitivity).to_csv(OUT/"sensitivity.csv",index=False,float_format="%.6f")
    # Paired month-level resampling to show uncertainty; this does not correct for exploration.
    rng=np.random.default_rng(20261229)
    weak=(x.delay>8)&(x.progress<=1/3+1e-10)
    month=x.signal.dt.to_period("M")
    months=pd.period_range("2023-12","2026-11",freq="M")
    idx=rng.integers(0,len(months),size=(10000,len(months)))
    def draws(mask):
        u=x[mask].groupby(month).net_r.agg(["size","sum"]).reindex(months,fill_value=0)
        return u["sum"].to_numpy()[idx].sum(1)/u["size"].to_numpy()[idx].sum(1)
    a,b=draws(~weak),draws(weak)
    pd.DataFrame([dict(group=k,lo=np.quantile(v,.025),hi=np.quantile(v,.975))
                  for k,v in [("keep",a),("drop",b),("gap",a-b)]]).to_csv(OUT/"month_intervals.csv",index=False)


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    if "--reuse" not in sys.argv:extract()
    analyze()
    contrasts()
