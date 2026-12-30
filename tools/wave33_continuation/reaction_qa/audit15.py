"""Read-only cross-check of R15-L from integer distances and sealed arrival order."""
from collections import Counter
from statistics import median
import json
from scope15 import OUT,LOCAL,check,read,write
from project import sealed
from classify15 import groups,size


def independent(r,d):
    final=r["steps"][-1]
    outcomes=Counter()
    forms={}
    arrival={}
    stable=0
    for step in r["steps"]:
        now=step["t"]
        check(step["b"]+step["tf"]<=now,"receipt")
        old=step.get("cur")
        alt=step.get("alt")
        if old and step["tf"]==60:
            for p in (old,alt):
                if p is None:
                    continue
                q=forms[p["m"]]
                check(q["level"]==p["l"] and q["at"]==p["known"],"pivot mapping")
                if p["why"]=="usable":
                    check(q["first"]<=step["b"] and p["chosen"]<=step["b"] and
                          q["at"]<=step["b"] and step["fib"] and step["pk"]<=step["b"],"causal")
                    check(q["pivots"][-1 if p["m"]=="four" and d>0 else
                         1 if p["m"]=="four" else 0][3]==step["w"],"same retracement")
                    signed=(step["peak"]-step["w"])*d
                    move=(p["l"]-step["w"])*d+1
                    ge=(move+30>0 and signed>=2*move+30)
                    check(ge==(p["pad"]=="ge"),"ratio")
                    same=all(step[f]==final[f] for f in ("peak","w","wt","rev"))
                    if p is old and ge and same and now<final["t"]:
                        outcomes["earlier"]+=1
                        if p["cross"]:
                            outcomes["old_cross"]+=1
                    if p is alt and old["why"]=="usable" and ge and same:
                        outcomes["alternative"]+=1
                        if p["cross"] and now<final["t"]:
                            outcomes["early_alt_hit"]+=1
                            if step["close"]=="ge":
                                outcomes["early_alt_with_room"]+=1
                    stable+=1
        if "forms" in step:
            forms={p["m"]:p for p in step["forms"]}
            for value in forms.values():
                check(all(t<seen<=value["at"]<=now for t,seen,side,price in value["pivots"]),"known")
                check(value["first"]<=now and value["pivot_known"]>=value["anchor"]+180,"right pivot")
                if value["selected"]:
                    arrival.setdefault("first_lag",value["pivot_known"]-value["anchor"]-60)
                    if value["already"]:
                        outcomes["above_at_selection"]+=1
    return outcomes,stable,arrival.get("first_lag")


def main():
    sealed()
    records={v["key"]:v for v in read(LOCAL/"diagnosis.csv")}
    failures=[]
    rows=[]
    for line in (LOCAL/"projection.jsonl").open():
        r=json.loads(line)
        v=records[r["key"]]
        try:
            counts,n,lag=independent(r,1 if v["side"]=="LONG" else -1)
            check(bool(counts["earlier"])==bool(int(v["earlier_ge"])) and
                  bool(counts["alternative"])==bool(int(v["alt_ge"])),"projection")
            rows.append(dict(v,observations=n,right=lag,
                        early_alt=int(bool(counts["early_alt_hit"])),
                        early_pass=int(bool(counts["early_alt_with_room"])),
                        old_hit=int(bool(counts["old_cross"]))))
        except (ValueError,KeyError,IndexError) as exc:
            failures.append(dict(key=r["key"],reason=str(exc)))
    if failures:
        write(LOCAL,"cross_errors",failures)
        print(Counter(x["reason"] for x in failures))
        raise ValueError("STOP: supplementary cross-check")
    stats=[]
    for label,g in groups(rows):
        lag=[x["right"] for x in g if x["right"] is not None]
        stats.append(dict(group=label,**size(g),first_lag_n=len(lag),right_median_s=median(lag) if lag else "",
            right_over_120=sum(v>120 for v in lag),**{f:sum(x[f] for x in g) for f in
              ("observations","early_alt","early_pass","old_hit")}))
    write(OUT,"crosscheck",stats)
    print(stats[0],stats[8])


if __name__=="__main__":
    main()
