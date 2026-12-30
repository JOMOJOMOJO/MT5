"""Cut immediately before terminal input and around the first switch or alternative."""
import json
from dataclasses import replace
from hashlib import sha256
from scope15 import OUT,LOCAL,write,check
from project import sealed,inputs,Trace,windows,pack


def signature(x,k):
    return sha256((pack(x,k)+repr((vars(x.l),x.formed,x.chosen,x.last))).encode()).digest()


def independent(w,k,seq,stop):
    x=Trace(*w[:3])
    for i in range(stop):
        x.step(seq[i])
    return signature(x,k)


def cuts():
    s=inputs()
    sealed()
    with (LOCAL/"projection.jsonl").open() as f:
        expected={json.loads(t)["key"]:t.rstrip() for t in f}
    rows=[]
    for k,w in windows(s):
        seq=w[3]
        x=Trace(*w[:3])
        pre=0
        after=set()
        flags=set()
        selected=None
        for j,b in enumerate(seq):
            prev=len(x.steps)
            x.step(b)
            if prev<len(x.steps):
                row=x.steps[-1]
                for item in row.get("forms",[]):
                    if not item["selected"]:
                        continue
                    now=item["m"],item["level"]
                    if selected and now!=selected and "switch" not in flags:
                        after.update((j,j+1))
                        flags.add("switch")
                    selected=now
                if "alt" in row and "alt" not in flags:
                    flags.add("alt")
                    after.update((j,j+1))
            if x.l.done:
                pre=j
                break
        diff=int(expected[k]!=pack(x,k))
        after.update((pre,pre+1))
        changed=[replace(b,c=b.h+300,h=b.h+400,l=b.l/2) for b in seq]
        original=Trace(*w[:3])
        mutated=0
        for j in range(pre+2):
            if j in after:
                h=signature(original,k)
                diff+=int(independent(w,k,seq[:j],j)!=h)
                if j<len(seq):
                    diff+=int(independent(w,k,seq[:j]+changed[j:],j)!=h)
                    mutated+=1
            if j<=pre:
                original.step(seq[j])
        rows.append(dict(key=k,cuts=len(after),mutated=mutated,diff=diff))
    write(LOCAL,"cuts",rows)
    stat=dict(n=len(rows),**{f:sum(v[f] for v in rows) for f in ("cuts","mutated","diff")})
    write(OUT,"cuts",[stat])
    print(stat)
    check(len(rows)==1846 and not stat["diff"],"prefix STOP")


if __name__=="__main__":
    cuts()
