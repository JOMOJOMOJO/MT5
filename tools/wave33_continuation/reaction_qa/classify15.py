"""First observed constraint, later transitions and simultaneous lines without price optimisation."""
from collections import Counter
from statistics import median
import json
from scope15 import OUT,LOCAL,check,read,write,TOTAL
from assess import references
from project import sealed
from trace15 import ratio

FLAGS=("ever_ge","first_ge","switch","reprice","cancel","recovered","worse","same_wave_loss",
       "wave_loss","new_wave","both","alt_ge","alt_fresh","alt_close","earlier_ge","prior_or_alt",
       "already","prepassed","retest","recross","price_loss","pad_loss","late_choice","gap","delay")
STAGES=("floor","sl_pad","ask","close","plan")
CLOCKS=("defined","ge","lt","invalid_risk","no_reward")


def wave(r):
    return r["rev"],r["peak"],r["wt"],r["w"]


def describe(row,a,verified):
    events=row["events"]
    steps=row["steps"]
    final=steps[-1]
    signal=events[-1][1]=="SIGNAL"
    same=wave(final)
    ctx={f:0 for f in FLAGS}
    ctx.update(gap=int(row["gaps"]>0),delay=int(row["delay"]>0),late_choice=int(verified["late"]))
    active=[]
    first_loss=""
    times={}
    previous=None
    chosen_forms=[]
    selected_alt=set()
    def mark(name,v=True):
        if v:
            ctx[name]=1
    def time(prefix,value,at):
        times.setdefault(prefix+"_"+value,at)
        if value in ("ge","lt"):
            times.setdefault(prefix+"_defined",at)
    for r in steps:
        t=r["t"]
        for line in r.get("forms",[]):
            if line["selected"]:
                chosen_forms.append(line)
                mark("already",line["already"])
                mark("prepassed",line["prepassed"])
                check(line["anchor"]<line["pivot_known"]<=line["at"]<=t,"line causal")
        if r["tf"]!=60:
            continue
        if r["w"] and r["peak"]:
            time("bar",r["close"],t)
            time("bar0",r["close0"],t)
        cur=r.get("cur")
        if cur and cur["why"]=="cancelled":
            mark("cancel")
        if not cur or cur["why"]!="usable":
            continue
        check(cur["chosen"]<=r["b"] and cur["known"]<=r["b"] and r["fib"],"strict")
        active.append(r)
        for prefix,source in (("line","pad"),("line0","pure")):
            time(prefix,cur[source],t)
        time("close",r["close"],t)
        time("close0",r["close0"],t)
        good=cur["pad"]=="ge"
        mark("ever_ge",good)
        mark("retest",cur["above"])
        stamp=(wave(r),cur["m"],cur["key"],cur["chosen"])
        if cur["above"]:
            selected_alt.add(stamp)
        if cur["cross"] and stamp in selected_alt:
            mark("recross")
        if previous:
            old=previous["cur"]
            identical=wave(previous)==wave(r)
            mark("new_wave",not identical)
            mark("switch",old["m"]!=cur["m"])
            mark("reprice",identical and old["l"]!=cur["l"])
            lost=old["pad"]=="ge" and not good
            mark("recovered",old["pad"]!="ge" and good)
            mark("worse",lost)
            mark("same_wave_loss",lost and identical and old["l"]!=cur["l"])
            mark("wave_loss",lost and not identical)
            if lost and not first_loss:
                first_loss="wave_change" if not identical else "line_change"
        else:
            mark("first_ge",good)
            if not good:
                first_loss="geometry" if cur["pure"]!="ge" else "pad"
        if t<final["t"] and wave(r)==same and good:
            mark("earlier_ge")
        other=r.get("alt")
        if other and other["why"]=="usable":
            mark("both")
            check(other["m"]!=cur["m"] and other["chosen"]<=r["b"],"alternate")
            if wave(r)==same and other["pad"]=="ge":
                times.setdefault("alternate_ge",t)
                mark("alt_ge")
                if other["cross"]:
                    times.setdefault("alternate_hit",t)
                    mark("alt_fresh")
                    if r["close"]=="ge":
                        times.setdefault("alternate_hit_ge",t)
                        mark("alt_close")
        previous=r
    if signal:
        z=final["cur"]
        mark("price_loss",z["pad"]=="ge" and final["close"]!="ge" and z["why"]=="usable")
        mark("pad_loss",z["pure"]=="ge" and z["pad"]!="ge")
        if not first_loss and ctx["price_loss"]:
            first_loss="close_progress"
    else:
        z=final.get("cur")
        if not z or z["why"]=="cancelled":
            z={}
    if not active:
        first_loss="no_strict_line"
    if not first_loss:
        first_loss="other"
    mark("prior_or_alt",ctx["earlier_ge"] or ctx["alt_ge"])
    initial=active[0]["cur"] if active else {}
    # Distinguish structural availability, actual switch timing, and observed terminal price.
    return dict(key=a["key"],chain=a["chain"],year=a["year"],side=a["side"],kind=a["kind"],
        stage=verified["stage"],method=a["method"],quality=a["quality"],lag=int(a["lag"])>0,
        cause=first_loss,start=a["start"],end=a["end"],initial=initial.get("pad","none"),
        initial_mode=initial.get("m","none"),initial_line=initial.get("l",""),
        active_n=len(active),first_at=active[0]["t"] if active else "",
        last_strict=active[-1]["cur"]["l"] if active else "",last_level=z.get("l",""),
        end_pure=z.get("pure","none"),end_pad=z.get("pad","none"),close_floor=final["close"] if signal else "none",
        formed=len(chosen_forms),first_form=chosen_forms[0]["first"] if chosen_forms else "",
        pivot_lag=chosen_forms[0]["pivot_known"]-chosen_forms[0]["anchor"]-60 if chosen_forms else "",
        first_time=json.dumps(times,sort_keys=True),**ctx)


def groups(rows):
    yield "all",rows
    yield "primary",[x for x in rows if x["kind"] in ("expired","room","filled")]
    yield "filters",[x for x in rows if x["kind"] in ("A","H1")]
    for key in TOTAL:
        yield key,[x for x in rows if x["kind"]==key]
    for key in STAGES:
        yield key,[x for x in rows if x["stage"]==key]


def dims(rows):
    yield "total",rows
    for col in ("year","side","method","quality"):
        for val in sorted({x[col] for x in rows}):
            yield val,[x for x in rows if x[col]==val]
    for y,d,m in sorted({(x["year"],x["side"],x["method"]) for x in rows}):
        yield "_".join((y,d,m)),[x for x in rows if (x["year"],x["side"],x["method"])==(y,d,m)]


def size(g):
    return dict(n=len(g),components=len({x["chain"] for x in g}))


def metrics(g):
    n=len(g)
    values={k:sum(x[k] for x in g) for k in FLAGS}
    values.update(terminal_delay=sum(x["lag"] for x in g),strict=sum(bool(x["active_n"]) for x in g))
    return dict(**size(g),**values,**{f+"_pct":round(100*v/n,3) for f,v in values.items()})


def main():
    sealed()
    check(int(read(OUT/"verification.csv")[0]["failed"])==0 and int(read(OUT/"cuts.csv")[0]["diff"])==0,"gate")
    cases=references()
    evidence={r["key"]:r for r in read(LOCAL/"first.csv")}
    rows=[]
    with (LOCAL/"projection.jsonl").open() as f:
        for t in f:
            row=json.loads(t)
            k=row["key"]
            rows.append(describe(row,cases[k],evidence[k]))
    check(len(rows)==len(cases)==1846,"denominator")
    write(LOCAL,"diagnosis",rows)
    totals=[]
    causes=[]
    steps=[]
    timing=[]
    for name,g in groups(rows):
        for label,v in dims(g):
            totals.append(dict(group=name,stratum=label,**metrics(v)))
            for cause in sorted({r["cause"] for r in v}):
                u=[r for r in v if r["cause"]==cause]
                causes.append(dict(group=name,stratum=label,cause=cause,base=len(v),**size(u),
                                   pct=round(100*len(u)/len(v),3)))
        for col in ("initial","end_pure","end_pad","close_floor"):
            for k,n in sorted(Counter(x[col] for x in g).items()):
                steps.append(dict(group=name,point=col,value=k,n=n,base=len(g),pct=round(100*n/len(g),3)))
        for prefix in ("line","line0","close","close0","bar","bar0"):
            for clock in CLOCKS:
                f=prefix+"_"+clock
                sec=[m[f]-int(x["start"]) for x in g if f in (m:=json.loads(x["first_time"]))]
                timing.append(dict(group=name,measure=f,n=len(sec),base=len(g),median_s=median(sec) if sec else ""))
    for name,d in (("counts",totals),("constraints",causes),("geometry",steps),("clocks",timing)):
        write(OUT,name,d)
    floor=next(r for r in totals if r["group"]=="floor" and r["stratum"]=="total")
    check(floor["n"]==674,"floor")
    verdict="PASS" if 2*floor["prior_or_alt"]>674 else "FAIL"
    print("R15-L",verdict,{k:v for k,v in floor.items() if not k.endswith("_pct")})


if __name__=="__main__":
    main()
