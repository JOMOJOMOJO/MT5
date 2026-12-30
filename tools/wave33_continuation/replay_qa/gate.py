"""Fixed phase-one gate. Does not replay any same-direction skip."""
import argparse
from collections import Counter
from dataclasses import replace
from itertools import zip_longest
from pathlib import Path
import hashlib

from compare import reference, canon
from controls import REPORT, CLOCK, read, epoch, check, controls, sha, output
from engine import Lane
from tape import load, Start, fmt


def run(history, tape, cuts=()):
    lane=Lane(history[0], history[1], tape[0])
    states={}
    for i,b in enumerate(tape):
        if i:
            lane.feed(b)
        if i in cuts:
            # Everything that determines continuation, including history and clocks.
            states[i]=hashlib.sha256(repr(vars(lane)).encode()).hexdigest()
    return lane, states


def prefix(start, warm, tape, key, requested=None):
    inputs=(start,warm)
    # Full 96-bar horizon, including any bars after an early stop.
    full,_=run(inputs,tape)
    end=next((i for i,b in enumerate(tape) if b.at==full.now and
              (i+1==len(tape) or tape[i+1].at>b.at)),len(tape)-1)
    cuts={0,end//2,end}
    # Last M5/M1 co-close before termination, with a cut inside that second too.
    together=[i for i in range(end) if tape[i].tf==300 and tape[i].at==tape[i+1].at]
    if together:
        cuts.update((together[-1],together[-1]+1))
    if requested is not None:
        valid=[i for i,b in enumerate(tape) if b.at<=requested]
        if valid:
            cuts.add(valid[-1])
    base, states=run(inputs,tape,cuts)
    check(base.events==full.events, "nondeterministic events")
    results=[]
    for i in sorted(cuts):
        before=tape[:i+1]
        short,stop=run(inputs,before,{i})
        future=[replace(b,o=x,h=x+1,l=x-1,c=x) for j,b in enumerate(tape[i+1:])
                for x in (b.c*(0.7 if j%2 else 1.3),)]
        changed,shock=run(inputs,before+future,{i})
        n=len(short.events)
        ok=(stop[i]==states[i]==shock[i] and short.events==base.events[:n]==changed.events[:n])
        results.append(dict(key=key,index=i,tf=tape[i].tf,at=fmt(tape[i].at),future=len(future),
                            events=n,state=states[i],stop=stop[i],shock=shock[i],match=int(ok)))
    return full,results


def initial(selected):
    eligible=controls()
    starts={}
    for item in selected:
        r=eligible[item["sid"]]
        check(r["key"]==item["key"], "candidate ID")
        starts[r["key"]]=Start(1 if r["side"]=="LONG" else -1,epoch(r["origin"]),
                              float(r["price"]),epoch(r["bar"]),epoch(r["seen"]))
    return starts


def gate(which, out, cut):
    check(sha(REPORT/"selection.csv")=="dfe0105e483a8629a3cab56443dda4d16467bbad56345ae0b678168d4447ce85","frozen sample")
    selected=[r for r in read(REPORT/"selection.csv") if
              r["group"] in (("edge","dev") if which=="dev" else ("comparison",))]
    starts=initial(selected)
    check(len(selected)==len(starts)==(98 if which=="dev" else 60),"scope")
    windows,counts,missing,gaps=load(starts)
    output(None,"upper_only",missing)
    output(None,"coverage",counts)
    output(None,"gaps",gaps)
    unpaired={epoch(r["close"]) for r in missing}
    exposure=[]
    predictions={}
    cuts=[]
    for key, (warm,tape) in windows.items():
        result, checks=prefix(starts[key],warm,tape,key,cut)
        observed=[b for b in tape if b.at<=result.now]
        missing_m1=[b for b in observed if b.tf==300 and b.t+300 in unpaired]
        jumps=Counter()
        prev={tf:q[-1] for tf,q in warm.items()}
        for b in observed:
            jumps[b.tf]+=int(b.t>prev[b.tf].t+b.tf)
            prev[b.tf]=b
        exposure.append(dict(key=key,through=fmt(result.now),upper_only=len(missing_m1),
                       gaps5=jumps[300],gaps1=jumps[60],
                       delayed_bars=sum(b.at>b.t+b.tf for b in observed)))
        predictions[key]=result
        cuts.extend(checks)
    # Only now open expected post-break event traces.
    refs=reference(selected)
    old={r["setup"]:r for r in read(CLOCK/"cases.csv") if int(r["lag_s"])}
    decisions=[]
    first_failure=[]
    traces=[]
    delays=[]
    for row in selected:
        key=row["key"]
        pred=predictions[key]
        expected=refs[key]
        mismatch=0
        for seq,(model,ref) in enumerate(zip_longest(pred.events,expected),1):
            n,actual=ref or ("",None)
            ok=canon(model)==canon(actual)
            mismatch+=int(not ok)
            traces.append(dict(key=key,seq=seq,row=n,at=fmt((actual or model)[0]),
                          match=int(ok),model=canon(model),difference="" if ok else canon(actual)))
        final=expected[-1][1][1]
        decisions.append(dict(key=key,group=row["group"],expected=final,model=pred.events[-1][1] if pred.events else "",
                              reference_n=len(expected),actual_n=len(pred.events),diff=mismatch,
                              complete=int(pred.done and final in ("SIGNAL","INVALIDATE"))))
        if which=="dev":
            # Reproduce the initial port error independently, without rewriting the labels.
            omitted=pred.events[1:]
            diffs=sum(canon(v)!=canon(r[1] if r else None)
                      for v,r in zip_longest(omitted,expected))
            first_failure.append(dict(decisions[-1],actual_n=len(omitted),diff=diffs,
                                      model=omitted[-1][1] if omitted else ""))
        if row["sid"] in old:
            r=old[row["sid"]]
            kind="INITIAL_MOVE_PROGRESS" if r["kind"]=="expired" else "SIGNAL"
            times=[v[3][:3] for v in pred.events if v[1]==kind]
            correct=times==[tuple(epoch(r[k]) for k in ("bar","scheduled","accepted"))]
            delays.append(dict(key=key,kind=kind,bar=r["bar"],closed_at=r["scheduled"],known_at=r["accepted"],
                               delay=r["lag_s"],match=int(correct)))
    print(which,len(decisions),"events",len(traces),"cuts",len(cuts),"delays",len(delays))
    bad=[d for d in decisions if d["diff"] or not d["complete"]]
    for d in bad[:3]:
        print(d,next((t for t in traces if not t["match"] and t["key"]==d["key"]),None))
    if cut is not None:
        check(not out,"custom cuts are read-only")
    else:
        for name,values in (("controls",decisions),("traces",traces),("prefix",cuts),("exposure",exposure)):
            output(out,which+"_"+name,values)
        if which=="dev":
            output(out,"delays",delays)
            output(None,"first_failure",first_failure)
    print("mismatched or incomplete",len(bad))
    check(not bad and all(r["match"] for r in cuts+delays) and
          len(delays)==(21 if which=="dev" else 0),"STOP: gate failed")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("phase",choices=["dev","comparison"])
    cli.add_argument("--out",type=Path)
    cli.add_argument("--cut",help="additional server time YYYY.MM.DD HH:MM:SS (read only)")
    opts=cli.parse_args()
    if opts.phase=="comparison":
        ready=read(REPORT/"dev_controls.csv")
        check(len(ready)==98 and all(int(r["complete"]) for r in ready),"incomplete dev")
        for name,field in [("dev_controls","diff"),("dev_prefix","match"),("delays","match")]:
            values=read(REPORT/(name+".csv"))
            check(values and all(int(r[field])==int(field=="match") for r in values),"dev not passed")
    gate(opts.phase,opts.out,epoch(opts.cut) if opts.cut else None)
