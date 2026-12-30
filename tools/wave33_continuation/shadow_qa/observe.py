"""Offline projection. Only initial facts and successively received bars enter a Lane."""
from collections import Counter,deque
from dataclasses import replace
from heapq import merge
from hashlib import sha256
import json
from contract import HERE,LOCAL,OUT,read,write,check,guard,digest,sha
from tape import Start,bars
from trial import Solo


def starts():
    check(sha(LOCAL/"starts.csv")==read(OUT/"initial_sha.csv")[0]["sha"],"seed drift")
    s={r["key"]:Start(int(r["d"]),int(r["origin"]),float(r["price"]),int(r["bar"]),int(r["seen"]))
       for r in read(LOCAL/"starts.csv")}
    check(len(s)==175,"denominator")
    return s


def windows(s):
    todo={v.bar:k for k,v in s.items()}
    check(len(todo)==len(s),"multiple seeds")
    live={}
    history={tf:deque(maxlen=12) for tf in (300,60)}
    gaps=[]
    count={tf:Counter() for tf in history}
    tape=merge(*(bars(tf,count[tf],gaps) for tf in count),key=lambda b:b.order())
    last=None
    for b in tape:
        check(last is None or last<b.order(),"clock")
        last=b.order()
        for k in list(live):
            item=live[k]
            item[3].append(b)
            item[4]+=int(b.tf==300)
            if item[4]>=96:
                yield k,live.pop(k)
        if b.tf==300 and b.t in todo:
            k=todo.pop(b.t)
            check(b.at==s[k].seen and all(len(q)==12 for q in history.values()),"warm-up")
            live[k]=[s[k],b,{tf:list(v) for tf,v in history.items()},[],0]
        history[b.tf].append(b)
    check(not todo and count[300]["bars"]==212386 and count[60]["bars"]==1060213,"tape")
    yield from live.items()


def create(w,n=4):
    seed,b,h=w[:3]
    x=Solo(seed,b,{tf:v[-n:] for tf,v in h.items()})
    l=x.m
    check(not any((l.known,l.peak,l.elapsed,l.rev,l.raw,l.line,l.rejected,l.locked,l.touch,l.w2_t,
                   l.deep,l.done,l.from_t,l.f38,l.f61)) and l.provisional==(b.t,b.edge(seed.d))
          and len(l.events)==1 and l.now==seed.seen,"initial state")
    return x


def walk(w,seq,n=4):
    x=create(w,n)
    for b in seq:
        x.feed(b)
        if x.m.done:
            break
    return x


def code():
    return [dict(name=f,sha=digest((HERE/f).read_text(encoding="utf8")))
            for f in ("initial.py","observe.py","measures.py","test_shadow.py")]


def sealed():
    guard()
    check(read(OUT/"model.csv")==code(),"predictor")
    check(sha(LOCAL/"shadow.jsonl")==read(OUT/"seal.csv")[0]["sha"],"sealed output")


def predict():
    guard()
    s=starts()
    forecasts={}
    different=[]
    for k,w in windows(s):
        x=walk(w,w[3])
        forecasts[k]=x.pack(k)
        if forecasts[k]!=walk(w,w[3],12).pack(k):
            different.append(k)
    check(forecasts.keys()==s.keys(),"incomplete")
    dest=LOCAL/"shadow.jsonl"
    with dest.open("x",encoding="utf8",newline="") as f:
        for k in s:
            f.write(forecasts[k]+"\n")
    write(OUT,"model",code())
    write(OUT,"seal",[dict(n=len(s),sha=sha(dest),warm_diff=len(different))])
    if different:
        write(LOCAL,"warm_diff",[dict(key=k) for k in different])
        raise ValueError("STOP: warm-up")
    print("Sealed",len(s),"4 vs 12 bars differences",len(different))


def predictions():
    with (LOCAL/"shadow.jsonl").open() as f:
        return {json.loads(t)["key"]:t.rstrip() for t in f}


def signature(x):
    # All decisions and known times, with the receipt clock and cumulative counts.
    return sha256(repr((vars(x.m),x.stamps,x.last,sorted(Counter(e[1] for e in x.m.events).items()))).encode()).digest()


def cuts():
    sealed()
    s=starts()
    expected=predictions()
    rows=[]
    for k,w in windows(s):
        seq=w[3]
        changed=[replace(b,h=b.h+500,l=b.l/2,c=b.h+100) for b in seq]
        x=create(w)
        checkpoints={0:signature(x)}
        n=0
        last={tf:q[-1].t for tf,q in w[2].items()}
        last[300]=w[1].t
        gap=delay=0
        for j,b in enumerate(seq):
            prior=len(x.m.events)
            if b.t-last[b.tf]>b.tf:
                gap+=1
            last[b.tf]=b.t
            delay+=int(b.at>b.t+b.tf)
            x.feed(b)
            n=j+1
            if len(x.m.events)!=prior or x.m.elapsed in (95,96):
                checkpoints[n]=signature(x)
                if j not in checkpoints:
                    checkpoints[j]=signature(walk(w,seq[:j]))
            if x.m.done:
                break
        checkpoints[n]=signature(x)
        diff=int(x.pack(k)!=expected[k])
        mutated=0
        for i,h in checkpoints.items():
            diff+=int(signature(walk(w,seq[:i]))!=h)
            if i<len(seq):
                mutated+=1
                alternate=seq[:i]+changed[i:]
                y=create(w)
                for j in range(i):
                    y.feed(alternate[j])
                diff+=int(signature(y)!=h)
        rows.append(dict(key=k,cuts=len(checkpoints),mutated=mutated,cut_only=len(checkpoints)-mutated,
                         gap=int(bool(gap)),delayed=int(bool(delay)),diff=diff))
    write(LOCAL,"prefix",rows)
    totals={k:sum(row[k] for row in rows) for k in ("cuts","mutated","cut_only","gap","delayed","diff")}
    write(OUT,"prefix",[dict(n=len(rows),**totals)])
    print(totals)
    check(len(rows)==175 and not totals["diff"],"STOP: prefix")


if __name__=="__main__":
    import sys
    {"predict":predict,"cuts":cuts}[sys.argv[1]]()
