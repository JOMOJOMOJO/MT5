"""Aggregate only. No profit, hidden execution inference, or threshold search."""
import json
from collections import Counter,defaultdict
from statistics import median
from contract import OUT,LOCAL,read,write,year,check,sha
from observe import sealed,predictions
from measures import room,clusters

NAMES="WAVE1_PROVISIONAL WAVE1_PEAK_CONFIRMED WAVE1_EXTENSION_STARTED WAVE1_EXTENDED_CONFIRMED WAVE2_EXTREME FIB_TOUCH LOWER_STRUCTURE_CONFIRMED LOWER_STRUCTURE_LOST PIVOT_TRIGGER SIGNAL INVALIDATE".split()
FLAGS=("main_older","shadow_older","both_fixed","reverse_held","replacement")


def facts():
    keys={r["key"]:r for r in read(LOCAL/"keys.csv")}
    proofs={r["key"]:r for r in read(LOCAL/"prefix.csv")}
    context={r["key"]:r for r in read(LOCAL/"context.csv")}
    tape={k:json.loads(v) for k,v in predictions().items()}
    check(context.keys()==keys.keys()==proofs.keys()==tape.keys() and len(keys)==175,"coverage")
    intervals={k:(tuple(r["stamps"][0]),tuple(r["last"])) for k,r in tape.items()}
    times,peers=clusters(intervals)
    groups,_=clusters(intervals,{k:v["owner"] for k,v in context.items()})
    rows=[]
    for k,r in tape.items():
        ref=keys[k]
        ev=r["events"]
        at,last,rev,f=ev[-1]
        state=context[k]
        pts=json.loads(state["snapshots"])
        flags=json.loads(state["flags"])
        counts=Counter(e[1] for e in ev)
        signal=last=="SIGNAL"
        end=pts["end"]
        issue=state["issue"]
        if not r["done"]:
            issue=issue or "UNTERMINATED"
        line=close="no_signal"
        mode="none"
        delay=""
        prices={}
        if signal:
            # SIGNAL payload is the line active at this close, not a prior obsolete line.
            bt,closed,seen,mode,level,known,pt,p,wt,w=f
            trig=ev[-2]
            check(trig[1]=="PIVOT_TRIGGER" and trig[0]==at==seen and trig[3][:2]==[closed,seen]
                  and 0<known<=bt and closed==bt+60<=seen and pt<wt<=bt and counts["SIGNAL"]==1,"clock")
            delay=seen-closed
            d=1 if ref["side"]=="LONG" else -1
            for name,e in (("line",level),("close",trig[3][-1])):
                label,gain,risk=room(d,p,w,e)
                if label=="missing":
                    issue=issue or "MISSING_PRICE"
                prices[name]=(label,str(gain),str(risk))
            line,close=prices["line"][0],prices["close"][0]
        reason="UNTERMINATED" if not r["done"] else "SIGNAL" if signal else f[0]
        competing=any(j in flags for j in FLAGS[:3])
        row=dict(key=k,year=year(ref),side=ref["side"],owner=state["owner"],initial=state["initial"],
                 interval=times[k],cluster=groups[k],issue=issue,reason=reason,mode=mode,
                 elapsed=(r["last"][0]-ev[0][0]),delay=delay,events=len(ev),line=line,close=close,
                 signal=int(signal),prior=end["prior"],other=end["other"],reverse=end["reverse"],
                 overlap=int(bool(peers[k])),opposite_overlap=int(any(keys[j]["side"]!=ref["side"] for j in peers[k])),
                 concurrent=int(end["overlap"]),opposite_end=int(end["opposite_shadow"]),conflict=int(competing),
                 gap=int(proofs[k]["gap"]),late=int(proofs[k]["delayed"]),prices=json.dumps(prices))
        for name in FLAGS:
            row[name]=int(name in flags)
        for name in NAMES:
            row[name]=counts[name]
        rows.append(row)
    return rows,context


def groupings(rows):
    yield "all",rows
    for col in ("year","side","initial"):
        for val in sorted({r[col] for r in rows}):
            yield str(val),[r for r in rows if r[col]==val]
    for y in (2024,2025,2026):
        for d in ("LONG","SHORT"):
            yield str(y)+"_"+d,[r for r in rows if r["year"]==y and r["side"]==d]


def count(rows,field,value):
    return sum(x[field]==value for x in rows)


def members(r):
    return dict(n=len(r),owners=len({x["owner"] for x in r}),intervals=len({x["interval"] for x in r}),
                components=len({x["cluster"] for x in r}))


def med(r,k):
    return median([x[k] for x in r]) if r else ""


def summary():
    sealed()
    rows,contexts=facts()
    write(LOCAL,"observed",rows)
    stages=[]
    endings=[]
    transitions=[]
    channels=[]
    exposures=[]
    samples=[]
    paths=[]
    for label,g in groupings(rows):
        sig=[x for x in g if x["signal"]]
        for name in NAMES:
            subset=[x for x in g if x[name]]
            stages.append(dict(group=label,stage=name,base=len(g),**members(subset),events=sum(x[name] for x in subset)))
        for why in sorted({r["reason"] for r in rows}):
            subset=[x for x in g if x["reason"]==why]
            endings.append(dict(group=label,end=why,base=len(g),**members(subset),median_sec=med(subset,"elapsed")))
        for line,close in sorted({(x["line"],x["close"]) for x in g}):
            subset=[x for x in g if (x["line"],x["close"])==(line,close)]
            transitions.append(dict(group=label,line=line,close=close,**members(subset)))
        for scope,subset in (("all",g),("signal",sig)):
            exposures.append(dict(group=label,scope=scope,**members(subset),
                **{col:sum(x[col] for x in subset) for col in (*FLAGS,"conflict","overlap","opposite_overlap",
                  "concurrent","opposite_end","gap","late")},issues=sum(bool(x["issue"]) for x in subset)))
        for v in ("watch","held","released","pending","ORDER_AMBIGUOUS"):
            subset=[x for x in sig if x["prior"]==v]
            channels.append(dict(group=label,prior=v,**members(subset),median_sec=med(subset,"elapsed"),
                 four=count(subset,"mode","NORMALIZED_COUNTERTREND"),simple=count(subset,"mode","SIMPLE_REACTION_BREAK"),
                 line_ge1=count(subset,"line","ge1"),close_ge1=count(subset,"close","ge1"),
                 replaced=sum(x["other"]!="none" for x in subset),reverse_held=count(subset,"reverse","held"),
                 conflict=sum(x["conflict"] for x in subset),overlap=sum(x["concurrent"] for x in subset),
                 late_signal=sum(x["delay"]>0 for x in subset)))
        if label=="all":
            for mode in sorted({x["mode"] for x in sig}):
                for prior in sorted({x["prior"] for x in sig}):
                    subset=[x for x in sig if x["mode"]==mode and x["prior"]==prior]
                    paths.append(dict(mode=mode,prior=prior,**members(subset),
                        line_ge1=count(subset,"line","ge1"),close_ge1=count(subset,"close","ge1"),
                        early_reverse=sum(x["conflict"] for x in subset)))
            for mark in ("start","peak","wave2","line","end"):
                points=[json.loads(contexts[x["key"]]["snapshots"]).get(mark) for x in g]
                points=[x for x in points if x]
                samples.append(dict(mark=mark,n=len(points),
                    **{v:count(points,"prior",v) for v in ("watch","held","pending","released")},
                    **{"new_"+v:count(points,"other",v) for v in ("watch","held","pending")},
                    **{"opp_"+v:count(points,"reverse",v) for v in ("watch","held","pending")},
                    overlap=sum(x["overlap"] for x in points)))
    for stem,table in (("stages",stages),("endings",endings),("room",transitions),("timing",channels),
                       ("exposure",exposures),("samples",samples),("modes",paths)):
        write(OUT,stem,table)
    print([r for r in exposures if r["group"]=="all"])
    check(not any(r["issue"] for r in rows) and int(read(OUT/"prefix.csv")[0]["diff"])==0,"STOP")
    check(all(x["four"]+x["simple"]==x["n"] for x in channels),"method")


if __name__=="__main__":
    summary()
