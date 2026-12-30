"""Reinitialize at flat boundaries. Changes after each stop are invisible to the stepper."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from cohort import LOCAL,OUT,read,write,check
from adapter import Arm,seeds,timeline
from trial import Solo,packed,sealed
from cuts import state


def disturb(a):
    kind,v=a
    if kind=="bar":
        return kind,replace(v,h=v.h+1000,l=v.l/2)
    if kind=="external":
        k,t,f,args=v
        return kind,(k,t+1,f,tuple("1" for _ in args))
    if kind=="seed":
        seed,b,warm=v
        return kind,(replace(seed,start=replace(seed.start,origin=1.)),b,warm)
    raise ValueError(kind)


def start(arm,solo=None):
    return Arm(arm) if solo is None else Solo(solo[0].start,*solo[1:])


def apply(x,a):
    if isinstance(x,Solo):
        x.feed(a[1])
    else:
        x.consume(a)


def snapshot(x):
    if isinstance(x,Solo):
        return sha256(repr((vars(x.m),x.stamps,x.last)).encode()).digest()
    return sha256(state(x)+repr(x.sized).encode()).digest()


def prefix(arm,seq,cuts,results,digest,initial=None):
    def fresh(actions,stop):
        y=start(arm,initial)
        for j in range(stop):
            apply(y,actions[j])
        return snapshot(y)
    altered=list(map(disturb,seq))
    last_ex=max((j for j,a in enumerate(seq) if a[0]=="external"),default=-1)
    last_bar=max((j for j,a in enumerate(seq) if a[0]=="bar"),default=-1)
    x=start(arm,initial)
    for i in range(len(seq)+1):
        if i in cuts:
            expected=snapshot(x)
            digest.update(expected)
            results["cuts"]+=1
            if fresh(seq[:i],i)!=expected:
                results["diff"]+=1
            if i<=max(last_ex,last_bar):
                results["altered"]+=1
                results["future_bar"]+=int(i<=last_bar)
                if fresh(seq[:i]+altered[i:],i)!=expected:
                    results["diff"]+=1
            if i<=last_ex:
                results["future_external"]+=1
                if fresh(seq[:i]+[a for a in seq[i:] if a[0]!="external"],i)!=expected:
                    results["diff"]+=1
        if i<len(seq):
            apply(x,seq[i])
    return x


def isolated(arm,windows):
    totals=Counter(diff=0,future_external=0)
    digest=sha256()
    expected={json.loads(t)["key"]:t for t in (LOCAL/(arm+"_solo.jsonl")).read_text().splitlines()}
    for k,(initial,seq) in windows.items():
        x=start(arm,initial)
        cuts={0}
        for j,a in enumerate(seq):
            before=len(x.m.events)
            apply(x,a)
            if len(x.m.events)>before:
                cuts.update((j,j+1))
        y=prefix(arm,seq,cuts,totals,digest,initial)
        check(y.pack(k)==expected.pop(k),"solo replay drift")
    check(not expected,"solo coverage")
    return dict(arm=arm,kind="single",cases=len(windows),**totals,sha=digest.hexdigest())


def inspect(arm,targets):
    s,ids=seeds(arm)
    wanted={x["key"] for x in targets if x["dest"]==arm}
    probes={seeds(x["dest"])[0][x["key"]].start.bar:x["key"] for x in targets if x["source"]==arm}
    related=wanted|{x["owner"] for x in targets if arm in (x["source"],x["dest"])}
    expected={json.loads(t)["key"]:t for t in (LOCAL/(arm+"_dual.jsonl")).read_text().splitlines()}
    totals=Counter(diff=0,future_external=0)
    digest=sha256()
    seq=[]
    cuts=set()
    windows={}
    live={}
    observed=set()
    x=Arm(arm)

    def verify():
        if cuts:
            y=prefix(arm,seq,cuts,totals,digest)
            for k in y.results:
                check(packed(y,k)==expected[k],"dual replay drift")

    for a in timeline(arm,s,ids):
        kind,b=a
        if kind=="bar":
            for k in tuple(live):
                if live[k]>=96:
                    del live[k]
                else:
                    windows[k][1].append(a)
                    live[k]+=int(b.tf==300)
            if not (x.slots or x.recent or x.exit_seen):
                verify()
                cuts.clear()
                seq.clear()
                if x.results or x.i:
                    x=Arm(arm)
            if b.tf==60 and not x.slots and not x.exit_seen:
                continue
        if kind=="seed" and b[0].key in wanted:
            windows[b[0].key]=(b,[])
            live[b[0].key]=0
        j=len(seq)
        seq.append(a)
        before=[(o,len(o.events)) for o in x.slots.values() if o.s.key in related]
        if kind=="bar" and b.tf==300 and b.t in probes:
            observed.add(probes[b.t])
            cuts.update((j,j+1))
        if kind=="external" and b[0] in related or kind=="seed" and b[0].key in related:
            cuts.update((j,j+1))
        apply(x,a)
        if any(len(o.events)!=m for o,m in before):
            cuts.update((j,j+1))
    verify()
    check(set(windows)==wanted and observed==set(probes.values()),"probes")
    rows=[dict(arm=arm,kind="dual",cases=len(observed)+len(wanted),**totals,sha=digest.hexdigest())]
    if wanted:
        rows.append(isolated(arm,windows))
    return rows


def main():
    sealed()
    targets=read(LOCAL/"targets.csv")
    rows=[]
    for arm in ("base","A","AB"):
        rows.extend(inspect(arm,targets))
        print(arm,"checked",flush=True)
    write(OUT,"prefix",rows)
    print(rows)
    check(all(not r["diff"] for r in rows),"STOP: prefix")


if __name__=="__main__":
    main()
