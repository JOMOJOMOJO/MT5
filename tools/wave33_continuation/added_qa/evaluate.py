"""Post-seal adjudication only. Stop on the first run with any unexplained difference."""
from collections import Counter,defaultdict
from itertools import zip_longest
import json
import csv
from cohort import ARMS,PAIRS,OUT,LOCAL,PRELOCAL,write,read,check,epoch,path,sha
from trial import sealed
from adapter import events,seeds,MINIMUM
from grade import STATES,index,examine
from judge import TYPES,CONFLICT,GOOD,group,supplemental
from compare import canon,unpack,KINDS
from protocol import PAIR
from scope import WHY


def forecast(arm,mode):
    return {x["key"]:x for x in map(json.loads,(LOCAL/(arm+"_"+mode+".jsonl")).read_text().splitlines())}


def solo_grade(p,q,log):
    # Use the observable prefix only. No interpretation of the unseen remainder.
    kind="NATURAL"
    events=[]
    for n,r in log:
        k=r["event_type"]
        if k=="INVALIDATE" and r["reason"] in (PAIR,WHY):
            continue
        if k in KINDS:
            events.append((n,canon((epoch(r["event_at"]),k,int(r["wave1_revision"]),unpack(r)))))
            if k in ("INVALIDATE","SIGNAL"):
                break
    stop=None
    if p["reason"]==PAIR:
        kind="CONNECTED_NEW" if p["decision"][0]==p["end"] else "CONNECTED_OLD"
        stop=(p["end"],300,kind=="CONNECTED_OLD")
    elif p["reason"]==WHY:
        kind="CONFIRMED"
        stop=(p["end"],60,True)
    def visible(stamp):
        if not stop:
            return True
        t,tf,inclusive=stop
        if stamp[0]!=t:
            return stamp[0]<t
        if tf==300:
            return inclusive and stamp[2]==-300
        return True
    actual=[canon(v) for stamp,v in zip(q["stamps"],q["events"]) if visible(stamp)]
    first=last=diffs=0
    for j,(expected,observed) in enumerate(zip_longest(events,actual),1):
        if not expected or expected[1]!=observed:
            first=first or j
            diffs+=1
        elif not diffs:
            last=expected[0]
    state=("MISMATCH" if diffs else "CENSORED" if stop else
           "EXACT" if q["done"] else "UNTERMINATED")
    return dict(solo=state,scope=kind,observable=len(events),first_solo=first,
                last_match=last,diffs=diffs)


def assess(arm,targets):
    s,ids=seeds(arm)
    pred=forecast(arm,"dual")
    solos=forecast(arm,"solo")
    ctx=json.loads((LOCAL/(arm+"_context.jsonl")).read_text())
    logs=defaultdict(list)
    for k,n,r in events(arm,ids,TYPES):
        logs[k].append((n,r))
    adm,byid,notes=index(logs)
    groups={k:group(logs[k]) for k in s}
    labels={}
    for k,g in groups.items():
        label="confirmed" if g[CONFLICT] else "positive" if any(r["reason"]==PAIR for _,r in g["INVALIDATE"]) else "negative"
        labels[k]=dict(label=label,component=arm)
    size={}
    with path(arm,"relative_cost_risk").open(encoding="utf-8-sig",newline="") as fp:
        for r in csv.DictReader(fp,delimiter=";"):
            if r["phase"] not in ("SIZE_READY","SIZE_REJECT") or r["setup_id"] not in ids:
                continue
            k=ids[r["setup_id"]]
            check(k not in size,"size duplicate")
            size[k]=r["phase"]=="SIZE_READY"
    cases={}
    observed={}
    for k in s:
        p=pred[k]
        try:
            x=examine(k,labels[k]["label"],p,logs,adm,byid,notes,labels)
            supplemental(k,p,x,groups,byid,labels,{}, {})
            if size.get(k)!=ctx["sized"].get(k):
                x.update(status="MISMATCH",first=x["first"] or "sizing")
            if k in ctx["changed"]:
                x.update(status="ORDER_AMBIGUOUS")
        except (ValueError,KeyError,IndexError,TypeError) as err:
            x=dict(key=k,status="REPLAY_ERROR",first=type(err).__name__,first_row=0,
                   matched_event_through=0,differences="projection",trace_n=0)
        cases[k]={f:x[f] for f in ("key","status","first","first_row","matched_event_through","differences","trace_n")}
        if k in solos:
            observed[k]=solo_grade(p,solos[k],logs[k])
    check(s.keys()==pred.keys() and solos.keys()=={t["key"] for t in targets if t["dest"]==arm},
          "missing selection")
    write(LOCAL,arm+"_audit",list(cases.values()))
    counts=Counter(x["status"] for x in cases.values())
    return dict(arm=arm,n=len(cases),**{k:counts[k] for k in STATES},
                events=sum(x["trace_n"] for x in cases.values()),size_checks=len(size),
                low_size=sum(not v for v in size.values())),(pred,cases,observed,ctx,s)


def attribution(t,books):
    a,b,k,owner=(t[x] for x in ("source","dest","key","owner"))
    src,sc,_,ctx,_=books[a]
    dest,dc,observed,_,s=books[b]
    at,prior,held,pending=ctx["owners"][k]
    result=dict(pair=t["pair"],key=k,**observed[k],dual=dc[k]["status"],owner=owner,
                owner_state="STATE_UNKNOWN",branch="unresolved",reason=dest[k]["reason"],
                signal=int(bool(dest[k]["signal"])))
    if k in ctx["delta"]:
        result["owner_state"]="ORDER_AMBIGUOUS"
        return result
    if (prior!=owner or not held or pending or owner not in src or owner not in dest or
            at!=s[k].start.seen or sc[owner]["status"] not in GOOD or dc[owner]["status"] not in GOOD):
        return result
    x,y=src[owner],dest[owner]
    fill=[i for i,name in x["actions"] if name=="FILL"]
    if (len(fill)!=1 or not fill[0]<at<x["end"] or x["reason"]!="TRADE" or
            not 0<y["end"]<at or x["signal"]!=y["signal"] or
            y["reason"] not in ("W2_LATE_WEAK","W1_BEYOND_H1_24",MINIMUM)):
        return result
    result.update(owner_state="EXACT_WITH_EXECUTION",branch=y["reason"])
    return result


def main():
    sealed()
    targets=read(LOCAL/"targets.csv")
    books={}
    totals=[]
    for a in ARMS:
        row,books[a]=assess(a,targets)
        print(row,flush=True)
        totals.append(row)
    write(OUT,"whole",totals)
    results=[attribution(t,books) for t in targets]
    write(LOCAL,"first_comparison",results)
    reports=[]
    breakdown=Counter()
    for a,b in PAIRS:
        name=a+"_"+b
        group_items=[x for x in results if x["pair"]==name]
        def count(label,value):
            return sum(x[label]==value for x in group_items)
        reports.append(dict(pair=name,n=len(group_items),solo_complete=count("solo","EXACT"),
                            censored=count("solo","CENSORED"),solo_diff=sum(x["diffs"] for x in group_items),
                            unexplained=sum(x["solo"] not in ("EXACT","CENSORED") for x in group_items),
                            dual_exact=count("dual","EXACT"),dual_external=count("dual","EXACT_WITH_EXECUTION"),
                            dual_unknown_or_diff=sum(x["dual"] not in GOOD for x in group_items),
                            owners_checked=count("owner_state","EXACT_WITH_EXECUTION"),
                            distinct_owners=len({x["owner"] for x in group_items}),
                            compared_events=sum(x["observable"] for x in group_items)))
        for x in group_items:
            breakdown[name,x["branch"],x["scope"],x["reason"]]+=1
    write(OUT,"additional",reports)
    write(OUT,"paths",[dict(pair=g,owner_release=y,scope=z,observed_end=e,n=n)
                       for (g,y,z,e),n in sorted(breakdown.items())])
    print(reports,breakdown)
    check(sha(LOCAL/"inside_dual.jsonl")==sha(PRELOCAL/"sealed.jsonl"),"old regression")
    check(all(x["n"]==sum(x[k] for k in GOOD) for x in totals) and
          all(x["owners_checked"]==x["n"] and not x["unexplained"] and not x["dual_unknown_or_diff"]
              for x in reports),"STOP: first grade preserved")


if __name__=="__main__":
    main()
