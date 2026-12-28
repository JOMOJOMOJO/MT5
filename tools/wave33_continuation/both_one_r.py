"""Compare archived Wave33 v2.07 and both-side M1 reaction opportunities. Offline only."""
import csv
from collections import defaultdict
from pathlib import Path
import shutil
import sys
import json
import numpy as np
import pandas as pd
from apex_after_one_r import ROOT, SOURCE, COMMON, cents
from native_ema import rows, sha, native
from ema_entry_quality import signals, FMT

OUT=ROOT/"reports/backtest/runs/wave33_both_1r_20261228"
OLD=ROOT/"reports/optimization/wave33_structure_entry_2024h2_2025/20261204_005628_UTC_3c7cca59"
def hourly(path):
    b=pd.read_csv(path,sep=";",usecols=["bar_time","known_at","high","low","close"])
    b.index=pd.to_datetime(b.pop("bar_time"),format=FMT)
    b["known_at"]=pd.to_datetime(b.known_at,format=FMT)
    h=b.resample("60min",label="right",closed="left").agg(
        dict(high="max",low="min",close="last",known_at="max")).dropna()
    h["known_at"]=h.known_at.where(h.known_at>=h.index,h.index)
    return h


def snapshot(e,h):
    start=pd.Timestamp(e["wave1_start_time"].replace(".","-"))
    before=h[h.known_at<=start].tail(72)
    assert all(e[k] and e[k]<=e["event_at"] for k in
               ("signal_known_at","wave1_peak_known_at","wave1_start_known_at","wave2_extreme_known_at"))
    d={"LONG":1,"SHORT":-1}[e["direction"]]
    price=float(e["wave1_peak_price"])
    extreme=before.high if d==1 else before.low
    v=extreme.to_numpy()*d
    levels=[x for j,x in enumerate(v) if j>=2 and j<len(v)-2 and x>max(v[j-2:j]) and x>=max(v[j+1:j+3])]
    c=before.close.shift()
    tr=np.maximum(before.high,c)-np.minimum(before.low,c)
    atr=tr.tail(14).mean()
    gap=(price*d-min(levels,key=lambda x:abs(price*d-x)))/atr if levels and len(before)>=15 and atr>0 else np.nan
    delay=(pd.Timestamp(e["event_at"].replace(".","-"))-pd.Timestamp(e["wave2_extreme_time"].replace(".","-"))).total_seconds()/60
    return dict(early=int(delay<=8),delay=delay,shallow=int(0<gap<=.25),gap=gap,history=len(before),
                mode=e["lower_recognition"],side="buy" if d>0 else "sell")


def archived():
    for label in ["year2024h2","year2025"]:
        f=OLD/label
        items=[t for t in csv.DictReader((f/"positions.csv").open()) if t["arm"]=="2" and float(t["apex_room_r"])>=1-1e-7]
        files=f/"arm2/source"
        sig=signals(next(files.glob("*_events.csv")),{t["setup_id"] for t in items})
        h=hourly(next(files.glob("*_lower_bars.csv")))
        for t in items:
            e=sig[t["setup_id"]]
            yield dict(sample=label,setup=t["setup_id"],at=t["entry_at"],profit=float(t["net_cash"]),
                       net_r=float(t["net_r"]),tp=int(float(t["planned_tp_r"])>=1-1e-7),**snapshot(e,h))


def full(folder, source):
    tag=folder.name
    def log(key):
        return rows(folder/(tag+"_"+key+".csv"))
    caps={x["position_id"]:x for x in log("wave1_cap") if x["phase"]=="FILL_OFF"}
    book=defaultdict(list)
    for t in log("raw_deals"):
        book[t["position_id"]].append(t)
    assert len(book)==len(caps)
    sig=signals(source/(tag+"_events.csv"),{g[0]["setup_id"] for g in book.values()})
    h=hourly(source/(tag+"_lower_bars.csv"))
    for pid,(a,b) in book.items():
        assert a["entry"]=="DEAL_ENTRY_IN" and b["entry"]=="DEAL_ENTRY_OUT" and a["volume"]==b["volume"]
        cap=caps[pid]
        e=sig[a["setup_id"]]
        entry=cents(a["price"])
        sign=1 if a["type"]=="DEAL_TYPE_BUY" else -1
        risk=sign*(entry-cents(cap["original_sl"]))
        assert risk>0 and sign*(cents(cap["peak_price"])-entry)>=risk
        assert cents(cap["selected_tp"])==entry+sign*risk and sign=={"LONG":1,"SHORT":-1}[e["direction"]]
        assert int(a["time_msc"])>=pd.Timestamp(e["event_at"].replace(".","-")).value//1000000
        profit=sum(cents(t[k]) for t in (a,b) for k in ("profit","commission","swap","fee"))
        at=pd.to_datetime(int(a["time_msc"]),unit="ms")
        yield dict(pid=pid,sample=str(at.year-(at.month<12))+"-12",setup=a["setup_id"],at=at,
                   profit=profit/100,net_r=profit/(risk*cents(a["volume"])),tp=int(b["reason"]=="DEAL_REASON_TP"),
                   **snapshot(e,h))


def summarize(data,name):
    data.to_csv(OUT/(name+"_positions.csv"),index=False)
    summary=[]
    for key,g in list(data.groupby("sample"))+[("all",data)]:
        for side,b in list(g.groupby("side"))+[("both",g)]:
            for branch,v in [("all",b),("early",b[b.early==1]),("shallow",b[b.shallow==1]),
                             ("other",b[b.shallow==0]), *list(b.groupby("mode"))]:
                if v.empty: continue
                p=v.profit
                summary.append(dict(period=key,side=side,branch=branch,n=len(v),wins=int((p>0).sum()),
                   win_pct=round(100*(p>0).mean(),2),net=round(p.sum(),2),mean_R=round(v.net_r.mean(),4),
                   pf=round(p[p>0].sum()/-p[p<0].sum(),4) if (p<0).any() else None,
                   **{("planned_at_least_1r" if name=="old_reaction" else "tp_exits"):int(v.tp.sum())}))
    s=pd.DataFrame(summary)
    s.to_csv(OUT/(name+"_summary.csv"),index=False)
    print(s[((s.period=="all") & (s.branch!="NORMALIZED_COUNTERTREND")) |
            ((s.period!="all") & (s.branch=="all"))].to_string(index=False))


def collect(tag):
    assert tag.startswith("w33both_") and tag.isidentifier()
    folder=OUT/tag
    job=json.loads((folder/"job.json").read_text(encoding="utf8"))
    runtime=Path(job["runtime"])
    assert sha(runtime/"MQL5/Experts/Wave33BothOneR.ex5")==job["ex5_sha256"]
    assert sha(runtime/"MQL5/Profiles/Tester"/(tag+".set"))==job["preset_sha256"]
    info,deals=native(runtime/job["report"])
    for key in ("config","raw_deals","wave1_cap","daytrade","relative_cost_risk"):
        fn=tag+"_"+key+".csv"
        shutil.copyfile(COMMON/fn,folder/fn)
    config={r["parameter"]:r["value"] for r in rows(folder/(tag+"_config.csv"))}
    assert config["ea_version"]=="2.10" and config["short_max_age_minutes"]=="8"
    assert config["lower_recognition_mode"]=="W33_NORMALIZED_OR_SIMPLE"
    raw=list(rows(folder/(tag+"_raw_deals.csv")))
    assert len(raw)==len(deals)==info["deals"]
    for t,u in zip(raw,deals):
        assert t["deal_ticket"]==u["deal"]
        for k in ("price","volume","commission","profit","swap"):
            assert cents(t[k])==cents(u[k])
    df=pd.DataFrame(full(folder,COMMON))
    assert len(df)==info["count"] and abs(df.profit.sum()-info["net_usd"])<.005
    assert (df.loc[df.side=="sell","delay"].between(0,8)).all()
    assert set(df.side)=={"buy","sell"}
    summarize(df,"both")
    years=df.groupby("sample").size().to_dict()
    assert set(years)=={"2023-12","2024-12","2025-12"}
    info.update(counts=years,min150=min(years.values())>=150,min240=min(years.values())>=240)
    (folder/"native.json").write_text(json.dumps(info,indent=2,ensure_ascii=False),encoding="utf8")
    job.update(status="RECONCILED",verified_deals=len(deals))
    (folder/"job.json").write_text(json.dumps(job,indent=2),encoding="utf8")


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--collect":
        collect(sys.argv[2])
        sys.exit()
    OUT.mkdir(exist_ok=True)
    result=json.loads((SOURCE/"result.json").read_text(encoding="utf8"))
    for fn,expected in result["evidence_sha256"].items():
        assert sha(SOURCE/fn)==expected
    base=pd.DataFrame(full(SOURCE,COMMON))
    assert len(base)==467 and round(base.profit.sum(),2)==-956.05
    summarize(base,"baseline")
    summarize(pd.DataFrame(archived()),"old_reaction")
