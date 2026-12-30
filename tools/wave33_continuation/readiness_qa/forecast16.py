"""Seal observations without joining labels. Compare the R15 byte stream only after sealing."""
import json
from hashlib import sha256
from scope16 import OUT,LOCAL,HERE,check,write,read,sha,digest
from project import inputs,windows,pack
from window16 import Stream

DATA=LOCAL/"observation.jsonl"


def code():
    return [dict(name=p,sha=digest((HERE/p).read_text(encoding="utf8")))
            for p in ("window16.py","forecast16.py","test16.py","cuts16.py")]


def sealed():
    r,=read(OUT/"seal.csv")
    check(read(OUT/"model.csv")==code() and sha(DATA)==r["sha"] and
          int(r["n"])==1846 and not int(r["failed"]),"projection drift")


def encoded(x,k):
    return json.dumps(x.export(k),separators=(",",":"))


def run():
    seeds=inputs()
    write(OUT,"model",code())
    old=sha256()
    seen=set()
    issues=[]
    with DATA.open("x",encoding="utf8",newline="") as f:
        for k,w in windows(seeds):
            check(k not in seen,"duplicate")
            seen.add(k)
            x=Stream(*w[:3])
            try:
                for b in w[3]:
                    x.step(b)
                    if x.tr.l.done:
                        break
                check(x.tr.l.done,"unterminated")
                f.write(encoded(x,k)+"\n")
                old.update((pack(x.tr,k)+"\n").encode())
            except (ValueError,KeyError,IndexError,StopIteration,TypeError) as e:
                issues.append(dict(key=k,t=x.tr.l.now,why=type(e).__name__+" "+str(e)))
    check(seen==seeds.keys(),"missing seeds")
    if issues:
        write(LOCAL,"issues",issues)
    counts=dict(n=len(seen),failed=len(issues),sha=sha(DATA),r15=old.hexdigest())
    write(OUT,"seal",[counts])
    print(counts)
    check(not issues,"STOP")


if __name__=="__main__":
    run()
