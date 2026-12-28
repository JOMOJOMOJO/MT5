"""Exploratory M1 entry timing replay on the two fixed v2.09 short cohorts."""
from collections import Counter
from datetime import datetime, timezone
import json
from apex_after_one_r import COMMON, ROOT, cents, write_table
from ema_prior import SOURCES, read
from native_ema import rows, sha

OUT = ROOT / "reports/backtest/analysis/wave33_entry_timing_20261228"
ARMS = {"now":0,"delay1":1,"delay3":3,"delay5":5,"pullback":-1}
DAY = 1440


def stamp(minute):
    return datetime.fromtimestamp(minute*60,timezone.utc).strftime("%Y.%m.%d %H:%M:%S").encode()


def windows(folder, trades):
    source = COMMON/(folder.name+"_lower_bars.csv")
    assert sha(source)==json.loads((folder/"native.json").read_text(encoding="utf8"))["lower_sha256"]
    times = [int(t["entry_ms"])//60000 for t in trades]
    assert times==sorted(set(times))
    # Retain only minutes that can be reached within 24 hours and five minutes.
    bars, i = {}, 0
    lo,hi = stamp(times[i]),stamp(times[i]+DAY+5)
    with source.open("rb") as f:
        assert next(f).strip().endswith(b"bar_time;closed_at;known_at;open;high;low;close")
        for line in f:
            key = line.split(b";",3)[2]
            if key<lo: continue
            if key>=hi:
                i+=1
                while i<len(times) and key>=stamp(times[i]+DAY+5): i+=1
                if i==len(times): break
                lo,hi=stamp(times[i]),stamp(times[i]+DAY+5)
                if key<lo: continue
            minute = int(datetime.fromisoformat(key.decode().replace(".","-")).replace(tzinfo=timezone.utc).timestamp())//60
            bars[minute] = tuple(round(float(x)*100) for x in line.split(b";")[5:8])
    for t,start in zip(trades,times):
        yield t,{j:bars[start+j] for j in range(DAY+5) if start+j in bars}


def replay(bars, entry, stop, peak, spread, delay, fixed_width=False):
    trigger = entry-(stop-entry)
    limit = entry + (stop-entry+4)//5
    is_limit = delay == -1
    if is_limit:
        for j in range(5):
            if j not in bars: return "gap",None
            op,high,low=bars[j]
            if op+spread<=trigger or op+spread>=stop: return "expired",None
            if high>=limit:
                # An earlier downside excursion may have preceded the first limit fill.
                if op<limit and low+spread<=trigger: return "uncertain",limit
                delay=j
                break
            if low+spread<=trigger: return "expired",None
        else: return "no_return",None
        price=limit
    else:
        for j in range(delay):
            if j not in bars: return "gap",None
            _,high,low=bars[j]
            if low+spread<=trigger or high+spread>=stop: return "expired",None
        if delay not in bars: return "gap",None
        price=bars[delay][0] if delay else entry
        if price+spread<=trigger or price+spread>=stop: return "expired",None
    target=2*price-stop
    if target<peak: return "no_room",None
    if fixed_width:
        # Diagnostic on identical fills, even if this benchmark is past wave 1.
        target=price-(stop-entry)
    for j in range(delay,DAY+delay):
        if j not in bars: continue
        op,high,low=bars[j]
        if j!=delay:
            if op+spread>=stop: return "sl",price
            if op+spread<=target: return "hit",price
        if high+spread>=stop and low+spread<=target: return "uncertain",price
        if high+spread>=stop: return "sl",price
        if low+spread<=target:
            if j==delay and is_limit and op<price: return "uncertain",price
            return "hit",price
    return "timeout",price


def analyze(label, folder):
    trades=read(folder)
    fill={x["position"]:x for x in rows(folder/"runner.csv") if x["event"]=="FILL"}
    peak={x["position_id"]:cents(x["peak_price"]) for x in rows(folder/"wave1_cap.csv") if x["phase"]=="FILL_OFF"}
    for t,bars in windows(folder,trades):
        pid=t["pid"]
        f=fill[pid]
        entry,risk=int(t["entry"]),int(t["risk"])
        spread=cents(f["ask"])-cents(f["bid"])
        assert entry==cents(f["bid"])==bars[0][0] and entry-peak[pid]>=risk and spread>=0
        start,end=int(t["entry_ms"])//60000,int(t["exit_ms"])//60000
        # Exclude the exit minute: its low may be printed after the stop.
        pre=[entry-low-spread for j,(_,_,low) in bars.items() if j<end-start]
        mfe=max([0]+pre)/risk
        for name,delay in ARMS.items():
            result,price=replay(bars,entry,entry+risk,peak[pid],spread,delay)
            fixed,same=replay(bars,entry,entry+risk,peak[pid],spread,delay,True)
            assert same==price
            yield dict(sample=label,pid=pid,arm=name,original_hit=int(t["hit"]),result=result,
                       fixed_width=fixed,
                       entry=entry,sim_entry=price,stop=entry+risk,spread=spread,
                       open_diff=bars[0][0]-entry,peak=peak[pid],pre_exit_mfe_R=round(mfe,5) if t["hit"]=="0" else "",
                       mfe_band=min(4,int(mfe*4)) if t["hit"]=="0" else "")


def main():
    data=[r for label,folder in SOURCES.items() for r in analyze(label,folder)]
    stats,paired=[],[]
    for label in [*SOURCES,"all"]:
        for arm in ARMS:
            g=[r for r in data if r["arm"]==arm and label in (r["sample"],"all")]
            c=Counter(r["result"] for r in g)
            n=sum(r["sim_entry"] is not None for r in g)
            assert n==sum(c[k] for k in ("sl","hit","timeout","uncertain"))
            for name,sign in (("higher",1),("lower",-1),("same",0)):
                sub = [r for r in g if r["sim_entry"] is not None and
                       (r["sim_entry"]>r["entry"])-(r["sim_entry"]<r["entry"])==sign]
                if sub:
                    paired.append(dict(sample=label,arm=arm,short_entry=name,n=len(sub),
                                       actual_hits=sum(r["original_hit"] for r in sub),
                                       simulated_hits=sum(r["result"]=="hit" for r in sub),
                                       fixed_hits=sum(r["fixed_width"]=="hit" for r in sub),
                                       fixed_uncertain=sum(r["fixed_width"]=="uncertain" for r in sub)))
            stats.append(dict(sample=label,arm=arm,n=n,hit=c["hit"],uncertain=c["uncertain"],
                              pct=round(100*c["hit"]/n,2),upper_pct=round(100*(c["hit"]+c["uncertain"])/n,2),
                              skipped_hit=sum(r["original_hit"] for r in g if r["sim_entry"] is None),
                              skipped_miss=sum(1-r["original_hit"] for r in g if r["sim_entry"] is None),
                              gained=sum(not r["original_hit"] and r["result"]=="hit" for r in g),
                              lost=sum(r["original_hit"] and r["result"] in ("sl","timeout") for r in g),
                              **{k:c[k] for k in ("timeout","expired","no_room","gap","no_return")}))
    OUT.mkdir(exist_ok=True)
    write_table(OUT/"detail.csv",data)
    write_table(OUT/"results.csv",stats)
    write_table(OUT/"paired.csv",paired)
    print((OUT/"results.csv").read_text())
    print(Counter((r["sample"],r["mfe_band"]) for r in data if r["arm"]=="now" and not r["original_hit"]))
    print("entry open mismatch",Counter(r["open_diff"] for r in data if r["arm"]=="now"))


if __name__=="__main__":
    main()
