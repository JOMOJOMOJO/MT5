"""Sensitivity of retained decisions to callback timing within a recorded second."""
from collections import Counter
from itertools import groupby
import json
from scope import OUT, LOCAL, check, write, read, sha, sealed
from forecast import Dual, admissions, stream, line

FLAGS=("both_live","unfixed","extending","one_invalid","signal_then_other_invalid",
       "fixed_submitted","holding","same_close","delayed","blocked","first_after_exit")


def clock(a):
    kind,d=a
    return d[1] if kind=="external" else d[1].at if kind=="seed" else d.at


def describe(cases,mode,expected):
    result=[]
    for flag in FLAGS:
        for hit in (True,False):
            group=[(t,tuple(m)) for t,m,y,flags in cases if flag in flags and y==hit]
            pairs={m for t,m in group if len(m)==2}
            eventual=sum(expected[m[0]]["rival"]==m[1] for m in pairs)
            result.append(dict(order=mode,flag=flag,conflict=int(hit),bars=len(group),
                               pairs=len(pairs),eventual_conflict_pairs=eventual,
                               never_conflicted_pairs=len(pairs)-eventual))
    return result


def run():
    sealed()
    check(sha(LOCAL/"cases.jsonl")==read(OUT/"seal.csv")[0]["cases"],"case drift")
    baseline=list(map(json.loads,(LOCAL/"cases.jsonl").read_text().splitlines()))
    expected={x["key"]:x for x in map(json.loads,(LOCAL/"sealed.jsonl").read_text().splitlines())}
    x=Dual()
    counts=Counter()
    for at,group in groupby(stream(admissions(),[],Counter()),clock):
        batch=list(group)
        close=[a for a in batch if a[0]=="external" and a[1][2]=="EXIT"]
        if close and any(a[0]=="bar" for a in batch):
            for a in close:
                o=x.results.get(a[1][0])
                check(o and o.held,"exit requires prior hold")
            counts["same_second"]+=1
            batch=close+[a for a in batch if a not in close]
        for a in batch:
            x.consume(a)
    check(x.results.keys()==expected.keys(),"results")
    diffs=[]
    for k,o in x.results.items():
        r=json.loads(line(x,k,o))
        if expected[k]!=r:
            diffs.append(dict(key=k,fields="|".join(f for f in r if r[f]!=expected[k])))
    output=describe(baseline,"sealed",expected)+describe(x.cases,"exit_first",expected)
    write(OUT,"exposure",output)
    write(LOCAL,"order_differences",diffs,["key","fields"])
    write(OUT,"order",[dict(candidates=len(expected),tied_seconds=counts["same_second"],
                            ambiguous_decisions=len(diffs))])
    print(counts,len(diffs),[r for r in output if r["flag"]=="both_live"])
    check(not diffs,"ORDER_AMBIGUOUS")


if __name__=="__main__":
    run()
