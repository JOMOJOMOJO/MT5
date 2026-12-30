"""Descriptive checks on the *observed* part only, after first comparison."""
from collections import Counter
from cohort import OUT,LOCAL,read,write,check,PAIRS
from evaluate import forecast,GOOD
from compare import KINDS,canon


def main():
    reports=read(OUT/"additional.csv")
    cases=read(LOCAL/"first_comparison.csv")
    rows=[]
    unique=set()
    owners=set()
    for a,b in PAIRS:
        name=a+"_"+b
        totals=next(r for r in reports if r["pair"]==name)
        items=[x for x in cases if x["pair"]==name]
        joint=forecast(b,"dual")
        single=forecast(b,"solo")
        check(len(items)==len(single)==int(totals["n"]),"missing comparison")
        counts=Counter()
        for x in items:
            k=x["key"]
            check(k not in unique and x["dual"] in GOOD and x["owner_state"] in GOOD and
                  x["solo"] in ("EXACT","CENSORED"),"unresolved")
            unique.add(k)
            owners.add(x["owner"])
            n=int(x["observable"])
            # Never grade or count a solo projection after the cutoff.
            seen=joint[k]["events"][:n]
            observed=single[k]["events"][:n]
            check(n==len(seen)==len(observed) and
                  list(map(canon,seen))==list(map(canon,observed)),"prefix mismatch")
            check(x["solo"]!="EXACT" or len(joint[k]["events"])==n,"incomplete natural end")
            check(int(x["signal"])==sum(e[1]=="SIGNAL" for e in seen),"signal")
            counts.update(e[1] for e in seen)
        check(sum(counts.values())==int(totals["compared_events"]),"event totals")
        rows.append(dict(pair=name,n=len(items),events=sum(counts.values()),
                         **{f:counts[f] for f in sorted(KINDS)}))
    write(OUT,"observed",rows)
    write(OUT,"overlap",[dict(keys=len(unique),owners=len(owners),repeated=len(cases)-len(owners))])
    print(rows,len(owners))


if __name__=="__main__":
    main()
