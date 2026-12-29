"""Reconcile interrupted v2.10 test from MT5 agent + EA logs, never treating it as a complete run."""
import json
import re
import shutil
from pathlib import Path
import pandas as pd
import numpy as np
from both_one_r import OUT, COMMON, rows, cents, sha, full
from ema_entry_quality import signals
from apex_after_one_r import SOURCE

TAG="w33both_3f51ce28"
FOLDER=OUT/TAG
RESULT=FOLDER/"partial"
def local(key):
    return FOLDER/(TAG+"_"+key+".csv")

def archive(job):
    lines=[]
    journal=Path(job["runtime"])/"Tester/Agent-127.0.0.1-44790/logs/20261228.log"
    seen=False
    stopped=False
    with journal.open(encoding="utf16") as stream:
        for line in stream:
            if "InpRunTag="+TAG in line:
                seen=True
            if not seen: continue
            match=re.search(r'(\d{4}\.\d\d\.\d\d \d\d:\d\d:\d\d)\s+deal #(\d+) (buy|sell) ([0-9.]+) XAUUSD\+ at ([0-9.]+) done',line)
            if match: lines.append(match.groups())
            if "shutdown finished" in line:
                stopped=True
                break
    assert seen and stopped
    for k in ["raw_deals","config","daytrade","wave1_cap","relative_cost_risk"]:
        file=local(k)
        if file.exists(): assert sha(file)==sha(COMMON/file.name)
        else: shutil.copyfile(COMMON/file.name,file)
    pd.DataFrame(lines,columns=["time","ticket","side","volume","price"]).to_csv(RESULT/"agent.csv",index=False)
    return lines


def verify(lines):
    deals=list(rows(local("raw_deals")))
    assert len(lines)==len(deals)==626
    for (time,ticket,side,qty,price),d in zip(lines,deals):
        assert ticket==d["deal_ticket"] and d["type"]=="DEAL_TYPE_"+side.upper()
        assert cents(qty)==cents(d["volume"]) and cents(price)==cents(d["price"])
        assert pd.Timestamp(time.replace(".","-"))==pd.to_datetime(int(d["time_msc"]),unit="ms").floor("s")
    book={}
    for d in deals:
        book.setdefault(d["position_id"],[]).append(d)
    for a,b in book.values():
        assert a["entry"]=="DEAL_ENTRY_IN" and b["entry"]=="DEAL_ENTRY_OUT"
        assert a["type"]!=b["type"] and a["volume"]==b["volume"]
        assert b["reason"] in ("DEAL_REASON_TP","DEAL_REASON_SL") or b["comment"]=="W33_DT_TIME"
    parts={k:sum(cents(d[k]) for d in deals)/100 for k in ["profit","commission","swap","fee"]}
    print(parts)
    balance=peak=500000
    dd=0
    for d in deals:
        balance+=sum(cents(d[k]) for k in parts)
        peak=max(peak,balance)
        dd=max(dd,(peak-balance)/peak)
    return dict(parts=parts,ending_balance=balance/100,relative_balance_dd=dd)


def trends(frame,bars,tag):
    events=signals(COMMON/(tag+"_events.csv"),set(frame.setup))
    frame["swing_h1"]=[events[k]["h1_direction"] for k in frame.setup]
    for hours in [1,4]:
        h=bars.resample(f"{hours}h",label="right",closed="left").agg(dict(close="last",known_at="max")).dropna()
        h["available"]=h.known_at.where(h.known_at>=h.index,h.index)
        assert h.available.is_monotonic_increasing
        h["slope"]=h.close.ewm(span=20,adjust=False).mean().diff(3)
        i=h.available.searchsorted(frame["at"],side="right")-1
        assert i.min()>=3
        x=h.iloc[i]
        assert (x.available.to_numpy()<=frame["at"].to_numpy()).all()
        d=np.where(frame.side=="buy",1,-1)
        frame[f"h{hours}_end"]=x.index
        frame[f"h{hours}_aligned"]=d*x.slope.to_numpy()>0
        frame[f"h{hours}_bars"]=i+1
    frame["both"]=frame.h1_aligned&frame.h4_aligned
    return frame


def summary(data,source):
    results=[]
    def add(label,frame):
        for side,f in [("both",frame),*frame.groupby("side")]:
            if f.empty: continue
            p=f.profit
            results.append(dict(source=source,group=label,side=side,n=len(f),wins=(p>0).sum(),
                         tp=f.tp.sum(),pct=round(100*(p>0).mean(),2),usd=round(p.sum(),2),
                         avg_R=round(f.net_r.mean(),4),pf=round(p[p>0].sum()/-p[p<0].sum(),3) if (p<0).any() else None))
    add("all",data)
    for col in ["sample","mode"]:
        for label,g in data.groupby(col): add(("year_" if col=="sample" else "")+label,g)
    for age,frame in [("",data),("8min_",data[data.early==1])]:
        add(age+"any",frame)
        for label,v in frame.groupby("swing_h1"):
            add(age+label,v)
        for k in ["h1_aligned","h4_aligned","both"]:
            add(age+k,frame[frame[k]])
        add(age+"not_both",frame[~frame.both])
        add(age+"warm_both",frame[frame.both & (frame.h4_bars>=23)])
    add("late",data[data.early==0])
    add("last_12_full_months",data[(data["at"]>="2024-10-01")&(data["at"]<"2025-10-01")])
    for m,v in data.groupby(data["at"].dt.strftime("%Y-%m")): add(m,v)
    return pd.DataFrame(results)


def main():
    RESULT.mkdir(exist_ok=True)
    job=json.loads((FOLDER/"job.json").read_text(encoding="utf8"))
    totals=verify(archive(job))
    bars=pd.read_csv(COMMON/(TAG+"_lower_bars.csv"),sep=";",usecols=["bar_time","known_at","close"])
    bars.index=pd.to_datetime(bars.pop("bar_time"),format="%Y.%m.%d %H:%M:%S")
    bars["known_at"]=pd.to_datetime(bars.known_at,format="%Y.%m.%d %H:%M:%S")
    cutoff=bars.known_at.max()
    data=trends(pd.DataFrame(full(FOLDER,COMMON)),bars,TAG)
    assert (data[data.side=="sell"].early==1).all()
    assert len(data)==313 and round(5000+data.profit.sum(),2)==totals["ending_balance"]
    data.to_csv(RESULT/"positions.csv",index=False)
    base=pd.read_csv(OUT/"baseline_positions.csv")
    base["at"]=pd.to_datetime(base["at"],format="mixed")
    base=trends(base[base["at"]<cutoff].copy(),bars,SOURCE.name)
    report=pd.concat([summary(data,"v210"),summary(base,"v207")])
    report.to_csv(RESULT/"summary.csv",index=False)
    totals.update(last_m1_known=str(cutoff),paired=len(data),unmatched=0,verified_deals=626,
                  scope="interrupted; no final MT5 HTML",status="CENSORED_AT_STOP")
    (RESULT/"audit.json").write_text(json.dumps(totals,indent=2),encoding="utf8")
    job.update(status="CENSORED_AT_STOP",last_m1_known=str(cutoff),verified_deals=626)
    (FOLDER/"job.json").write_text(json.dumps(job,indent=2),encoding="utf8")
    print(totals)
    print(report[report.group=="all"].to_string(index=False))


if __name__=="__main__":
    main()
