"""Read-only comparison after seal. Previous comparator retained for every projection."""
from collections import Counter,defaultdict
import json
import sys
from scope import (LOCAL,OUT,PRIOR,BLOCK,WHY,check,sealed,frozen,project,read,
                   write,sha,epoch)
from grade import STATES,index,examine,KINDS
from compare import canon,unpack

GOOD=STATES[:2]
CONFLICT="OPPOSITE_W1_CONFLICT"
FLOW={"RISK_CHECK","MATURITY_CHECK","H1_PREORDER","ORDER","FILL","EXIT"}
TYPES=KINDS|FLOW|{CONFLICT,BLOCK,"WAVE1_BREAK","COMPLETED","PARTIAL_EXIT"}
PHASE="phase=AFTER_BOTH_LOWER_UPDATES_BEFORE_ORDER"


def group(log):
    out=defaultdict(list)
    for n,r in log:
        out[r["event_type"]].append((n,r))
    return out


def conflict(k,p,cases,by_id,assignment,errors):
    log=cases[k]
    if len(log[CONFLICT])!=1 or len(log["INVALIDATE"])!=1:
        errors.append(("missing_pair_evidence",0))
        return ""
    n,r=log[CONFLICT][0]
    fields=r["reason"].split(" | ")
    if len(fields)!=3 or fields[0]!=PHASE or not fields[1].startswith("long=") or not fields[2].startswith("short="):
        errors.append(("pair_format",n))
        return ""
    a,b=(by_id.get(x.split("=",1)[1]) for x in fields[1:])
    if not a or not b or k not in (a,b) or a==b or assignment[a]["component"]!=assignment[b]["component"]:
        errors.append(("missing_pair_or_split",n))
        return ""
    other=b if a==k else a
    both=[cases[a][CONFLICT],cases[b][CONFLICT],cases[a]["INVALIDATE"],cases[b]["INVALIDATE"]]
    if any(len(y)!=1 for y in both):
        errors.append(("pair_cardinality",n))
        return other
    evidence=[y[0] for y in both]
    ids=[i for i,_ in evidence]
    if ids!=sorted(ids) or p["rival"]!=other or p["reason"]!=WHY:
        errors.append(("pair_order_or_identity",n))
    for j,(i,row) in enumerate(evidence):
        if not (row["direction"]==("LONG" if j%2==0 else "SHORT")
                and row["reason"]==(r["reason"] if j<2 else WHY) and row["skip_reason"]==WHY
                and row["entry_status"]=="INVALIDATED" and row["wave1_peak_fixed"]=="1"
                and row["wave1_extension_pending"]=="0" and epoch(row["event_at"])==p["end"]
                and epoch(row["wave1_peak_known_at"])<=p["end"]
                and epoch(row["wave1_start_known_at"])<=p["end"]):
            errors.append(("pair_evidence",i))
    return other


def supplemental(k,p,x,cases,by_id,assignment,old,seen):
    failures=[]
    g=cases[k]
    if x["label"]=="confirmed":
        x["other"]=conflict(k,p,cases,by_id,assignment,failures)
    elif g[CONFLICT] or p["rival"] or p["reason"]==WHY:
        failures.append(("false_conflict",0))
    if p["decision"] and p["decision"][1]:
        prior=p["decision"][1]
        if assignment[prior]["component"]!=assignment[k]["component"]:
            failures.append(("prior_split",0))
    y=sorted((n,epoch(r["event_at"]),kind) for kind in FLOW for n,r in g[kind])
    if [[at,kind] for _,at,kind in y]!=p["actions"] or g["PARTIAL_EXIT"]:
        failures.append(("action_order",0))
    if g[BLOCK]:
        t,r=g[BLOCK][0]
        if (len(g[BLOCK])!=1 or len(g["SIGNAL"])!=1 or not g[CONFLICT] or
            not (g["SIGNAL"][0][0]<t<g[CONFLICT][0][0]) or y or r["reason"]!=WHY or
            epoch(r["event_at"])!=p["end"] or p["gate"]!=[p["end"],BLOCK]):
            failures.append(("signal_block",t))
    elif g["SIGNAL"]:
        n,r=g["SIGNAL"][0]
        if (len(g["SIGNAL"])!=1 or not y or y[0][2]!="RISK_CHECK" or y[0][0]<=n or
                p["gate"]!=[epoch(r["event_at"]),"PASS"] or g[CONFLICT]):
            failures.append(("signal_pass",n))
    elif p["gate"] or y:
        failures.append(("gate_without_signal",0))
    if g[CONFLICT] and y:
        failures.append(("execution_on_conflict",0))
    if g[CONFLICT]:
        for n,r in g[CONFLICT]:
            peaks=[v for v in p["events"] if v[1] in ("WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED")]
            if (not peaks or peaks[-1][3]!=[epoch(r["wave1_peak_time"]),float(r["wave1_peak_price"]),
                                           epoch(r["wave1_peak_known_at"])] or
                    int(r["wave1_revision"])!=peaks[-1][2]):
                failures.append(("peak",n))
    x["baseline"]=seen[k]["status"] if k in seen else "NEW"
    x["old_issue"]=seen[k]["issue"] if k in seen else ""
    x["updated_prior"]=0
    if k in old:
        q=old[k]
        for field in ("events","reason","end","actions","signal","peer","shared"):
            if q[field]!=p[field]:
                failures.append(("regression_"+field,0))
        if q["decision"]!=p["decision"]:
            x["updated_prior"]=1
            if not (x["baseline"]=="STATE_UNKNOWN" and not q["decision"][1]
                    and p["decision"][1] and assignment[p["decision"][1]]["label"]=="confirmed"):
                failures.append(("regression_prior",0))
    if failures:
        failures.sort(key=lambda z:z[1] or 10**10)
        if not x["first"] or (failures[0][1] and failures[0][1]<x["first_row"]):
            x["first"],x["first_row"]=failures[0]
        x["discrepancy"]+=len(failures)
        x["differences"]="|".join(filter(None,[x["differences"],*(f for f,_ in failures)]))
        if x["status"] in GOOD:
            x["status"]="MISSING_REFERENCE" if x["first"].startswith("missing") else "MISMATCH"
    x["blocked"]=int(bool(g[BLOCK]))
    x["deteriorated"]=int(x["baseline"] in GOOD and x["status"] not in GOOD)


def summarize(arm,items):
    out=[]
    for label in ("confirmed","positive","negative"):
        pool={k:v for k,v in items.items() if v["label"]==label}
        def row(unit,group):
            c=Counter(x["status"] for x in group)
            out.append(dict(group=label,unit=unit,n=len(group),**{s:c[s] for s in STATES},
                            differences=sum(bool(x["discrepancy"]) for x in group),
                            blocked=sum(x["blocked"] for x in group),
                            worsened=sum(x["deteriorated"] for x in group)))
        row("candidate",list(pool.values()))
        if label=="negative":
            continue
        pairs=[]
        for k,x in pool.items():
            y=pool.get(x["other"])
            if y and y["other"]==k and k<x["other"]:
                pairs.append(dict(status=max([x["status"],y["status"]],key=STATES.index),
                                  **{f:x[f]+y[f] for f in ("discrepancy","blocked","deteriorated")}))
        check(len(pool)%2==0,"split pair")
        while len(pairs)<len(pool)//2:
            pairs.append(dict(status="MISSING_REFERENCE",discrepancy=1,blocked=0,deteriorated=0))
        row("pair",pairs)
    write(OUT,arm,out)
    print([(r["group"],r["unit"],r["n"],r["EXACT"],r["EXACT_WITH_EXECUTION"],
            r["differences"],r["blocked"]) for r in out])
    return out


def passed(rows):
    return all(int(x["n"])==int(x["EXACT"])+int(x["EXACT_WITH_EXECUTION"])
               and not int(x["differences"]) for x in rows)


def assess(arm):
    check(arm in ("dev","check"),"arm")
    if arm=="check":
        check(passed(read(OUT/"dev.csv")),"STOP before fixed")
        check(sha(LOCAL/"dev.csv")==read(OUT/"dev_digest.csv")[0]["sha"],"development drift")
    sealed()
    frozen(["assignment.csv","old/prediction.jsonl","old/dev_individual.csv","old/check_individual.csv"])
    assignment={r["key"]:r for r in read(LOCAL/"assignment.csv")}
    keys={k for k,r in assignment.items() if r["arm"]==arm}
    pred={r["key"]:r for r in map(json.loads,(LOCAL/"sealed.jsonl").read_text().splitlines()) if r["key"] in keys}
    old={r["key"]:r for r in map(json.loads,(PRIOR/"local/prediction.jsonl").read_text().splitlines()) if r["key"] in keys}
    seen={x["key"]:x for side in ("dev","check") for x in read(PRIOR/"local"/(side+"_individual.csv"))
          if x["key"] in keys}
    check(pred.keys()==keys and old.keys()==seen.keys(),"population")
    logs=defaultdict(list)
    for k,n,r in project(keys,TYPES):
        logs[k].append((n,r))
    adm,by_id,notes=index(logs)
    cases={k:group(logs[k]) for k in keys}
    items={}
    for k in sorted(keys):
        label=assignment[k]["label"]
        try:
            x=examine(k,label,pred[k],logs,adm,by_id,notes,assignment)
            supplemental(k,pred[k],x,cases,by_id,assignment,old,seen)
        except (KeyError,ValueError,IndexError,TypeError) as e:
            x=dict(key=k,label=label,other="",status="REPLAY_ERROR",issue="",discrepancy=1,
                   first=type(e).__name__,first_row=0,matched_event_through=0,trace_n=0,
                   event_diffs=0,linked=0,differences=type(e).__name__,baseline=seen.get(k,{}).get("status","NEW"),
                   old_issue="",updated_prior=0,blocked=0,deteriorated=int(k in old))
        items[k]=x
    write(LOCAL,arm,list(items.values()))
    out=summarize(arm,items)
    write(OUT,arm+"_digest",[dict(sha=sha(LOCAL/(arm+".csv")))])
    print(Counter((x["status"],x["first"]) for x in items.values()))
    check(passed(out),"STOP: first comparison preserved")


if __name__=="__main__":
    assess(sys.argv[1])
