"""Explore fixed 1R entries that went on to 5R before returning to entry."""
from collections import defaultdict
import csv
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, false_discovery_control

import apex_after_one_r as src

OUT = src.ROOT / "reports/backtest/analysis/wave33_five_r_20261226"
SPLIT = "2025-12-01"
STAMP = "%Y.%m.%d %H:%M:%S"


def scan(key, ids, token=None):
    path = src.COMMON / (src.TAG + "_" + key + ".csv")
    with path.open("rb") as f:
        fields = next(f).decode("utf-8-sig").strip().split(";")
        lines = (b.decode("utf8") for b in f if not token or token in b)
        for row in csv.DictReader(lines, fieldnames=fields, delimiter=";"):
            if row["setup_id"] in ids:
                yield row


def lookup(items, ids):
    result = {}
    for row in items:
        key = row["setup_id"]
        assert key not in result
        result[key] = row
    assert set(result) == set(ids)
    return result


def prices():
    m1 = pd.read_csv(src.SOURCE / "lower_bars.csv.gz", sep=";")
    m1.index = pd.to_datetime(m1.bar_time, format=STAMP)
    assert m1.index.is_monotonic_increasing and m1.index.is_unique
    m1["known_at"] = pd.to_datetime(m1.known_at, format=STAMP)
    assert (m1.known_at >= m1.index + pd.Timedelta(minutes=1)).all()
    frames = {}
    for name, period in [("m1",1),("m5",5),("h1",60),("h4",240)]:
        frame = m1.resample(f"{period}min",label="right",closed="left").agg(
            {"high":"max","low":"min","open":"first","close":"last","known_at":"max"}).dropna()
        c = frame.close
        tr = pd.concat([frame.high-frame.low, (frame.high-c.shift()).abs(),
                        (frame.low-c.shift()).abs()], axis=1).max(axis=1)
        frame["atr"] = tr.rolling(14).mean()
        frame["ema"] = c.ewm(span=20, adjust=False).mean()
        frame["slope"] = frame.ema.diff(3)
        frame["net"] = c.diff(12)
        frame["path"] = c.diff().abs().rolling(12).sum()
        frame["prior_hi"] = frame.high.rolling(20).max()
        frame["prior_lo"] = frame.low.rolling(20).min()
        frame["atr_regime"] = frame.atr / frame.atr.rolling(60,min_periods=20).median()
        frames[name] = frame
    return frames


def features():
    csv.field_size_limit(5000000)
    sigs = {x["setup_id"]:x for x in src.read_rows("relative_cost_risk") if x["phase"]=="ORDER_SEND"}
    assert len(sigs)==467
    signals = lookup((x for x in scan("events",sigs,b'"SIGNAL"') if x["event_type"]=="SIGNAL"),sigs)
    h1 = lookup(scan("h1_efficiency",sigs),sigs)
    chop = lookup((x for x in scan("chop",sigs) if x["source_event"]=="SIGNAL"),sigs)
    prior = lookup((x for x in scan("context",sigs,b'SIGNAL') if x["source_event"]=="SIGNAL"),sigs)
    lines = defaultdict(list)
    for x in scan("htf_structure",sigs,b"SIGNAL_"):
        if x["event"] in ("SIGNAL_LINE_CONTEXT","SIGNAL_CHANNEL_CONTEXT"):
            lines[x["setup_id"]].append(x)
    frames = prices()
    entries = {x["setup_id"]:x for x in src.read_rows("raw_deals") if x["entry"]=="DEAL_ENTRY_IN"}
    result = []
    for key,order in sigs.items():
        sig, er, zig, ctx = signals[key],h1[key],chop[key],prior[key]
        when = order["observed_at"]
        stamp = datetime.strptime(when,STAMP)
        assert sig["signal_known_at"]<=when and sig["wave2_extreme_known_at"]<=when
        assert sig["wave1_peak_known_at"]<=when and zig["evaluation_at"]<=when and ctx["evaluation_at"]<=when
        assert er["last_close"]<=er["decision_at"]<=when and er["valid"]=="true"
        assert int(stamp.replace(tzinfo=timezone.utc).timestamp())*1000<=int(entries[key]["time_msc"])
        assert sig["wave1_revision"]==zig["wave1_revision"]
        d = int(order["direction"])
        price = float(order["entry_now"])
        risk = d*(price-float(order["original_sl"]))
        assert risk>0 and abs(price-float(sig["entry_price"]))<1e-6
        peak = float(sig["wave1_peak_price"])
        start = float(sig["wave1_start_price"])
        span = d*(peak-start)
        w2 = float(sig["wave2_extreme_price"])
        pull = d*(peak-w2)/span
        assert abs(pull-float(sig["retracement_ratio"]))<1e-6
        def age(field):
            return (stamp-datetime.strptime(sig[field],STAMP)).total_seconds()/60
        closes = np.fromstring(er["closes"], sep="|")
        efficiency = abs(closes[-1]-closes[0])/abs(np.diff(closes)).sum()
        assert len(closes)==13 and abs(efficiency-float(er["er"]))<1e-8
        f = dict(pid=int(entries[key]["position_id"]),setup_id=key,at=stamp.isoformat(),long_side=int(d>0),
                 hour=stamp.hour,weekday=stamp.weekday(),sl_usd=risk,sl_bps=1e4*risk/price,
                 spread_r=float(order["ratio"]),reduced_size=int(float(order["scale"])<1),
                 wave1_room=d*(peak-price)/risk,wave1_span=span,wave1_width_r=span/risk,
                 wave1_minutes=age("wave1_start_time")-age("wave1_peak_time"),
                 wave1_extended=int(int(sig["wave1_revision"])>0),
                 wave1_backtrack=float(zig["backtrack_ratio"]) if zig["status"]!="UNAVAILABLE" else np.nan,
                 wave2_depth=pull,wave2_minutes=age("wave1_peak_time")-age("wave2_extreme_time"),
                 from_wave2_min=age("wave2_extreme_time"),break_distance_r=d*(price-float(sig["trigger_line_price"]))/risk,
                 trigger_body_atr=float(sig["candle_body_atr"]),trigger_body_fraction=float(sig["candle_body_ratio"]),
                 prev_retest=int(ctx["wave1_near_band"]),h1_er=efficiency,
                 h1_aligned=int(sig["h1_direction"]=="WITH_H1"),h1_against=int(sig["h1_direction"]=="AGAINST_H1"),
                 h1_range=int(sig["h1_direction"]=="H1_RANGE"))
        for tf,frame in frames.items():
            i=frame.index.searchsorted(stamp,side="right")-1
            assert i>=0
            b=frame.iloc[i]
            assert b.known_at<=stamp and frame.index[i]<=stamp
            f[tf+"_atr_r"]=b.atr/risk
            f[tf+"_ema_side"]=int(d*(b.close-b.ema)>0)
            f[tf+"_ema_slope"]=d*b.slope/b.atr
            f[tf+"_net12"]=d*b.net/b.atr
            f[tf+"_atr_regime"]=b.atr_regime
            f[tf+"_position20"]=(price-b.prior_lo if d==1 else b.prior_hi-price)/(b.prior_hi-b.prior_lo)
            if tf=="m5":
                f["wave1_atr"]=span/b.atr
            if tf not in ("h1","h4"):
                continue
            current = [x for x in lines[key] if x["source_tf"]=="PERIOD_"+tf.upper()]
            assert len(current)==7
            gaps = {}
            for line in current:
                assert line["observed_at"]<=when and line["line_available_at"]<=when
                assert line["point1_known_at"]<=when and line["point2_known_at"]<=when
                if line["event"]=="SIGNAL_CHANNEL_CONTEXT":
                    f[tf+"_inside"]=int(line["state"]=="INSIDE_CHANNEL")
                    f[tf+"_break"]=int(line["state"]==("ABOVE_CHANNEL" if d>0 else "BELOW_CHANNEL"))
                else:
                    gaps[line["line_kind"]]=d*(float(line["line_price"])-price)/risk
            for label in ("HORIZONTAL","TREND","CHANNEL"):
                g=[v for k,v in gaps.items() if k.startswith(label)]
                f[tf+"_"+label.lower()+"_ahead"]=int(any(0<v<=1 for v in g))
            f[tf+"_near_apex"]=int(any(abs(v-f["wave1_room"])<=0.25 for v in gaps.values()))
        result.append(f)
    return pd.DataFrame(result).sort_values("at")


def outcomes(frame):
    pos={p["pid"]:p for p in src.cohort()}
    q=pd.read_csv(src.OUT/"native_quotes.csv",sep=";").set_index("pid")
    assert len(pos)==len(frame)==467 and set(frame.pid)==set(pos)
    assert set(q.index)=={i for i,p in pos.items() if p["net"]>0}
    y=[]
    for pid in frame.pid:
        p=pos[pid]
        hit=pid in q.index
        if hit:
            assert q.loc[pid,"probe_time"]==p["exit_ms"] and q.loc[pid,"probe_price"]==p["exit_price"]
        risk=p["risk"]*p["units"]
        y.append(dict(win=hit,net=p["net"]/100,r=p["net"]/risk,mfe=q.loc[pid,"best_points"]/p["risk"] if hit else np.nan,
                      time_end=hit and q.loc[pid,"end_reason"]=="TIME",risk_usd=risk/100))
    df=frame.reset_index(drop=True).join(pd.DataFrame(y))
    df["five"]=df.mfe>=5
    assert df.win.sum()==228 and df.five.sum()==50 and round(df.net.sum(),2)==-956.05
    return df


def metrics(x):
    n=len(x)
    losses=-x.loc[x.net<0,"net"].sum()
    return dict(n=n, wins=int(x.win.sum()), five=int(x.five.sum()),
                pct5=100*x.five.mean(), pct1=100*x.win.mean(),
                after1=100*x.five.sum()/x.win.sum() if x.win.sum() else np.nan,
                pf=x.loc[x.net>0,"net"].sum()/losses if losses else np.nan,
                net=x.net.sum(), mean_r=x.r.mean())


def contrast(a, b, outcome):
    k,l=int(a[outcome].sum()),int(b[outcome].sum())
    return fisher_exact([[k,len(a)-k],[l,len(b)-l]]).pvalue


def analyze(frame, df):
    train = df["at"] < SPLIT
    assert len(df[train])==302 and df[train].five.sum()==31
    assert df["at"].is_monotonic_increasing
    tests = {}
    for key in frame.columns.difference(["pid","setup_id","at","hour","weekday"]):
        values = df.loc[train,key].dropna()
        if values.nunique()<2:
            continue
        threshold = 0.5 if values.nunique()==2 else values.median()
        tests[key] = (threshold,df[key].ge(threshold),df[key].notna())
    for start in (0,8,16):
        tests[f"hour_{start}"] = (start,df.hour.between(start,start+7),df.hour.notna())
    for day in range(5):
        tests[f"weekday_{day}"] = (day,df.weekday==day,df.weekday.notna())
    result=[]
    for key,(threshold, flag, valid) in tests.items():
        groups=[df[valid & train & flag],df[valid & train & ~flag]]
        if min(map(len,groups)) < 25:
            continue
        rec=dict(feature=key,threshold=threshold,missing=int((~valid).sum()))
        for window,mask in [("early",train),("late",~train),("total",train|~train)]:
            a,b=df[valid & mask & flag],df[valid & mask & ~flag]
            for side,sub in [("hi",a),("lo",b)]:
                rec.update({f"{window}_{side}_{name}":value for name,value in metrics(sub).items()})
            rec[window+"_p"]=contrast(a,b,"five")
            rec[window+"_conditional_p"]=contrast(a[a.win],b[b.win],"five")
            rec[window+"_diff"]=100*(a.five.mean()-b.five.mean())
            rec[window+"_conditional_diff"]=100*(a[a.win].five.mean()-b[b.win].five.mean())
        result.append(rec)
    tests_df=pd.DataFrame(result).sort_values("early_p")
    for col in ["early_p","early_conditional_p","late_p","late_conditional_p","total_p","total_conditional_p"]:
        tests_df[col+"_bh"]=false_discovery_control(tests_df[col].fillna(1))
    tests_df.to_csv(OUT/"contrasts.csv",index=False,float_format="%.7g")
    columns=["feature","threshold","early_diff","late_diff","early_p","late_p","total_p","total_p_bh","early_conditional_diff","late_conditional_diff"]
    print(tests_df[columns].head(8).round(4).to_string(index=False))
    print(tests_df[columns].sort_values("total_p").head(8).round(4).to_string(index=False))
    summary=[]
    for window,mask in [("early",train),("late",~train),("total",train|~train)]:
        for title, select in [("all",mask),("long",df.long_side==1),("short",df.long_side==0)]:
            part=df[mask & select]
            values=metrics(part)
            summary.append(dict(window=window,group=title,**values))
    pd.DataFrame(summary).to_csv(OUT/"summary.csv",index=False,float_format="%.7g")
    df[["pid","at","win","five","net","r","mfe","time_end","risk_usd"]].to_csv(OUT/"outcomes.csv",index=False)
    df[df.five].to_csv(OUT/"reached_5r.csv",index=False)


def exit_sensitivity(df):
    """Conditional 5R illustration using the original entries and account quantities."""
    bars = pd.read_csv(src.SOURCE/"lower_bars.csv.gz",sep=";",usecols=["bar_time","open","high","low","close","known_at"])
    bars.index = pd.to_datetime(bars.bar_time,format=STAMP)
    stamps = pd.to_datetime(df["at"])
    known = pd.to_datetime(bars.known_at,format=STAMP)
    loc = known.searchsorted(stamps,side="right")-1
    assert (loc>=0).all()
    sides = 2*df.long_side-1
    active = df.m1_ema_slope>=0
    train = df["at"]<SPLIT
    short = df.long_side.eq(0)
    quotes = pd.read_csv(src.OUT/"native_quotes.csv",sep=";").set_index("pid")
    positions = {p["pid"]:p for p in src.cohort()}
    paths=[]
    for row in df.itertuples():
        p=positions[row.pid]
        if not row.win:
            paths.append(dict(pid=row.pid,event="original",profit=row.net,additional_swap=0,overlap=False))
            continue
        q=quotes.loc[row.pid]
        start=pd.Timestamp(q.probe_time,unit="ms").floor("min")
        stop=pd.Timestamp(q.end_time,unit="ms").floor("min")
        window=bars.loc[start:stop]
        assert window.index[-1]==stop
        best = (window.high*100-p["entry"] if p["side"]==1 else p["entry"]-window.low*100).round().astype(int)
        assert best.max()>=q.best_points
        # Threshold outcome comes from MT5; M1 only approximates its date for swap.
        end_ms=int(q.end_time)
        if row.five:
            event="5R"
            move=5*p["risk"]
            estimated=best-(p["spread"] if p["side"]<0 else 0)
            eligible=estimated[estimated>=move]
            if eligible.empty:
                eligible=best[best>=move]
            end_ms=max(p["exit_ms"],int(eligible.index[0].timestamp()*1000))
        else:
            first=round(window.open.iloc[-1]*100)+(p["spread"] if p["side"]<0 else 0)
            gap=(first-p["entry"])*p["side"]
            if q.end_reason=="TIME":
                event="deadline_quote_proxy"
                move=gap
            elif q.kind=="BE":
                event="observed_be"
                move=int(q.exit_move)
            else:
                event="be_proxy"
                move=min(gap,0) if stop>start else 0
        swap=src.rollover(p,end_ms,p["units"])
        gain=p["net"]+(move-p["side"]*(p["exit_price"]-p["entry"]))*p["units"]+swap
        overlap=any(p["exit_ms"]<other["entry_ms"]<end_ms for other in positions.values())
        paths.append(dict(pid=row.pid,event=event,profit=gain/100,additional_swap=swap/100,overlap=overlap))
    sim=pd.DataFrame(paths)
    assert (df.pid==sim.pid).all()
    sim.to_csv(OUT/"exit_proxy.csv",index=False)
    groups=[]
    for label,window in [("early",train),("late",~train),("all",df.pid>0)]:
        for side,mask in [("short",short),("long",~short),("both",df.pid>0)]:
            for direction,align in [("with",active),("against",~active)]:
                sel=window & mask & align
                x=metrics(df[sel])
                groups.append(dict(period=label,side=side,ema=direction,**x))
    pd.DataFrame(groups).to_csv(OUT/"ema_groups.csv",index=False,float_format="%.7g")
    scenarios=[]
    for name,select in [("original",df.pid<0),("all",df.pid>0),("aligned",active),("short_aligned",short & active)]:
        gain=df.net.where(~select,sim.profit)
        for label,window in [("early",train),("late",~train),("all",df.pid>0)]:
            g=gain[window]
            delta=g-df.net[window]
            scenarios.append(dict(policy=name,period=label,n=len(g),changed=int((select & window & df.win).sum()),
                                  net=g.sum(),pf=g[g>0].sum()/-g[g<0].sum(),delta=delta.sum(),
                                  net_r=(g/df.risk_usd[window]).sum(),overlaps=int((sim.overlap & select & window).sum()),
                                  net_without_2_best_changes=g.sum()-delta.nlargest(2).sum(),
                                  net_without_3_best_changes=g.sum()-delta.nlargest(3).sum(),
                                  extra_01r_cost_net=g.sum()-0.1*df.loc[window & select & df.win,"risk_usd"].sum()))
    pd.DataFrame(scenarios).to_csv(OUT/"policies.csv",index=False,float_format="%.7g")
    # Post-selection diagnostic only: does a nearby definition reverse the effect?
    checks=[]
    for span in (10,20,30):
        ema=bars.close.ewm(span=span,adjust=False).mean()
        for lag in (1,3,5):
            flag=sides*ema.diff(lag).to_numpy()[loc]>=0
            if span==20 and lag==3:
                assert (flag==active).all()
            for period,window in [("early",train),("late",~train)]:
                sel=window & short
                a,b=df[sel & flag],df[sel & ~flag]
                checks.append(dict(span=span,lag=lag,period=period,with_n=len(a),with_5=int(a.five.sum()),
                                   against_n=len(b),against_5=int(b.five.sum()),diff_pp=100*(a.five.mean()-b.five.mean())))
    pd.DataFrame(checks).to_csv(OUT/"sensitivity.csv",index=False,float_format="%.7g")
    # Preserve monthly clusters rather than resampling individual tickets.
    amounts = pd.DataFrame({"original":df.net,"short_extension":df.net.where(~(short & active),sim.profit)})
    monthly = amounts.groupby(df["at"].str[:7]).sum()
    monthly["delta"] = monthly.short_extension - monthly.original
    assert len(monthly)==36
    monthly.to_csv(OUT/"by_entry_month.csv",float_format="%.2f")
    rng = np.random.default_rng(20261226)
    intervals = []
    for name,part in [("early",monthly.iloc[:24]),("late",monthly.iloc[24:]),("all",monthly)]:
        sampled = part.to_numpy()[rng.integers(0,len(part),(20000,len(part)))].sum(axis=1)
        for col,values in zip(monthly.columns,sampled.T):
            low,high = np.quantile(values,[0.025,0.975])
            intervals.append(dict(period=name,metric=col,observed=part[col].sum(),
                                  positive_months=int((part[col]>0).sum()),low=low,high=high))
    pd.DataFrame(intervals).to_csv(OUT/"month_resampling.csv",index=False,float_format="%.2f")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    frame=features() if "--extract" in sys.argv else pd.read_csv(OUT/"features.csv")
    if "--extract" in sys.argv:
        frame.to_csv(OUT/"features.csv",index=False)
    df=outcomes(frame)
    analyze(frame,df)
    exit_sensitivity(df)
