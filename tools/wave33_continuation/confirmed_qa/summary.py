"""Fixed denominators and transition checks. Keep first-run grades unchanged."""
from collections import Counter
import json
from scope import sealed,check,OUT,LOCAL,read,sha,write
from judge import summarize,passed,GOOD
from forecast import admissions
from audit import timing


def main():
    sealed()
    rows={}
    for arm in ("dev","check"):
        check(passed(read(OUT/(arm+".csv"))),"first difference")
        path=LOCAL/(arm+".csv")
        check(sha(path)==read(OUT/(arm+"_digest.csv"))[0]["sha"],"hash")
        for x in read(path):
            for f in ("blocked","deteriorated","discrepancy"):
                x[f]=int(x[f])
            check(x["key"] not in rows and not x["first"] and not int(x["event_diffs"]),"duplicate or diff")
            rows[x["key"]]=x
    s=admissions()
    check(s.keys()==rows.keys() and Counter(x["label"] for x in rows.values())==
          dict(negative=3109,positive=892,confirmed=34),"denominators")
    traces={x["key"] for x in read(LOCAL/"lineage.csv")}
    check(len(traces)==61 and traces=={k for k,x in rows.items() if x["baseline"]=="STATE_UNKNOWN"},"lineage")
    transitions=Counter()
    checks=Counter()
    for p in map(json.loads,(LOCAL/"sealed.jsonl").read_text().splitlines()):
        k=p["key"]
        timing(s[k],p)
        x=rows[k]
        checks[x["label"],"events"]+=len(p["events"])
        checks[x["label"],"signals"]+=int(bool(p["signal"]))
        checks[x["label"],"blocked"]+=x["blocked"]
        checks[x["label"],"updated_prior"]+=int(x["updated_prior"])
        checks[x["label"],"prior_diff"]+=int("prior_state" in x["differences"])
        check(x["status"] in GOOD and not x["deteriorated"],"regression")
        delta=x["baseline"],x["status"]
        transitions[x["label"],"candidate",*delta]+=1
        if x["other"]:
            y=rows[x["other"]]
            check(y["other"]==k and y["label"]==x["label"],"pair")
            if k<x["other"]:
                rank=("NEW",*GOOD,"STATE_UNKNOWN")
                before=max(x["baseline"],y["baseline"],key=rank.index)
                after=max(x["status"],y["status"],key=rank.index)
                transitions[x["label"],"pair",before,after]+=1
    check(int(read(OUT/"order.csv")[0]["ambiguous_decisions"])==0,"order")
    out=summarize("total",rows)
    check(passed(out),"STOP")
    write(OUT,"transitions",[dict(group=g,unit=u,previous=a,current=b,n=n)
                             for (g,u,a,b),n in sorted(transitions.items())])
    write(OUT,"timing",[dict(group=g,metric=f,n=n) for (g,f),n in sorted(checks.items())])
    print(checks)


if __name__=="__main__":
    main()
