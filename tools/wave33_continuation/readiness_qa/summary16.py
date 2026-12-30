"""First frozen R16-A results. No P&L or execution outcome used."""
from collections import Counter, defaultdict
from statistics import median
import json
from scope16 import BASE,LOCAL,OUT,TARGET,check,read,write,sha
from forecast16 import DATA,sealed
from window16 import state

STATES=("hit","unknown_order","unknown_gap","unknown_start","unknown_clock","unknown_selection",
        "left","invalid_start","no_interval","no_possible_loss","not_lost","censored")
STAGES=("A","B","C","D","S","E_post","F","G","strict","H")
FLAGS=("risk","reward","missing","gap","multi","ambiguous","tie","start_missing","recovery",
       "again","earlier","anchor_earlier","same_price","same_signal","wait_c","wait_d",
       "wait_b","extended","post_before","post_right","post_later","G_ge","G_lt","line_ge")


def groups(data):
    yield "all",data
    for name in TARGET:
        if name!="all":
            yield name,[r for r in data if name in (r["group"],r["focus"])]


def strata(g):
    yield "total",g
    for axis in ("year","side","method","first_mode","quality","delay","gap_seen"):
        for name in sorted({r[axis] for r in g}):
            yield axis+"="+name,[r for r in g if r[axis]==name]
    split=defaultdict(list)
    for r in g:
        split["_".join(r[k] for k in ("year","side","method"))].append(r)
    yield from sorted(split.items())


def at_time(r,t,b):
    if not t:
        return "absent",None,None
    q=next((q for q in reversed(r["episodes"]) if q["B"]<=t),None)
    bars=[p for p in r["receipts"] if p[1]==t]
    if not bars or len(bars)>1:
        return "missing",None,None
    if not q or not any(at==t for at,_,_ in q["bars"]):
        return "wave_unknown",None,None
    x=(bars[0][-1]-q["mark"][-1])*r["d"]
    return state(q["H"],x,b),q["H"],q["H"]-2*x-b


def describe(r,a,label,pad):
    k=r["key"]
    f=r["first"]
    signal=r["signal"]
    meta=dict(key=k,group=label["group"],focus=label["focus"],year=a["year"],side=a["side"],
              method=a["method"],chain=a["chain"],quality=a["quality"],delay=a["delay"],
              gap_seen=a["gap"],first_mode=f["mode"] if f else "none",pad=pad)
    v=r.get(str(pad),{})
    ep=r["episodes"]
    j=f["j"] if f else len(ep)-1
    q=ep[j] if ep else {}
    H=signal["t"] if signal else 0
    # No strict line: final observed episode is descriptive only.
    ts={k:q.get(k,0) for k in ("A","B","C","D","S")}
    ts.update(G=f["G"] if f else 0,F=f["F"] if f else 0,H=H,strict=f["usable"] if f else 0,
              E_post=next((at for t,at,_ in r["receipts"] if f and t==f["E"]),0))
    points={k:at_time(r,t,pad) for k,t in ts.items()}
    flags=Counter({k:int(bool(v.get(k))) for k in FLAGS})
    if f:
        flags.update(start_missing=int(v["start"] in ("missing","multiple")),
                     earlier=int(j>0),anchor_earlier=int(f["E"]<q["mark"][3]),
                     same_price=int(bool(q["pivot"]) and q["pivot"]!=q["mark"][3]),
                     same_signal=int(bool(signal) and signal["j"]==j),
                     wait_c=int(q["S"]==q["C"]),wait_d=int(q["S"]==q["D"]),
                     wait_b=int(q["S"]==q["B"]),extended=int(q["mark"][0]>0),
                     G_ge=int(points["G"][0]=="ge"),G_lt=int(points["G"][0]=="lt"),
                     line_ge=int(state(q["H"],r["d"]*(f["level"]-q["mark"][-1])+1,pad)=="ge"))
        for col in ("recovery","again"):
            flags[col]=int(v["status"]=="hit" and v[col]>0)
        if v["status"]=="hit":
            flags["post_before" if v["loss"]<ts["E_post"] else
                  "post_right" if v["loss"]<ts["F"] else "post_later"]=1
    prior=ep[:j] if j>0 else []
    return dict(**meta,status=v.get("status","censored"),start=v.get("start","none"),
                episodes=len(ep),prior=len(prior),prior_ready=sum(bool(x["S"]) for x in prior),
                s_to_g=ts["G"]-ts["S"] if ts["S"] and ts["G"] else None,
                s_to_loss=v["loss"]-ts["S"] if v.get("status")=="hit" else None,
                wave1=r["d"]*(q["mark"][2]-r["origin"]) if q else None,
                wave2=q.get("H"),points=points,**flags)


def mid(values):
    v=[x for x in values if x is not None]
    return median(v) if v else ""


def measure(g):
    counts=Counter(r["status"] for r in g)
    check(set(counts)<=set(STATES),"unexpected status")
    l=counts["hit"]
    u=l+sum(v for k,v in counts.items() if k.startswith("unknown"))
    return dict(n=len(g),components=len({r["chain"] for r in g}),
                L=l,U=u,L_pct=round(100*l/len(g),3),U_pct=round(100*u/len(g),3),
                **{k:counts[k] for k in STATES})


def main():
    sealed()
    v,=read(OUT/"verification.csv")
    c,=read(OUT/"cuts.csv")
    check(v["n"]==c["n"]=="1846" and v["failed"]==c["diff"]=="0" and v["r15_same"]=="1"
          and v["late"]=="2" and int(c["cuts"])>=int(c["mutated"])>=1846,"STOP")
    check(sha(LOCAL/"labels.csv")==read(OUT/"scope.csv")[0]["sha"],"labels")
    labels={r["key"]:r for r in read(LOCAL/"labels.csv")}
    ref={r["key"]:r for r in read(BASE/"diagnosis.csv")}
    totals=[]
    flags=[]
    points=[]
    beginnings=[]
    for pad in (30,0):
        data=[]
        with DATA.open() as f:
            for line in f:
                r=json.loads(line)
                data.append(describe(r,ref[r["key"]],labels[r["key"]],pad))
        for group,g in groups(data):
            check(len(g)==TARGET[group],"population")
            base=dict(pad=pad,group=group)
            for stratum,subset in strata(g):
                totals.append(dict(**base,stratum=stratum,**measure(subset)))
            for name,n in sorted(Counter(x["start"] for x in g).items()):
                beginnings.append(dict(**base,at_s=name,n=n,base=len(g)))
            flags.append(dict(**base,n=len(g),**{k:sum(r[k] for r in g) for k in (*FLAGS,"episodes","prior","prior_ready")},
                              **{"median_"+k:mid(x[k] for x in g) for k in ("s_to_g","s_to_loss","wave1","wave2")}))
            for st in STAGES:
                vs=[x["points"][st] for x in g]
                cs=Counter(p[0] for p in vs)
                points.append(dict(**base,stage=st,base=len(g),**{k:cs[k] for k in
                    ("absent","missing","wave_unknown","risk","reward","ge","lt")},
                    n_width=sum(p[1] is not None for p in vs),median_width=mid(p[1] for p in vs),
                    median_margin=mid(p[2] for p in vs)))
    for name,rows in (("bounds",totals),("contexts",flags),("stages",points),("starts",beginnings)):
        write(OUT,name,rows)
    for v in totals:
        if v["stratum"]=="total" and v["group"]=="main":
            print("PRIMARY" if v["pad"] else "SENSITIVITY",v)
            if v["pad"]:
                print("R16-A", "PASS" if v["L"]>=319 else "FAIL" if v["U"]<319 else "BLOCK")


if __name__=="__main__":
    main()
