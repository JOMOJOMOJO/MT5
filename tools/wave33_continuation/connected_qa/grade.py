"""Open only one preassigned arm, after the full sealed prediction. No model calls."""
from collections import Counter, defaultdict
from itertools import zip_longest
import json
import sys
from protocol import OUT, splitfile, read, check, write, sha, project, epoch, PAIR
from compare import KINDS, unpack, canon

STATES=("EXACT","EXACT_WITH_EXECUTION","MISMATCH","ORDER_AMBIGUOUS","STATE_UNKNOWN",
        "MISSING_INPUT","MISSING_REFERENCE","UNTERMINATED","REPLAY_ERROR")


def references(keys):
    rows=defaultdict(list)
    for k,n,r in project(keys,KINDS|{"WAVE1_BREAK","COMPLETED","FILL","ORDER","EXIT"}):
        rows[k].append((n,r))
    return rows


def index(rows):
    admissions={}
    by_id={}
    notes=defaultdict(list)
    state={}
    # Traverse the ledger in actual emission order. No opposite outside the
    # assigned cohort is looked up. Barriers remain a separate uncertainty.
    for n,k,r in sorted((n,k,r) for k,log in rows.items() for n,r in log):
        d=r["direction"]
        opp="SHORT" if d=="LONG" else "LONG"
        typ=r["event_type"]
        at=epoch(r["event_at"])
        if typ=="WAVE1_BREAK":
            if d in state:
                notes[k].append(("prior_not_free",n))
            if k in admissions or r["setup_id"] in by_id:
                notes[k].append(("duplicate",n))
            by_id[r["setup_id"]]=k
            admissions[k]=(n,r,[at,*state.get(opp,["","",0,0])])
            state[d]=[k,"OPEN",0,0]
        elif d in state and state[d][0]==k:
            if typ in ("COMPLETED","INVALIDATE","EXIT"):
                del state[d]
            elif typ=="ORDER":
                state[d][1]="FILL"
            elif typ=="FILL":
                state[d][1]="EXIT"
            elif typ in ("WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED"):
                state[d][2:]=[epoch(r["wave1_peak_known_at"]),int(r["wave1_revision"])]
            elif typ=="WAVE1_EXTENSION_STARTED":
                state[d][2:]=[0,int(r["wave1_revision"])]
    return admissions,by_id,notes


def examine(k,label,p,rows,admissions,by_id,notes,assignment):
    failures=notes[k][:]
    missing=False
    other=""
    log=rows[k]
    events=[]
    endings=[]
    for n,r in log:
        typ=r["event_type"]
        if typ in KINDS and (not events or events[-1][2] not in ("SIGNAL","INVALIDATE")):
            events.append((n,canon((epoch(r["event_at"]),typ,int(r["wave1_revision"]),unpack(r))),typ))
        if typ in ("COMPLETED","INVALIDATE"):
            endings.append((n,r))
    last=0
    bad=0
    for j,(e,a) in enumerate(zip_longest(events,p["events"])):
        if not e or not a or e[1]!=canon(a):
            bad+=1
            if bad==1:
                failures.append(("event_"+str(j+1),e[0] if e else 0))
        elif bad==0:
            last=e[0]
    if k not in admissions or not events or len(endings)!=1:
        missing=True
        failures.append(("reference_cardinality",0))
    else:
        start,seed,prior=admissions[k]
        if p["decision"]!=prior:
            failures.append(("prior_state",start))
        end,r=endings[0]
        when=epoch(r["event_at"])
        why=r["reason"] or ("TRADE" if r["event_type"]=="COMPLETED" else "")
        if (p["end"],p["reason"])!=(when,why):
            failures.append(("release",end))
        if p["signal"]!=(int(events[-1][1].split("|")[0]) if events[-1][2]=="SIGNAL" else 0):
            failures.append(("signal",end))
        if label=="positive":
            other=by_id.get(r["connected_opposite_setup_id"],"")
            if not other or other==k or assignment[k]["component"]!=assignment[other]["component"]:
                missing=True
                failures.append(("partner_missing_or_split",end))
            else:
                old,new=sorted((other,k),key=lambda x:admissions[x][0])
                bn,b,_=admissions[new]
                old_end=[(i,v) for i,v in rows[old] if v["event_type"]=="INVALIDATE"]
                new_end=[(i,v) for i,v in rows[new] if v["event_type"]=="INVALIDATE"]
                if len(old_end)!=1 or len(new_end)!=1:
                    missing=True
                    failures.append(("pair_cardinality",end))
                else:
                    i,v=old_end[0]
                    j,w=new_end[0]
                    if not (bn<i<j and v["direction"]!=w["direction"] and
                            v["event_at"]==w["event_at"]==b["event_at"] and
                            by_id.get(v["connected_opposite_setup_id"])==new and
                            by_id.get(w["connected_opposite_setup_id"])==old):
                        failures.append(("pair_order",end))
                    facts=[epoch(v["wave1_peak_time"]),float(v["wave1_peak_price"]),
                           epoch(v["wave1_peak_known_at"]),int(v["wave1_revision"])]
                    if not (p["peer"]==other and p["shared"]==facts and why==PAIR and
                            v["wave1_peak_fixed"]=="1" and w["wave1_peak_fixed"]=="0" and
                            facts[2]<=when and facts[0]==epoch(b["wave1_start_time"]) and
                            abs(facts[1]-float(b["wave1_start_price"]))<=.00500000001 and
                            r["connected_opposite_cancelled"]=="1" and
                            r["connected_opposite_known_at"]==r["event_at"] and
                            r["connected_shared_time"]==v["wave1_peak_time"] and
                            r["connected_shared_price"]==v["wave1_peak_price"] and
                            r["entry_status"]=="INVALIDATED" and r["skip_reason"]==PAIR):
                        failures.append(("pair_snapshot",end))
        elif (p["peer"] or r["connected_opposite_cancelled"]!="0" or
              r["connected_opposite_setup_id"] or why==PAIR):
            failures.append(("false_link",end))
    failures.sort(key=lambda x:x[1] or 10**10)
    issue=p["issue"]
    status=("MISSING_REFERENCE" if missing else issue.split(":")[0] if issue else
            "UNTERMINATED" if not p["end"] else "MISMATCH" if failures else
            "EXACT_WITH_EXECUTION" if p["external"] else "EXACT")
    check(status in STATES,status)
    return dict(key=k,label=label,other=other,status=status,issue=issue,
                discrepancy=len(failures),first=failures[0][0] if failures else "",
                first_row=failures[0][1] if failures else 0,matched_event_through=last,
                trace_n=len(events),event_diffs=bad,linked=int(bool(p["peer"])),
                differences="|".join(x[0] for x in failures))


def grade(arm):
    check(arm in ("dev","check"),"arm")
    if arm=="check":
        check((OUT/"dev.csv").is_file(),"development first")
    assignment=splitfile()
    keys={k for k,r in assignment.items() if r["arm"]==arm}
    path=OUT/"local/prediction.jsonl"
    check(sha(path)==read(OUT/"seal.csv")[0]["sha"],"prediction drift")
    pred={r["key"]:r for r in map(json.loads,path.read_text().splitlines()) if r["key"] in keys}
    check(pred.keys()==keys,"missing prediction")
    rows=references(keys)
    context=index(rows)
    cases={}
    for k in sorted(keys):
        cases[k]=examine(k,assignment[k]["label"],pred[k],rows,*context,assignment)
    write(OUT/"local",arm+"_individual",list(cases.values()))
    positive=[x for x in cases.values() if x["label"]=="positive"]
    negative=[x for x in cases.values() if x["label"]=="negative"]
    pairs=[]
    for x in positive:
        y=cases.get(x["other"])
        if y and y["other"]==x["key"] and x["key"]<y["key"]:
            pairs.append(dict(status=max([x["status"],y["status"]],key=STATES.index),
                              discrepancy=x["discrepancy"]+y["discrepancy"]))
    check(len(positive)%2==0,"split")
    while len(pairs)<len(positive)//2:
        pairs.append(dict(status="MISSING_REFERENCE",discrepancy=1))
    results=[]
    for group,items in (("pair",pairs),("positive",positive),("negative",negative)):
        counts=Counter(x["status"] for x in items)
        results.append(dict(group=group,n=len(items),**{s:counts[s] for s in STATES},
                            any_difference=sum(bool(x["discrepancy"]) for x in items),
                            linked=sum(x["linked"] for x in items) if group!="pair" else "",
                            events=sum(x["trace_n"] for x in items) if group!="pair" else ""))
    write(OUT,arm,results)
    reasons=Counter((x["label"],x["issue"],x["differences"]) for x in cases.values()
                    if x["issue"] or x["discrepancy"])
    write(OUT,arm+"_issues",[dict(label=k[0],issue=k[1],differences=k[2],n=v)
                             for k,v in sorted(reasons.items())],["label","issue","differences","n"])
    print(results)
    print("issues",reasons.most_common(6))


if __name__=="__main__":
    grade(sys.argv[1])
