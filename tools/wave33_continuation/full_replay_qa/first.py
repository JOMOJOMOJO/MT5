"""Compare sealed predictions once. All files are exclusive-create, including on failure."""
import argparse
from collections import Counter, defaultdict
from itertools import zip_longest
from pathlib import Path
from fixed import OUT, REPORT, STATUSES, check, read, epoch, output, digest, encode, cohort, seal
from tape import fmt
from locked import records
from compare import reference, canon, KINDS, unpack

END={"SIGNAL","INVALIDATE"}
ONLY={epoch(r["close"]) for r in read(REPORT/"upper_only.csv")}
PROBLEMS="key status last_equal next_input model_input reference_input model_event reference_event source_row first_field subsequent relation".split()
SINGLES="key stream input_index close seen phase next_signal_seconds first_diff_relation".split()


def get_refs(ids):
    try:
        return reference(ids),{}
    except (ValueError,KeyError):
        # Isolate malformed/missing references. Same projection, no fallback matching.
        from controls import evidence
        keys={r["sid"]:r["key"] for r in ids}
        logs=defaultdict(list)
        errors={}
        for n,r in evidence(keys,KINDS):
            k=keys[r["setup_id"]]
            if k in errors or (logs[k] and logs[k][-1][1][1] in END):
                continue
            try:
                logs[k].append((n,(epoch(r["event_at"]),r["event_type"],int(r["wave1_revision"]),unpack(r))))
            except (ValueError,KeyError):
                errors[k]=f"invalid_row_{n}"
        return logs,errors


def phase(events):
    result="W1"
    for e in events:
        if e[1]=="WAVE1_EXTENSION_STARTED":
            result="W1"
        elif e[1] in ("WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED","LOWER_STRUCTURE_LOST"):
            result="W2"
        elif e[1]=="LOWER_STRUCTURE_CONFIRMED":
            result="line_ready"
    return result


def relation(t,first):
    return "" if not first else "before" if t<first else "after" if t>first else "same_second"


def exposure(k,side,events,obj,first,out):
    # Include ALL accepted bars in the endpoint second, never infer inter-file ordering from row numbers.
    times=obj["times"]
    end=events[-1][0] if events and events[-1][1] in END else None
    seen=end if end is not None else (times[-1][2] if times else 0)
    previous=dict(obj["previous"])
    counts=Counter()
    for i,(tf,t,at) in enumerate(times):
        if at>seen:
            break
        if t>previous[str(tf)]+tf:
            counts["gap"+str(tf//60)]+=1
        previous[str(tf)]=t
        counts["delay"]+=int(at>t+tf)
        if tf==300 and t+tf in ONLY:
            # State just before this receipt second, not a guess at the intra-tick path.
            stage=phase(e for e in events if e[0]<at)
            counts["upper_only"]+=1
            out.append(dict(key=k,stream=side,input_index=i,close=fmt(t+tf),seen=fmt(at),phase=stage,
                            next_signal_seconds=end-at if end and events[-1][1]=="SIGNAL" else "",
                            first_diff_relation=relation(at,first)))
    return {side+"_"+a:counts[a] for a in ("upper_only","gap5","gap1","delay")} | {
        side+"_through":fmt(seen),side+"_censored":int(end is None or not times or end>times[-1][2])}


def describe(times,idx):
    if idx is None or idx>=len(times):
        return ""
    tf,t,at=times[idx]
    return f"{idx}|M{tf//60}|{fmt(t)}|{fmt(t+tf)}|{fmt(at)}"


def differing(x,y):
    if x is None or y is None:
        return "missing_event"
    return next((n for n,u,v in zip(("receipt","kind","revision","facts"),x,y)
                 if encode(u)!=encode(v)),"canonical")


def calculate(k,row,p,obj,ref,error,problems,singles):
    year,side=cohort(row)
    result=obj["result"]
    m=result["events"]
    r=[e for n,e in ref]
    mc=[canon(x) for x in m]
    rc=[canon(x) for x in r]
    diffs=[i for i,(u,v) in enumerate(zip_longest(mc,rc)) if u!=v]
    status=p["stage"]
    if status not in ("MISSING_INPUT","REPLAY_ERROR"):
        if not ref or error:
            status="MISSING_REFERENCE"
        elif not result["done"] or not m or m[-1][1] not in END or r[-1][1] not in END:
            status="UNTERMINATED"
        else:
            status="MISMATCH" if diffs else "EXACT"
    first=None
    if status!="EXACT":
        i=diffs[0] if diffs else min(len(m),len(r))
        x=m[i] if i<len(m) else None
        y=r[i] if i<len(r) else None
        first=min((e[0] for e in (x,y) if e),default=None)
        times=obj["times"]
        idx=result["indices"]
        mi=idx[i] if x else None
        ri=[j for j,b in enumerate(times) if y and b[2]==y[0]]
        last=idx[i-1] if i else -1
        problems.append(dict(key=k,status=status,last_equal=mc[i-1] if i else "",
                       next_input=describe(times,last+1),model_input=describe(times,mi),
                       reference_input=" / ".join(describe(times,j) for j in ri),
                       model_event=canon(x),reference_event=canon(y),source_row=ref[i][0] if y else "",
                       first_field=error or p["reason"] or differing(x,y),
                       subsequent=max(0,len(diffs)-1),
                       relation="same_model_input" if mi==last else "multiple_receipts" if len(ri)>1 else "inspect"))
    return dict(key=k,cohort=row["cohort"],year=year,side=side,status=status,
        model_n=len(m),ref_n=len(r),model_end=m[-1][1] if m else "",ref_end=r[-1][1] if r else "",
        first_ref_row=ref[0][0] if ref else "",last_ref_row=ref[-1][0] if ref else "",
        first_seq=diffs[0]+1 if diffs else "",diff_count=len(diffs),ref_sha=digest(encode(rc)),
        **exposure(k,"model",m,obj,first,singles),**exposure(k,"ref",r,obj,first,singles))


def summarize(results):
    groups=defaultdict(list)
    for r in results:
        labels=["all",r["cohort"],str(r["year"])+"_"+r["side"]]
        for s in ("ref","model"):
            labels.append(s+("_unknown" if int(r[s+"_censored"]) else
                             "_with" if int(r[s+"_upper_only"]) else "_without"))
        for label in labels:
            groups[label].append(r)
    for label,group in sorted(groups.items()):
        counts=Counter(r["status"] for r in group)
        yield dict(group=label,n=len(group),**{s:counts[s] for s in STATUSES},
                   exact_pct=f"{100*counts['EXACT']/len(group):.6f}",
                   predicted=sum(int(r["model_n"]) for r in group),
                   reference=sum(int(r["ref_n"]) for r in group))


def main(folder):
    # Verify the seal first, also verify each predicted trace on read.
    from fixed import roster, sha
    ids=roster()
    for r in read(OUT/"prediction_seal.csv"):
        check(sha(folder/r["file"])==r["sha256"],"changed prediction")
    selected=[dict(key=k,sid=f"W33_XAUUSD+_5_1_{r['side']}_{epoch(r['bar'])}_{int(k[1:])}")
              for k,r in ids.items()]
    refs,errors=get_refs(selected)
    results,problems,singles=[],[],[]
    for k,row,p,obj in records(folder):
        results.append(calculate(k,row,p,obj,refs.get(k,[]),errors.get(k),problems,singles))
    check(len(results)==3109,"missing keys")
    groups=list(summarize(results))
    output(folder,"cases",results)
    output(folder,"first_difference",problems,PROBLEMS)
    output(folder,"single_exposure",singles,SINGLES)
    output(folder,"groups",groups)
    seal(folder,"comparison_seal",["cases.csv","first_difference.csv","single_exposure.csv","groups.csv"])
    print(groups[0])
    print("failures",len(problems),"paired exposure records",len(singles))
    check(not problems and not any(v["ref_censored"] or v["model_censored"] for v in results),
          "STOP: see sealed comparison")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--out",type=Path,default=OUT)
    main(cli.parse_args().out)
