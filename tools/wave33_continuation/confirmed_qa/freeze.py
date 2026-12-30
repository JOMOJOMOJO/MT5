"""Run once before simulation. No partner or outcome loaded for splitting."""
from collections import Counter
from scope import (OUT, LOCAL, PRIOR, LANES, project, write, check, read, sources,
                   epoch, digest, sha)
from protocol import splitfile
from tape import bars
SEED="331212"


def freeze():
    old=splitfile()
    labels={k:r["label"] for k,r in old.items()}
    with (LANES/"keys.csv").open("rb") as fp:
        next(fp)
        for line in fp:
            if line.rstrip().endswith(b",ACTIVE_SETUP_SAME_DIRECTION"):
                continue
            k=line.split(b",",1)[0].decode()
            labels.setdefault(k,"confirmed")
    check(Counter(labels.values())==dict(negative=3109,positive=892,confirmed=34),"population")
    check(sha(PRIOR/"local/prediction.jsonl")==read(PRIOR/"seal.csv")[0]["sha"],"baseline")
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
    for k,s in seeds.items():
        i=idx[s["bar"]]
        check(i>=4 and (not k or upper[i].at==s["seen"]),"clock")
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
    sizes=[sum(labels.get(k)=="confirmed" for t,k in g) for g in groups]
    cut=min(range(len(groups)+1),key=lambda i:(abs(sum(sizes[:i])-8),sum(sizes[:i])))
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
                           candidates=len(rows),positive=c["positive"],negative=c["negative"],confirmed=c["confirmed"],
                           old_dev=sum(old.get(r["key"],{}).get("arm")=="dev" for r in rows),
                           old_check=sum(old.get(r["key"],{}).get("arm")=="check" for r in rows)))
    print(design)
    write(LOCAL,"assignment",assignment)
    write(LOCAL,"seeds",list(seeds.values()))
    write(OUT,"inputs",sources())
    write(OUT,"design",design)
    paths={"assignment.csv":LOCAL/"assignment.csv","seeds.csv":LOCAL/"seeds.csv"}
    for name in ("prediction.jsonl","dev_individual.csv","check_individual.csv"):
        paths["old/"+name]=PRIOR/"local"/name
    write(OUT,"frozen",[dict(file=f,sha=sha(path)) for f,path in paths.items()])


if __name__=="__main__":
    freeze()
