"""No access to reference fields from this stage."""
import json
from scope15 import OUT,LOCAL,HERE,read,guard,sha,check,digest,write
from observe import windows
from tape import Start
from trace15 import Trace


def inputs():
    guard()
    seeds=LOCAL/"seeds.csv"
    check(sha(seeds)==next(r["sha"] for r in read(OUT/"frozen.csv") if r["name"]==seeds.name),"seeds")
    s={r["key"]:Start(int(r["d"]),int(r["origin"]),float(r["price"]),int(r["bar"]),int(r["seen"]))
       for r in read(seeds)}
    check(len(s)==1846,"scope")
    return s


def code():
    return [dict(name=n,sha=digest((HERE/n).read_text(encoding="utf8")))
            for n in ("population.py","project.py","trace15.py","test15.py","cuts15.py")]


def sealed():
    check(code()==read(OUT/"model.csv") and sha(LOCAL/"projection.jsonl")==read(OUT/"seal.csv")[0]["sha"],"seal")


def pack(o,k):
    return json.dumps(o.pack(k),separators=(",",":"))


def predict():
    s=inputs()
    write(OUT,"model",code())
    dest=LOCAL/"projection.jsonl"
    seen=set()
    issues=[]
    with dest.open("x",encoding="utf8",newline="") as fp:
        for k,w in windows(s):
            check(k not in seen,"duplicate")
            seen.add(k)
            x=Trace(*w[:3])
            try:
                for b in w[3]:
                    x.step(b)
                    if x.l.done:
                        break
                check(x.l.done,"unterminated")
            except (ValueError,KeyError,IndexError,StopIteration) as exc:
                issues.append(dict(key=k,reason=str(exc),at=x.l.now))
            fp.write(pack(x,k)+"\n")
    check(seen==s.keys(),"missing")
    if issues:
        write(LOCAL,"issues",issues)
    write(OUT,"seal",[dict(n=len(s),issues=len(issues),sha=sha(dest))])
    print("sealed",len(s),"issues",len(issues))
    check(not issues,"STOP")


if __name__=="__main__":
    predict()
