"""Exercise only preregistered synthetic fixtures. Print aggregate and synthetic labels."""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
import json

from fixtures import suite, digest
from scope21 import QA, manifest
from projection import distinct, TRIO
from passive import classify, lines, ROWS, BYTES, TAIL


def test():
    if manifest()!=(QA/"inputs.sha256").read_text():
        raise ValueError("input drift")
    if distinct()!=74:
        raise ValueError("coverage changed")
    cases=suite()
    frozen=digest(cases)
    failures=[]
    out={}
    for name,(initial,expected) in cases.items():
        data=deepcopy(initial)
        limit,delta=data.pop("boundary",(None,0))
        if limit:
            # Pretend the preceding valid stream has already consumed this budget.
            sizes=[len(line)+12 for line in lines(data)]
            if limit=="rows":
                data["prior_rows"]=ROWS-len(sizes)+delta
                data["prior_bytes"]=data["prior_rows"]*32
            else:
                data["prior_rows"]=100000
                data["prior_bytes"]=BYTES-TAIL-sum(sizes)+delta
        before=digest(data)
        r=classify(data)
        out[name]=asdict(r)
        if digest(data)!=before or r!=classify(data):
            failures.append([name,"mutation or nondeterminism"])
        if (r.verdict,r.seen,r.accepted)!=expected:
            failures.append([name,"classification/observation",expected])
        if r.used_bytes+TAIL>BYTES or r.used_rows>ROWS:
            failures.append([name,"budget exceeded"])
        if limit:
            total,cap=(r.used_rows,ROWS) if limit=="rows" else (r.used_bytes,BYTES-TAIL)
            if r.complete!=(delta<=0) or r.drops!=int(delta>0) or (delta<=0 and total!=cap+delta):
                failures.append([name,"incorrect cutoff"])
    if digest(cases)!=frozen:
        failures.append(["suite","input changed"])
    if len({out[k]["verdict"] for k in TRIO})!=2 or len({out[k]["reason"] for k in TRIO})!=3:
        failures.append(["W","no discrimination"])
    for key,expected in {"late_same":(1,1,2),"no_requery":(0,0,None),
                         "late_third":(2,2,3),"only_negative":(1,0,None),
                         "not_called":(0,0,None),"frame":(0,0,None)}.items():
        if tuple(out[key][k] for k in ("attempts","replies","late_query"))!=expected:
            failures.append([key,"linkage"])
    summary=dict(status="FAIL" if failures else "PASS",count=len(cases),
                 classes=dict(Counter(r["verdict"] for r in out.values())),
                 failures=failures, evidence="synthetic_only",operational="BLOCK")
    return dict(summary=summary,tests=out)


if __name__=="__main__":
    result=test()
    print(json.dumps(result,ensure_ascii=True,sort_keys=True,indent=2))
    if result["summary"]["failures"]:
        raise SystemExit(1)
