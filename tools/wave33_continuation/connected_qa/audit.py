"""Post-seal checks only. No profits, excluded candidates or new reference reads."""
import json
from collections import Counter
from protocol import OUT,check,read,write,sha,splitfile,project,epoch
from grade import STATES
from stream import admissions


def timing(s,p):
    last=s.start.seen
    check(0<s.start.origin_time<=s.known<=last and s.start.bar+300<=last==p["decision"][0],
          "origin")
    check(p["decision"][3]<=last,"prior known")
    for t,kind,rev,facts in p["events"]:
        check(last<=t<=p["end"],"event clock")
        last=t
        if kind in ("WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED","WAVE2_EXTREME"):
            check(facts[0]<facts[2]<=t,kind)
        elif kind=="FIB_TOUCH":
            check(facts[0]<=facts[1]<=t,kind)
        elif kind=="LOWER_STRUCTURE_CONFIRMED":
            n=(len(facts)-3)//2
            check(max(facts[3:3+n])<=facts[1]<=t,kind)
        elif kind=="SIGNAL":
            check(facts[5]<=facts[0]<facts[1]<=facts[2]==t==p["signal"],kind)
        elif kind=="PIVOT_TRIGGER":
            check(facts[0]<=facts[1]<=t,kind)
    if p["peer"]:
        check(p["shared"][0]<p["shared"][2]<=p["end"] and not p["signal"],"connection")
    for t,kind in p["actions"]:
        check(p["signal"] and last<=t<=p["end"],"execution clock")
        last=t
    check(last==p["end"],"release")


def audit():
    path=OUT/"local/prediction.jsonl"
    check(sha(path)==read(OUT/"seal.csv")[0]["sha"],"drift")
    pred={r["key"]:r for r in map(json.loads,path.read_text().splitlines())}
    s,_=admissions()
    a=splitfile()
    details={x["key"]:x for arm in ("dev","check")
             for x in read(OUT/"local"/(arm+"_individual.csv"))}
    check(len(details)==4001 and details.keys()==pred.keys()==s.keys()==a.keys(),"coverage")
    c=Counter()
    status=Counter()
    flags=Counter()
    for k,p in pred.items():
        x=details[k]
        timing(s[k],p)
        check(x["label"]==a[k]["label"] and x["other"]==p["peer"] and
              int(x["trace_n"])==len(p["events"]) and int(x["discrepancy"])==0,"first comparison")
        status[x["label"],x["status"]]+=1
        if p["issue"]:
            flags[x["label"],p["issue"]]+=1
        at,old,stage,known,rev=p["decision"]
        if old:
            check(a[k]["component"]==a[old]["component"] and s[old].start.d==-s[k].start.d and
                  s[old].start.seen<at<=pred[old]["end"],"component leakage")
        c["all","admission_prior_"+(stage or "absent")]+=1
        if not p["peer"]:
            c["negative","end_"+p["reason"]]+=1
            c["negative","prior_"+(stage or "absent")]+=1
            continue
        other=p["peer"]
        check(pred[other]["peer"]==k and pred[other]["end"]==p["end"] and
              a[other]["component"]==a[k]["component"] and
              p["shared"]==pred[other]["shared"],"pair")
        if s[k].start.seen<s[other].start.seen:
            continue
        check(old==other and at==p["end"] and stage=="OPEN" and
              [known,rev]==p["shared"][2:],"pair-state")
        c["pair","new_long" if s[k].start.d==1 else "new_short"]+=1
        c["pair","revised" if rev else "initial"]+=1
        c["pair","fixed_now" if known==at else "fixed_earlier"]+=1
        c["pair","exact_price" if p["shared"][1]==s[k].start.origin else "nonzero_gap"]+=1
        c["pair","touches_execution" if p["external"] else "no_execution"]+=1
        check(x["status"]==details[other]["status"],"asymmetric status")
        status["pair",x["status"]]+=1
    # Receipt times and unreleased orders are facts in the external ledger.
    # Verify no additional reported attempts or partial exits went unnoticed.
    attempts=Counter()
    for k,n,r in project(s,{"ORDER","FILL","EXIT","PARTIAL_EXIT"}):
        attempts[r["event_type"]]+=1
        check([epoch(r["event_at"]),r["event_type"]] in pred[k]["actions"],n)
    check(attempts==Counter(ORDER=524,FILL=524,EXIT=524),"execution coverage")
    totals=[]
    for group,n in (("pair",446),("positive",892),("negative",3109)):
        counts={key:status[group,key] for key in STATES}
        check(sum(counts.values())==n,"fixed denominator")
        totals.append(dict(group=group,n=n,**counts))
    write(OUT,"total",totals)
    write(OUT,"coverage",[dict(group=g,metric=key,n=v) for (g,key),v in sorted(c.items())])
    write(OUT,"issues",[dict(group=g,reason=key,n=v) for (g,key),v in sorted(flags.items())])
    print(totals)
    print(c,flags)


if __name__=="__main__":
    audit()
