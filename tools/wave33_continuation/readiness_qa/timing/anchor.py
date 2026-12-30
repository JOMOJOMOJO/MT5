"""Reconcile post-seed provisional rows with the constructor event stored in R15."""
from collections import Counter
from pathlib import Path
from itertools import zip_longest
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scope16 import OUT,BASE,LOCAL,read,write,check,sha
from summary16 import groups
from forecast16 import DATA,sealed


def main():
    sealed()
    check(sha(BASE/"projection.jsonl")==read(OUT/"seal.csv")[0]["r15"],"prior")
    check(sha(LOCAL/"labels.csv")==read(OUT/"scope.csv")[0]["sha"],"labels")
    labels={r["key"]:r for r in read(LOCAL/"labels.csv")}
    rows=[]
    with DATA.open() as fp,(BASE/"projection.jsonl").open() as old:
        for line,prev in zip_longest(fp,old):
            r,z=json.loads(line),json.loads(prev)
            check(r["key"]==z["key"],"order")
            kind="no_strict"
            if r["first"]:
                q=r["episodes"][r["first"]["j"]]
                rev,anchor,p=q["mark"][:3]
                events=[(i,facts[0],round(facts[1]*100)) for i,(t,name,j,facts) in enumerate(z["events"])
                        if j==rev and t<=q["A"] and name in ("WAVE1_PROVISIONAL",
                        "WAVE1_EXTENSION_TRACKING","WAVE1_EXTENSION_STARTED")]
                same=[i for i,b,v in events if b==anchor and v==p]
                if same:
                    kind="constructor" if same==[0] else "subsequent"
                elif any(b<anchor and v==p for i,b,v in events):
                    kind="earlier_equal"
                else:
                    kind="unexplained"
            rows.append(dict(labels[r["key"]],kind=kind))
    result=[]
    for g,sub in groups(rows):
        c=Counter(r["kind"] for r in sub)
        prior=next((int(v["observations"]) for v in read(OUT/"timing/coverage.csv")
                   if v["group"]==g and v["stage"]=="A0_post"),0)
        result.append(dict(group=g,n=len(sub),observed=prior,
                   **{k:c[k] for k in ("subsequent","constructor","earlier_equal","unexplained","no_strict")}))
    folder=OUT/"timing"
    if (folder/"anchor.csv").exists():
        check(read(folder/"anchor.csv")==[{k:str(v) for k,v in row.items()} for row in result],"drift")
    else:
        write(folder,"anchor",result)
    check(all(v["observed"]==v["subsequent"] and not v["unexplained"] for v in result),"anchor STOP")
    print(result[0],result[-2])


if __name__=="__main__":
    main()
