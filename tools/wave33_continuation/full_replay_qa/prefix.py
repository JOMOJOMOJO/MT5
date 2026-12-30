"""Prefix gate using only the fixed input roster and SEALED model outputs for sampling."""
import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

from fixed import OUT,REPORT,roster,windows,read,encode,digest,cohort,epoch,check,output,seal
from locked import records
from gate import run
from tape import fmt
from compare import canon

SEED="331010"
TYPES=("peak","extend","reconfirm","w2_update","lost","switch","tie","only","age95","age96","signal")
ONLY={epoch(t["close"]) for t in read(REPORT/"upper_only.csv")}


def boundaries(record):
    pred=record["result"]
    times=record["times"]
    active=pred["last"]
    age=0
    for i,(tf,t,at) in enumerate(times[:active+1]):
        if tf==300:
            if i:
                age+=1
            if age in (95,96):
                yield f"age{age}",i
            if t+300 in ONLY:
                yield "only",i
            if i+1<=active and times[i+1]==[60,t+240,at]:
                yield "tie",i
    prior=""
    extreme=False
    for e,i in zip(pred["events"],pred["indices"],strict=True):
        kind=e[1]
        if kind=="WAVE1_PEAK_CONFIRMED":
            yield "peak",i
        if kind=="WAVE1_EXTENSION_STARTED":
            prior=""
            extreme=False
            yield "extend",i
        if kind=="WAVE1_EXTENDED_CONFIRMED":
            yield "reconfirm",i
        if kind=="WAVE2_EXTREME":
            if extreme:
                yield "w2_update",i
            extreme=True
        if kind=="LOWER_STRUCTURE_LOST":
            yield "lost",i
        if kind=="LOWER_STRUCTURE_CONFIRMED":
            if prior=="NORMALIZED_COUNTERTREND" and e[3][0]=="SIMPLE_REACTION_BREAK":
                yield "switch",i
            prior=e[3][0]
        if kind=="SIGNAL":
            yield "signal",i


def choose(folder):
    best={}
    counts=Counter()
    for k,row,p,obj in records(folder):
        check(p["stage"]=="OK",k)
        for kind,i in set(boundaries(obj)):
            label=kind,*cohort(row)
            counts[label]+=1
            score=(digest(f"{SEED}|{kind}|{k}|{i}"),k,i)
            if label not in best or score<best[label]:
                best[label]=score
    selected=defaultdict(list)
    for kind in TYPES:
        for year in (2024,2025,2026):
            for side in ("LONG","SHORT"):
                label=kind,year,side
                _,key,i=best.get(label,("","",None))
                selected[key].append(dict(kind=kind,year=year,side=side,available=counts[label],
                                          key=key,boundary=i))
    return selected


def test_cut(inputs,tape,i,baseline,state):
    left=tape[:i+1]
    a,stopped=run(inputs,left,{i})
    n=len(a.events)
    future=tape[i+1:]
    changed=[replace(b,o=x,h=x+1,l=x-1,c=x) for j,b in enumerate(future)
             for x in (b.c*(0.7 if j%2 else 1.3),)]
    if changed:
        b,shock=run(inputs,left+changed,{i})
        other=shock[i]
        same=a.events==b.events[:n]
    else:
        other=""
        same=True
    ok=state==stopped[i] and (not other or other==state) and same and a.events==baseline.events[:n]
    return dict(index=i,at=fmt(tape[i].at),tf=tape[i].tf,future=len(future),active=int(not a.done),
                n=n,normal=state,stop=stopped[i],shock=other,match=int(ok))


def execute(folder):
    ids=roster()
    selected=choose(folder)
    print("selected",sum(len(v) for k,v in selected.items() if k),flush=True)
    starts,inputs=windows(ids)
    earlier={(r["key"],int(r["index"])):r["state"] for file in ("dev_prefix","comparison_prefix")
             for r in read(REPORT/(file+".csv"))}
    check(len(earlier)==725,"prior cut count")
    extra=[]
    for row in selected.get("",[]):
        extra.append(dict(**row,role="no_boundary"))
    errors=[]
    totals=[]
    prior_count=0
    with (folder/"local/prefix.jsonl").open("x",encoding="utf8",newline="") as fp:
        for k,_,p,obj in records(folder):
            warm,tape=inputs.pop(k)
            init=(starts[k],warm)
            check(obj["times"]==[[b.tf,b.t,b.at] for b in tape],k)
            last_at=obj["result"]["events"][-1][0]
            end=max(i for i,b in enumerate(tape) if b.at==last_at)
            basic={0,end//2,end}
            ties=[i for i in range(end) if tape[i].tf==300 and tape[i].at==tape[i+1].at]
            if ties:
                basic.update([ties[-1],ties[-1]+1])
            chosen=defaultdict(list)
            for row in selected.get(k,[]):
                i=row["boundary"]
                for step,role in ((0,"after_M5"),(1,"after_M1")) if row["kind"]=="tie" else ((-1,"before"),(0,"after")):
                    if i+step>=0:
                        chosen[i+step].append(dict(**row,role=role))
                    else:
                        extra.append(dict(**row,role="before_start"))
            cuts=sorted(basic|chosen.keys())
            baseline,states=run(init,tape,set(cuts))
            same=digest(encode([canon(e) for e in baseline.events]))==p["trace"]
            values=[]
            for i in cuts:
                record=test_cut(init,tape,i,baseline,states[i])
                prior=earlier.get((k,i))
                prior_count+=int(prior is not None)
                record.update(basic=int(i in basic),prior=int(prior is not None))
                if not record["match"] or not same or (prior and states[i]!=prior):
                    errors.append(dict(key=k,index=i,baseline=int(same),prior=int(not prior or states[i]==prior),
                                       invariance=record["match"]))
                for request in chosen.get(i,[]):
                    extra.append(dict(**request,**record))
                values.append(record)
            serialized=encode(dict(key=k,cuts=values))
            fp.write(serialized+"\n")
            totals.append(dict(key=k,basic=len(basic),extra_unique=len(cuts)-len(basic),n=len(cuts),
                          changed=sum(r["future"]>0 for r in values),
                          live_changed=sum(r["future"]>0 and r["active"] for r in values),
                          cut_only=sum(not r["future"] for r in values),
                          prior=sum(r["prior"] for r in values),failed=sum(not r["match"] for r in values),
                          trace_match=int(same),proof=digest(serialized)))
            if len(totals)%500==0:
                print("tested",len(totals),"errors",len(errors),flush=True)
    output(folder,"prefix",totals)
    fields="kind year side available key boundary role index at tf future active n normal stop shock match basic prior".split()
    output(folder,"boundaries",extra,fields)
    output(folder,"prefix_errors",errors,"key index baseline prior invariance".split())
    seal(folder,"prefix_seal",["prefix.csv","boundaries.csv","prefix_errors.csv","local/prefix.jsonl"])
    print({k:sum(r[k] for r in totals) for k in ("basic","extra_unique","n","changed","live_changed","cut_only","prior","failed")})
    check(not errors and prior_count==725 and len(totals)==3109,"STOP prefix")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--out",type=Path,default=OUT)
    execute(cli.parse_args().out)
