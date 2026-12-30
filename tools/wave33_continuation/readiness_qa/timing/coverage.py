"""Describe clock overlap only. No reclassification of R16-A."""
from collections import Counter, defaultdict
from pathlib import Path
import json
from statistics import median
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scope16 import LOCAL,OUT,check,read,sha,write
from forecast16 import DATA,sealed
from summary16 import groups,at_time


def moments(r):
    f=r["first"]
    h=r["signal"]
    if not f:
        return
    q=r["episodes"][f["j"]]
    rev,peak_bar,_,_,_=q["mark"]
    prior=next((at for at,name,j,facts in r["stages"] if j==rev and
                name in ("WAVE1_PROVISIONAL","WAVE1_EXTENSION_TRACKING","WAVE1_EXTENSION_STARTED")
                and facts[0]==peak_bar),0)
    e=next(at for bar,at,_ in r["receipts"] if bar==f["E"])
    ts=dict(A0_post=prior,A=q["A"],B=q["B"],C=q["C"],D=q["D"],S=q["S"],
            E_post=e,F=f["F"],chosen=f["chosen"],G=f["G"],strict=f["usable"],
            H_same=h["t"] if h and h["j"]==f["j"] else 0)
    for event,t in ts.items():
        if not t:
            continue
        status,width,m=at_time(r,t,30)
        # Target-wave readiness is a retrospective alignment. No backdating of price references.
        current=t>=q["B"]
        conditions={k:int(ts[k]>t) for k in ("A","B","C","D","F","chosen","G")}
        yield event,conditions,status if current else "other",width if current else None,m if current else None


def main():
    sealed()
    check(sha(LOCAL/"labels.csv")==read(OUT/"scope.csv")[0]["sha"],"cohort")
    labels={r["key"]:r for r in read(LOCAL/"labels.csv")}
    with DATA.open() as fp:
        rows=[dict(labels[r["key"]],ticks=list(moments(r))) for r in map(json.loads,fp)]
    summary=[]
    for group,sub in groups(rows):
        cols=defaultdict(list)
        for r in sub:
            for event,*data in r["ticks"]:
                cols[event].append(data)
        for k,items in cols.items():
            later=Counter()
            for pending,_,_,_ in items:
                later.update(pending)
            state=Counter(v for _,v,_,_ in items)
            widths=[x for _,_,x,_ in items if x is not None]
            margins=[x for _,_,_,x in items if x is not None]
            summary.append(dict(group=group,stage=k,base=len(sub),observations=len(items),
                  **{"later_"+key:n for key,n in later.items()},
                  **{name:state[name] for name in ("ge","lt","reward","risk","missing","wave_unknown","other")},
                  n_same=len(widths),median_H=median(widths) if widths else "",
                  median_2x_margin=median(margins) if margins else ""))
    for r in summary:
        check(r["observations"]==sum(r[k] for k in ("ge","lt","reward","risk","missing","wave_unknown","other")),
              "coverage")
    folder=OUT/"timing"
    if (folder/"coverage.csv").exists():
        check(read(folder/"coverage.csv")==[{k:str(v) for k,v in row.items()} for row in summary],"drift")
    else:
        write(folder,"coverage",summary)
    print("Clock table verified",len(summary))


if __name__=="__main__":
    main()
