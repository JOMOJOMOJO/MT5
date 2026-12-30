"""Descriptive coverage only: separate actual opposite-slot exposure from flat controls."""
from collections import Counter
import json
from protocol import OUT,read,check,sha,splitfile,write
from stream import admissions


def describe():
    path=OUT/"local/prediction.jsonl"
    check(sha(path)==read(OUT/"seal.csv")[0]["sha"],"drift")
    pred={r["key"]:r for r in map(json.loads,path.read_text().splitlines())}
    a=splitfile()
    s,_=admissions()
    detail={x["key"]:x for arm in ("dev","check")
            for x in read(OUT/"local"/(arm+"_individual.csv"))}
    counts=Counter()
    for k,x in detail.items():
        if x["label"]!="negative":
            continue
        p=pred[k]
        at,old,stage,known,rev=p["decision"]
        condition="absent_in_scope"
        if old:
            if stage=="EXIT":
                condition="position"
            elif not known:
                condition="revision_pending" if rev else "not_fixed"
            else:
                events=pred[old]["events"]
                matches=[e[3] for e in events if e[0]==known and e[2]==rev and
                         e[1] in ("WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED")]
                check(len(matches)==1,"prior anchor")
                t,price,_=matches[0]
                condition=("time_diff" if t!=s[k].start.origin_time else
                           "price_diff" if abs(price-s[k].start.origin)>.00500000001 else
                           "equal_anchor")
        counts[a[k]["arm"],condition,x["status"]]+=1
    check(sum(counts.values())==3109,"control coverage")
    write(OUT,"control_exposure",[dict(arm=arm,prior=reason,status=status,n=n)
                                   for (arm,reason,status),n in sorted(counts.items())])
    print(counts)


if __name__=="__main__":
    describe()
