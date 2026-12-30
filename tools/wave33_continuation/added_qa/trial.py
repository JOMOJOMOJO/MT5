"""Sealed output only. No recorded terminal, line, conflicting peer or stop time."""
from itertools import groupby
import json
from cohort import HERE,OUT,LOCAL,PRELOCAL,check,guard,sha,digest,write,read,ARMS
from adapter import Arm,timeline,seeds
from engine import Lane
from forecast import line


def code():
    return [dict(file=n+".py",sha=digest((HERE/(n+".py")).read_text(encoding="utf8")))
            for n in ("cohort","adapter","trial","test_arms")]


def packed(book,k):
    return line(book,k,book.results[k])


def clock(a):
    kind,v=a
    return v[1] if kind=="external" else v[1].at if kind=="seed" else v.at


def save(name,rows):
    file=LOCAL/(name+".jsonl")
    with file.open("x",encoding="utf8",newline="") as f:
        for r in rows:
            f.write(r+"\n")
    return sha(file)


class Solo:
    def __init__(self,start,b,warm):
        self.m=Lane(start,warm,b)
        self.stamps=[b.order()]
        self.last=b.order()

    def feed(self,b):
        if not self.m.done:
            self.m.feed(b)
            self.last=b.order()
            self.stamps.extend([b.order()]*(len(self.m.events)-len(self.stamps)))

    def pack(self,k):
        return json.dumps(dict(key=k,events=self.m.events,stamps=self.stamps,
                               last=self.last,done=self.m.done),separators=(",",":"))


def step(x,a,probes,owners):
    kind,b=a
    if kind=="bar" and b.tf==60 and not x.slots and not x.exit_seen:
        return
    x.consume(a)
    if kind=="bar" and b.tf==300 and b.t in probes:
        k,d=probes[b.t]
        o=x.slots.get(d)
        owners[k]=(b.at,o.s.key if o else "",bool(o and o.held),bool(o and o.pending))


def forecast(arm,targets):
    s,ids=seeds(arm)
    wanted={r["key"] for r in targets if r["dest"]==arm}
    probes={}
    for r in targets:
        if r["source"]==arm:
            # The admission time and side are common-key sampling coordinates only.
            z=seeds(r["dest"])[0][r["key"]].start
            probes[z.bar]=(r["key"],z.d)
    x,y=Arm(arm),Arm(arm)
    owners={}
    alternate={}
    isolated={}
    ties=0
    for at,it in groupby(timeline(arm,s,ids),clock):
        batch=list(it)
        exits=[a for a in batch if a[0]=="external" and a[1][2]=="EXIT"]
        if exits and any(a[0]=="bar" for a in batch):
            check(all(k[1][0] in y.results and y.results[k[1][0]].held for k in exits),"callback sequence")
            ties+=1
        for a in batch:
            kind,b=a
            if kind=="bar":
                for solo in isolated.values():
                    solo.feed(b)
            elif kind=="seed" and b[0].key in wanted:
                u,first,warm=b
                isolated[u.key]=Solo(u.start,first,warm)
            step(x,a,probes,owners)
        for a in (exits+[a for a in batch if a not in exits] if exits else batch):
            step(y,a,probes,alternate)
    check(s.keys()==x.results.keys()==y.results.keys() and isolated.keys()==wanted,"prediction coverage")
    check(owners.keys()=={k for k,d in probes.values()},"owner coverage")
    changed=[k for k in s if packed(x,k)!=packed(y,k) or x.sized.get(k)!=y.sized.get(k)]
    delta=[k for k in owners if owners[k]!=alternate[k]]
    dual=save(arm+"_dual",(packed(x,k) for k in x.results))
    single=save(arm+"_solo",(v.pack(k) for k,v in isolated.items()))
    side=save(arm+"_context",[json.dumps(dict(owners=owners,sized=x.sized,changed=changed,delta=delta),
                                        sort_keys=True)])
    return dict(arm=arm,n=len(s),solo=len(isolated),dual_sha=dual,solo_sha=single,
                context_sha=side,ties=ties,ambiguous=len(changed)+len(delta))


def sealed():
    guard()
    check(read(OUT/"model.csv")==code(),"implementation drift")
    records=read(OUT/"seal.csv")
    check(tuple(x["arm"] for x in records)==ARMS,"missing run")
    for r in records:
        for kind in ("dual","solo","context"):
            check(sha(LOCAL/(r["arm"]+"_"+kind+".jsonl"))==r[kind+"_sha"],"forecast drift")


if __name__=="__main__":
    guard()
    write(OUT,"model",code())
    targets=read(LOCAL/"targets.csv")
    rows=[]
    for arm in ("inside","base","A","AB"):
        r=forecast(arm,targets)
        rows.append(r)
        print(arm,r["n"],"predictions",flush=True)
        if arm=="inside":
            check(r["dual_sha"]==sha(PRELOCAL/"sealed.jsonl"),"4035 regression STOP")
    write(OUT,"seal",sorted(rows,key=lambda r:ARMS.index(r["arm"])))
    sealed()
