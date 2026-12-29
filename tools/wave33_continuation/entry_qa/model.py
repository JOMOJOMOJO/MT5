"""Offline translated scheduler and deliberately limited entry model. No terminal calls."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import random
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/"reports/qa/w33_wataame_entry_06"
SEED=332530
CUTS=(24,25,26,30,35,40)
VARIANTS=("stop","normal","shock","negative")


def translated():
    def read(name):
        return (ROOT/"mql"/name).read_text(encoding="utf-8-sig")
    def function(src,head):
        start=src.index(head)
        return src[start:src.index("\n  }",start)+4]

    core=read("Experts/Wave33Current.mq5")
    engine=read("Include/Wave33Visual/OppositeConflictEngine.mqh")
    sort=function(read("Include/Wave33Visual/BarOrder.mqh"),"void W33SortClosedBars(")
    sort=sort.replace("MqlRates &bars[],ENUM_TIMEFRAMES &periods[]","MqlRates[] bars,int[] periods")
    feed=function(core,"void FeedClosed()")
    assert feed.index("g_engine.Feed(")<feed.index("Drain();")
    feed=feed[:feed.index("bool accepted=")]+"Dispatch(periods[i],pending[i],now);\n     }\n  }"
    feed=feed.replace("MqlRates pending[];ENUM_TIMEFRAMES periods[];",
                      "MqlRates[] pending=new MqlRates[0];int[] periods=new int[0];")
    feed=feed.replace("MqlRates bars[];","MqlRates[] bars=null;").replace("now,bars);","now,ref bars);")
    feed=feed.replace("ArrayResize(","Array.Resize(ref ").replace("int n=ArraySize(pending);\n   W33",
                 "int count=ArraySize(pending);\n   W33").replace("i<n;i++","i<count;i++")
    guard=next(s.strip() for s in engine.splitlines() if "knownAt<bar.time+" in s and "bars[n-1].time" in s and "m_lower" not in s)
    accept="bool Accept(int tf,MqlRates bar,int knownAt,List<MqlRates> bars,int n){"+guard+"return true;}"
    generated=sort+feed+accept+function(core,"bool BothSourcesCurrent(")
    return (HERE/"fixture.cs").read_text()+generated.replace("datetime","int").replace("ENUM_TIMEFRAMES","int").replace("const int now","int now")+"}"


def schedule(prices,times,faults,start):
    ints=lambda a:",".join(map(str,a))
    call="[Replay]::Run(@("+ints(prices)+"),@("+ints(times)+"),@("+",".join("'"+f+"'" for f in faults)+"),"+str(start)+")"
    command="$ErrorActionPreference='Stop';Add-Type -TypeDefinition ([Console]::In.ReadToEnd());"+call
    proc=subprocess.run(["pwsh","-NoProfile","-NonInteractive","-Command",command],
                        input=translated(),capture_output=True,text=True,timeout=40)
    if proc.returncode:
        raise RuntimeError(proc.stderr)
    rows=[tuple(map(int,s.split(","))) for s in proc.stdout.splitlines()]
    assert [a-3600 for a,f,*_ in rows if f==0]==times
    assert all(low!=-99999 for _,_,_,_,low,_,_ in rows)
    return rows


def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def replay(cut,variant):
    # One observation per minute, arbitrary units. M5 aggregates M1. Fixed warm state.
    rng=random.Random(SEED)
    warm=[(110+rng.randrange(3),94-rng.randrange(3),100) for _ in range(24)]
    base=[100+rng.randrange(4) for _ in range(50)]
    base[:30]=[98,99,101,102,103,104,106,108,107,109,110,114,116,120,117,
               116,115,114,113,111,105,107,108,109,108,109,112,110,111,113]
    if variant=="stop":
        base=base[:cut]
    if variant=="shock":
        base[cut:]=[900 if i%2==0 else 5 for i in range(len(base)-cut)]
    if variant=="negative":
        base[13]=121  # positive control for detecting a changed past event, even at T=24
    results=[]
    for extension in (False,True):
        p=base.copy()
        if extension:
            p[20:min(len(p),cut,30)]=[114,115,116,117,116,117,118,119,121,125][:min(cut,30)-20]
            if variant=="normal":
                p[20:30]=[114,115,116,117,116,117,118,119,121,125]
        # For the shock run replace only future observations, including extension path.
        if variant=="shock":
            assert p[cut:]==base[cut:]
        rows=schedule(p,[60*(i+1) for i in range(len(p))],["ok"]*len(p),0)
        for d in (1,-1):
            events=[]
            upper=[]
            lower=[]
            state=dict(peak=0,peak_at=0,known=0,line=0,low=0,revision=0,signal=0,read=None)
            # Translate both price axes about 100. Use oriented prices for comparisons.
            px=lambda x:100+d*(x-100)
            edge=px(max(h for h,l,c in warm))
            atr=sum(h-l for h,l,c in warm[-14:])/14
            past=[]
            checkpoint=None
            for when,tf,t,h,l,c,ok in rows:
                minute=(when-3600)//60
                if tf==0:
                    state["read"]=[t,h,l]
                    if minute==cut:
                        checkpoint=digest([state,upper,lower])
                    continue
                if not ok or tf not in (60,300):
                    continue
                end=(t-3600+tf)//60
                if tf==300:
                    upper.append((end,h))
                    if h>state["peak"]:
                        if state["known"]:
                            state.update(revision=state["revision"]+1,known=0,line=0,low=0)
                            events.append((minute,"extend",px(h)))
                        state.update(peak=h,peak_at=end)
                        events.append((minute,"provisional",px(h)))
                    if len(upper)>=5 and upper[-3]==(state["peak_at"],state["peak"]) and sum(
                            v>=state["peak"] for _,v in upper[-5:])==1:
                        state["known"]=minute
                        state["low"]=min(v for k,v in lower if k>state["peak_at"])
                        events.append((minute,"fixed",px(state["peak"]),edge,atr,px(state["low"])))
                else:
                    if state["known"] and not state["signal"]:
                        if c<state["low"]:
                            state.update(low=c,line=0)
                            events.append((minute,"reset",px(c)))
                        if state["line"] and lower[-1][1]<=state["line"]<c:
                            state["signal"]=minute
                            b=d*(px(state["peak"])-edge)>.25*atr
                            events.append((minute,"cross",px(c),b and d*(px(c)-edge)<0))
                    lower.append((end,c))
                    if state["known"] and not state["line"] and not state["signal"] and end-2>state["peak_at"]:
                        w=[v for k,v in lower[-5:]]
                        if w[2]>max(w[:2]+w[3:]):
                            state["line"]=w[2]
                            events.append((minute,"reaction",px(w[2])))
                if minute<=cut:
                    past.append((when,tf,t,px(h),px(l),px(c),ok))
            assert checkpoint
            results.append(dict(inputs=digest([warm,d,p[:cut],past]),state=checkpoint,
                                past=[e for e in events if e[0]<=cut],full=events))
    return results


def prefix():
    for cut in CUTS:
        runs={}
        for v in VARIANTS:
            runs[v]=json.loads(subprocess.check_output([sys.executable,"-B",str(Path(__file__).resolve()),
                                                       "--child",str(cut),v],text=True))
        for i,ref in enumerate(runs["stop"]):
            key=lambda r:(r["inputs"],r["state"],r["past"])
            assert all(key(ref)==key(runs[v][i]) for v in ("normal","shock"))
            assert ref["past"]!=runs["negative"][i]["past"]
            assert runs["normal"][i]["full"]!=runs["shock"][i]["full"]
            if cut==40:
                assert any(e[1]==("cross" if i<2 else "extend") for e in ref["past"])
            yield dict(cut=cut,side=("L","S")[i%2],path="extension" if i>=2 else "reaction",
                       input_hash=ref["inputs"],state_hash=ref["state"],
                       events=json.dumps(ref["past"],separators=(",",":")),
                       **{v:digest(r[i]["past"]) for v,r in runs.items()})


def dispatch():
    # Synthetic active setup at +240. 95/96 M5 bars elapsed on timeout path.
    # M1 closes 109->111 vs known 110, then stays above it. No order emulation.
    for case in ("timeout","open","new_low","opposite"):
        for fault in ("ok","no_open","m5_fail","m5_zero","m5_recent","m5_dup","m1_fail","m1_zero",
                      "m1_recent","m1_dup","batch","batch_m5_recent","batch_m5_old","batch_m1_recent","batch_m1_old"):
            if case in ("new_low","opposite") and fault!="ok":
                continue
            batch=fault.startswith("batch")
            times=[600,601,660,900] if batch else [300,301,360,600]
            fm=fault.removeprefix("batch_") if fault!="batch" else "ok"
            rows=schedule([109]*4+[111]*11,times,[fm,"ok","ok","ok"],4)
            age=95 if case=="timeout" else 10
            active=line=True
            last=109
            trace=[]
            reads=[]
            candidate=raw=0
            for at,tf,t,h,l,c,accepted in rows:
                a=at-3600
                if not tf:
                    reads.append(f"{a}:{t-3600}/{h-3600}/{l}")
                    continue
                if tf not in (60,300):
                    continue
                end=t+tf-3600
                trace.append(f"{a}:M{tf//60}@{end}"+("" if accepted else "-dup"))
                if not accepted:
                    continue
                if tf==300:
                    age+=1
                    if age==96:
                        active=False
                        trace.append("expire")
                    continue
                # Two independent injected conditions, not inferred from one observation.
                if case=="new_low" and end==300:
                    line=False
                    trace.append("lose-line")
                if active and line and not raw and last<=110<c:
                    raw=a
                    trace.append("signal")
                    if case=="opposite":
                        active=False
                        trace.append("pair-block")
                    if active:
                        candidate=a
                        trace.append("handle")
                last=c
            yield dict(case=case,fault=fault,signal=raw,handle=candidate,
                       reads=" ".join(reads),trace=" ".join(trace))


def process(name,rows,output):
    buf=io.StringIO()
    writer=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if output:
        output.mkdir(parents=True,exist_ok=True)
        with (output/name).open("x",encoding="utf-8",newline="") as f:
            f.write(buf.getvalue())
    else:
        assert buf.getvalue()==(OUT/name).read_text(encoding="utf-8"),name
    print(name,len(rows),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--child",nargs=2)
    cli.add_argument("--out",type=Path)
    args=cli.parse_args()
    if args.child:
        print(json.dumps(replay(int(args.child[0]),args.child[1])))
    else:
        records=list(dispatch())
        index={(r["case"],r["fault"]):r for r in records}
        assert not index["timeout","ok"]["handle"] and index["timeout","m5_fail"]["handle"]==300
        assert not index["new_low","ok"]["signal"] and not index["opposite","ok"]["handle"]
        assert index["opposite","ok"]["signal"]==300
        process("dispatch.csv",records,args.out)
        process("prefix.csv",list(prefix()),args.out)
