"""As-of input adapter. Only admission attributes, accepted bars and exogenous facts."""
from collections import Counter, defaultdict, deque
from heapq import merge
import re
from protocol import OUT, check, read, sha, verify, project, epoch
from tape import Start, Bar, bars
from slots import Seed


def admissions():
    verify()
    folder=OUT/"local"
    for r in read(OUT/"assignment_digest.csv"):
        if r["name"] in ("seeds","barriers"):
            check(sha(folder/(r["name"]+".csv"))==r["sha"],"admission hash")
    s={}
    for r in read(folder/"seeds.csv"):
        k=r["key"]
        s[k]=Seed(k,Start(int(r["d"]),int(r["origin"]),float(r["price"]),int(r["bar"]),
                          int(r["seen"])),int(r["known"]))
    return s,read(folder/"barriers.csv")


def measurements(s,counts):
    batches=defaultdict(list)
    admission_rows={}
    for k,n,r in project(s,{"RISK_CHECK","MATURITY_CHECK","H1_PREORDER","ORDER","FILL",
                            "EXIT","WAVE1_BREAK"}):
        at,kind=epoch(r["event_at"]),r["event_type"]
        if kind=="WAVE1_BREAK":
            admission_rows[at]=n
            continue
        args=()
        if kind=="RISK_CHECK":
            args=tuple(float(r[f]) for f in ("entry_price","tp_rr_price","sl_price"))
        if kind=="MATURITY_CHECK":
            args=tuple(float(re.search(r"(?:^| )"+f+r"=([^ ]+)",r["reason"])[1])
                       for f in ("h1_level","atr14"))
        if kind=="H1_PREORDER":
            args=(float(r["entry_price"]),)
        counts[kind]+=1
        batches[at].append((n,("external",(k,at,kind,args))))
    for at,items in sorted(batches.items()):
        for n,a in items:
            # Engine emits the admission at Feed. A prior EXIT callback already
            # logged before that row precedes it. Otherwise keep ledger order.
            before=a[1][2]=="EXIT" and at in admission_rows and n<admission_rows[at]
            if at in admission_rows:
                counts["execution_at_admission"]+=1
            yield (at,0 if before else 2,n),a


def stream(s,masks,counts):
    entries=defaultdict(list)
    for item in s.values():
        entries[item.start.bar].append((item.start.d,item))
    for r in masks:
        entries[int(r["bar"])].append((int(r["d"]),None))
    check(all(len(v)==len(set(d for d,_ in v)) for v in entries.values()),"multiple admission")
    history={tf:deque(maxlen=4) for tf in (300,60)}
    stats={tf:Counter() for tf in history}
    gaps=[]

    def accepted():
        last=None
        for b in merge(*(bars(tf,c,gaps) for tf,c in stats.items()),key=Bar.order):
            key=(b.at,1,0)
            if last and last.at==b.at:
                check(last.order()<b.order() and last.tf!=b.tf,"ambiguous bar order")
                counts["tie" if last.t+last.tf==b.t+b.tf else "same_second_other_close"]+=1
            yield key,("bar",b)
            if b.tf==300 and b.t in entries:
                check(all(len(h)==4 for h in history.values()),"warmup")
                for d,item in sorted(entries.pop(b.t),key=lambda pair:-pair[0]):
                    if item:
                        yield key,("seed",(item,b,{tf:tuple(h) for tf,h in history.items()}))
                    else:
                        yield key,("opaque",(d,b))
            history[b.tf].append(b)
            last=b
        check(not entries and counts["tie"]==211626 and stats[300]["bars"]==212386 and
              stats[60]["bars"]==1060213,"coverage")

    for _,action in merge(accepted(),measurements(s,counts),key=lambda x:x[0]):
        yield action
