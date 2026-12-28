"""Compare protective exits on the same short trades using observed executable Ask crossings."""
from collections import defaultdict
import csv
import hashlib
import json

import apex_after_one_r as src

OUT = src.ROOT / "reports/backtest/analysis/wave33_short_protection_20261226"
SPLIT = "2025-12-01"
# (partial close denominator, initial protected quarters of R, trailing step in quarters)
RULES = {
    "original": (1, 0, 0),
    "B": (0, 0, 0),
    "quarter": (4, 0, 0),
    "half": (2, 0, 0),
    "lock25": (0, 1, 0),
    "lock50": (0, 2, 0),
    "wide_steps": (0, 1, 4),
    "tight_steps": (0, 1, 2),
    "half_tight": (2, 1, 2),
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def read_csv(path, separator=";"):
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream,delimiter=separator))


def load_paths():
    meta = json.loads((OUT/"probe.json").read_text())
    assert digest(OUT/"shorts.csv")==meta["shorts_sha256"]
    features = OUT.parent/"wave33_five_r_20261226/features.csv"
    assert digest(features)==meta["features_sha256"]
    selected = {int(x["pid"]) for x in read_csv(features,",")
                if x["long_side"]=="0" and float(x["m1_ema_slope"])>0}
    positions = src.cohort()
    assert all(src.cents(d["commission"]) == (-6*src.cents(d["volume"]) if d["entry"]=="DEAL_ENTRY_IN" else 0)
               for d in src.read_rows("raw_deals"))
    by_id = {p["pid"]:p for p in positions if p["pid"] in selected and p["net"]>0}
    assert len(selected)==123 and len(by_id)==60
    assert all(p["side"]==-1 for p in positions if p["pid"] in selected)
    for row in read_csv(OUT/"shorts.csv"):
        p=by_id[int(row["pid"])]
        assert all(p[k]==int(v) for k,v in row.items())
    old = {int(x["pid"]):x for x in read_csv(src.OUT/"native_quotes.csv")}
    path = OUT/"paths.csv"
    if not path.exists():
        path = src.COMMON/(meta["tag"]+"_paths.csv")
    assert digest(path)==meta["paths_sha256"]
    paths = defaultdict(list)
    for row in read_csv(path):
        key = int(row["pid"])
        p = by_id[key]
        ms = int(row["ms"])
        move = p["entry"]-int(row["ask_points"])
        end = ms>=p["entry_ms"]+src.DAY or move<=0 or move>=5*p["risk"]
        assert int(row["terminal"])==int(end)
        if paths[key]:
            assert paths[key][-1][0]<=ms and not paths[key][-1][2]
        else:
            assert ms==p["exit_ms"] and int(row["ask_points"])==p["exit_price"]
        paths[key].append((ms,move,end))
    assert set(paths)==set(by_id)
    for key,p in by_id.items():
        ms,move,end = paths[key][-1]
        assert end
        reached = move>=5*p["risk"] and ms<=p["entry_ms"]+src.DAY
        assert reached==(int(old[key]["best_points"])>=5*p["risk"]), key
        if not reached:
            assert ms==int(old[key]["end_time"]), key
    if path.parent!=OUT:
        (OUT/"paths.csv").write_bytes(path.read_bytes())
    return positions,paths


def close_leg(p,path,denom,lock,step):
    units = p["units"]
    taken = (units+denom-1)//denom if denom else 0
    if taken==units:
        return dict(kind="FULL",ms=p["exit_ms"],net=p["net"],taken=taken,lock=0)
    risk = p["risk"]
    for ms,move,terminal in path:
        if 4*move<=lock*risk:
            kind="STOP"
        elif move>=5*risk:
            kind="TP5"
        elif terminal:
            kind="TIME"
        else:
            if step:
                level = 4*move//(step*risk)*step
                if level>=4+step:
                    lock=max(lock,level-step)
            continue
        # Price in points, lots in hundredths. Each point per unit equals one USD cent.
        remaining = units-taken
        extra = (move-(p["entry"]-p["exit_price"]))*remaining
        net = p["net"]+extra+src.rollover(p,ms,remaining)
        return dict(kind=kind,ms=ms,net=net,taken=taken,lock=lock/4)
    raise ValueError(p["pid"])


def closed_dd(trades):
    events=[]
    for t in trades:
        # All original entry commissions were $6 per lot. Allocate original swap pro rata.
        cost=6*t["units"]
        events.append((t["entry_ms"],-cost))
        first=round((t["base"]+cost)*t["taken"]/t["units"])
        if first:
            events.append((t["first_ms"],first))
        events.append((t["ms"],t["net"]+cost-first))
    assert sum(v for _,v in events)==sum(t["net"] for t in trades)
    balance=peak=500000
    dd=0
    for _,value in sorted(events,key=lambda x:x[0]):
        balance+=value
        peak=max(balance,peak)
        dd=max(dd,1-balance/peak)
    return round(dd*100,2)


def summary(trades,rule,period):
    kept=[t for t in trades if t["selected"]]
    amounts=[t["net"] for t in trades]
    streak=worst=0
    for t in sorted(trades,key=lambda x:x["ms"]):
        streak=streak+1 if t["net"]<0 else 0
        worst=max(streak,worst)
    profit=sum(max(0,x) for x in amounts)
    loss=-sum(min(0,x) for x in amounts)
    diff=[t["net"]-t["base"] for t in kept]
    return dict(rule=rule,period=period,n=len(trades),eligible=len(kept),
                wins=sum(v>0 for v in amounts),net_usd=sum(amounts)/100,
                net_r=round(sum(t["net"]/t["risk_cents"] for t in trades),3),
                pf=round(profit/loss,4),closed_dd_pct=closed_dd(trades),max_loss_streak=worst,
                reds=sum(t["net"]<0 for t in kept),zeros=sum(t["net"]==0 for t in kept),
                min_usd=min(t["net"] for t in kept)/100,
                min_r=round(min(t["net"]/t["risk_cents"] for t in kept),4),
                ge_half_r=sum(2*t["net"]>=t["risk_cents"] for t in kept),
                tp5=sum(t["kind"]=="TP5" for t in kept),timed=sum(t["kind"]=="TIME" for t in kept),
                overlap=sum(t["overlap"] for t in kept),
                red_loss_usd=sum(min(0,t["net"]) for t in kept)/100,
                net_capped_tp5=sum(t["net"]-t["excess"] for t in trades)/100,
                vs_B_on_5r=sum(t["net"]-t["b_net"] for t in kept if t["b_tp5"])/100,
                vs_B_else=sum(t["net"]-t["b_net"] for t in kept if not t["b_tp5"])/100,
                reds_extra_005r=sum(t["net"]<0.05*t["risk_cents"] for t in kept if t["kind"]!="FULL"),
                net_extra_005r=round((sum(amounts)-sum(.05*t["risk_cents"] for t in kept if t["kind"]!="FULL"))/100,2),
                net_skip_top2=round((sum(amounts)-sum(sorted(diff,reverse=True)[:2]))/100,2))


def main():
    pos,paths=load_paths()
    b={p["pid"]:close_leg(p,paths[p["pid"]],*RULES["B"]) for p in pos if p["pid"] in paths}
    results=[]
    detail=[]
    for rule,params in RULES.items():
        trades=[]
        for p in pos:
            key=p["pid"]
            if key in paths:
                x=close_leg(p,paths[key],*params)
                x.update(b_net=b[key]["net"],b_tp5=b[key]["kind"]=="TP5")
            else:
                x=dict(kind="UNCHANGED",ms=p["exit_ms"],net=p["net"],taken=p["units"],lock=0)
            x.update(rule=rule,pid=key,selected=key in paths,base=p["net"],risk_cents=p["risk"]*p["units"],
                     first_ms=p["exit_ms"],entry_ms=p["entry_ms"],
                     excess=(paths[key][-1][1]-5*p["risk"])*(p["units"]-x["taken"]) if x["kind"]=="TP5" else 0,
                     units=p["units"],entry_date=str(src.date(p["entry_ms"])),
                     overlap=any(p["exit_ms"]<other["entry_ms"]<x["ms"] for other in pos))
            trades.append(x)
            if key in paths:
                detail.append(x)
        for period,subset in [("all",trades),("early",[t for t in trades if t["entry_date"]<SPLIT]),
                               ("late",[t for t in trades if t["entry_date"]>=SPLIT]),
                               ("from_aug24",[t for t in trades if t["entry_date"]>="2024-08-01"])]:
            results.append(summary(subset,rule,period))
    assert results[0]["net_usd"]==-956.05 and results[4]["tp5"]==23
    src.write_table(OUT/"comparison.csv",results)
    src.write_table(OUT/"exit_details.csv",detail)
    for x in results[::4]:
        print(x["rule"],x["net_usd"],x["pf"],x["reds"],x["min_r"],x["tp5"])


if __name__=="__main__":
    main()
