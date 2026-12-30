"""Run once before simulation. No partner or outcome loaded for splitting."""
from collections import Counter
from protocol import (SEED, OUT, manifest, membership, project, write, check,
                      epoch, digest, sha)
from tape import bars

LOCAL=OUT/"local"


def freeze():
    labels,anon=membership()
    seeds={}
    exits={}
    for k,n,r in project(labels,{"WAVE1_BREAK","EXIT"}):
        at=epoch(r["event_at"])
        if r["event_type"]=="EXIT":
            exits[k]=max(exits.get(k,0),at)
            continue
        t=epoch(r["upper_break_bar_time"])
        ak=epoch(r["wave1_start_known_at"])
        price=float(r["wave1_start_price"])
        check(k not in seeds and at==epoch(r["candidate_detected_at"]) and
              t+300==epoch(r["upper_break_confirmed_at"])<=at and 0<ak<=at
              and round(price,2)==price and r["direction"] in ("LONG","SHORT"),n)
        seeds[k]=dict(key=k,d=1 if r["direction"]=="LONG" else -1,bar=t,seen=at,
                      origin=epoch(r["wave1_start_time"]),price=price,known=ak)
    check(seeds.keys()==labels.keys(),"missing seeds")
    upper=list(bars(300,Counter(),[]))
    idx={b.t:i for i,b in enumerate(upper)}
    windows=[]
    masks=[]
    for k,s in list(seeds.items())+[("",dict(bar=t,d=d)) for t,d in anon]:
        i=idx[s["bar"]]
        check(i>=4 and (not k or upper[i].at==s["seen"]),"clock")
        if not k:
            masks.append(dict(bar=s["bar"],d=s["d"]))
        left=min(upper[i-4].t,s.get("origin",s["bar"]))
        right=max(upper[min(i+96,len(upper)-1)].at,exits.get(k,0))
        windows.append((left,right,s["bar"],k))
    groups=[]
    end=0
    for left,right,t,k in sorted(windows):
        if left>end:
            groups.append([])
        groups[-1].append((t,k))
        end=max(right,end)
    groups.sort(key=lambda g:digest(SEED+"|"+str(min(t for t,k in g))))
    sizes=[sum(labels.get(k)=="positive" for t,k in g) for g in groups]
    cut=min(range(len(groups)+1),key=lambda i:(abs(sum(sizes[:i])-180),sum(sizes[:i])))
    assignment=[]
    for j,g in enumerate(groups):
        for t,k in g:
            if k:
                assignment.append(dict(key=k,arm="dev" if j<cut else "check",component=j,label=labels[k]))
    design=[]
    for arm in ("dev","check"):
        rows=[x for x in assignment if x["arm"]==arm]
        c=Counter(x["label"] for x in rows)
        design.append(dict(arm=arm,components=len({x["component"] for x in rows}),
                           candidates=len(rows),positive=c["positive"],negative=c["negative"]))
    print(design)
    write(LOCAL,"assignment",assignment)
    write(LOCAL,"seeds",list(seeds.values()))
    write(LOCAL,"barriers",masks)
    write(OUT,"manifest",manifest())
    write(OUT,"design",design)
    write(OUT,"assignment_digest",[dict(name=f,sha=sha(LOCAL/(f+".csv"))) for f in
                                   ("assignment","seeds","barriers")])


if __name__=="__main__":
    freeze()
