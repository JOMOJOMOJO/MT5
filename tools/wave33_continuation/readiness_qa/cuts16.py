"""Matched prefixes including inner state. Future bars are never passed to the stream."""
from dataclasses import replace
from hashlib import sha256
from scope16 import OUT,LOCAL,check,write
from forecast16 import Stream,windows,inputs,sealed


def snap(x):
    return sha256(repr((vars(x.tr.l),x.tr.steps,x.tr.last,x.tr.formed,x.tr.chosen,
                        x.episodes,x.first,x.receipts,x.fib,x.cur,x.stages,x.signal)).encode()).digest()


def prefixes(w,seq,stops):
    x=Stream(*w[:3])
    out={}
    for n,b in enumerate(seq):
        if n in stops:
            out[n]=snap(x)
        x.step(b)
        if x.tr.l.done:
            break
    return out


def independent(w,seq,n):
    x=Stream(*w[:3])
    for i in range(n):
        x.step(seq[i])
    return snap(x)


def run():
    sealed()
    rows=[]
    for k,w in windows(inputs()):
        seq=w[3]
        x=Stream(*w[:3])
        points=set()
        for i,b in enumerate(seq):
            prev=x.active
            s=prev and prev["S"]
            once=bool(x.first)
            x.step(b)
            if ((not once and x.active and x.active["S"] and (x.active is not prev or not s))
                    or bool(x.first)!=once or x.tr.l.done):
                points.update((i,i+1))
            if x.tr.l.done:
                break
        initial=prefixes(w,seq,points)
        initial[i+1]=snap(x)
        check(points==initial.keys(),"stops")
        future=[replace(b,c=b.h+300,h=b.h+400,l=b.l/2) for b in seq]
        diff=mutated=0
        for j,h in initial.items():
            diff+=int(independent(w,seq[:j],j)!=h)
            if j<len(seq):
                diff+=int(independent(w,seq[:j]+future[j:],j)!=h)
                mutated+=1
        rows.append(dict(key=k,cuts=len(points),mutated=mutated,diff=diff))
    stat=dict(n=len(rows),**{f:sum(r[f] for r in rows) for f in ("cuts","mutated","diff")})
    write(LOCAL,"cuts",rows)
    write(OUT,"cuts",[stat])
    print(stat)
    check(len(rows)==1846 and not stat["diff"],"prefix STOP")


if __name__=="__main__":
    run()
