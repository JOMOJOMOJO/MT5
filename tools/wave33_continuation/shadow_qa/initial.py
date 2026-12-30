"""Extract only the admission-time observables. No later owner or scenario labels."""
import csv
from collections import Counter,defaultdict
from contract import ARMS,LOCAL,OUT,c,epoch,read,write,check,guard,identity,D,sha
from engine import pivots
from tape import bars


def ledger(a,targets,control):
    ids={r["sid"]:r["key"] for r in control}
    bykey={identity(r):r["key"] for r in targets}
    rows=defaultdict(list)
    with c.path(a,"events").open("rb") as fp:
        fields=next(fp).decode("utf-8-sig").strip().split(";")
        for line in fp:
            h=line.split(b";",5)
            kind=h[1].strip(b'"')
            if kind not in (b"WAVE1_BREAK",b"WAVE1_PROVISIONAL",b"SKIP"):
                continue
            sid=h[4].strip(b'"').decode()
            if kind!=b"WAVE1_BREAK" and sid not in ids:
                continue
            r=dict(zip(fields,next(csv.reader([line.decode()],delimiter=";",strict=True)),strict=True))
            if kind==b"WAVE1_BREAK":
                i=(r["direction"],r["wave1_start_time"],D(r["wave1_start_price"]),
                   r["upper_break_level_time"],D(r["upper_break_level"]),r["upper_break_bar_time"])
                if i in bykey:
                    check(sid not in ids,"duplicate ID")
                    ids[sid]=bykey[i]
            if sid in ids and r["candidate_detected_at"]==r["event_at"]:
                rows[ids[sid]].append(r)
    return rows


def tests(seq,hidden,r,upper,index):
    kinds=["WAVE1_BREAK","WAVE1_PROVISIONAL"]+(["SKIP"] if hidden else [])
    yield "emission",[v["event_type"] for v in seq]==kinds
    if not seq:
        return
    x=seq[0]
    d=1 if r["side"]=="LONG" else -1
    bar,t,o,h=map(epoch,(r["bar"],r["seen"],r["origin"],r["level_time"]))
    p,q=D(r["price"]),D(r["level"])
    b=upper[index[bar]]
    prev=upper[index[bar]-1]
    yield "identity",all(v["direction"]==r["side"] and epoch(v["wave1_start_time"])==o and
         D(v["wave1_start_price"])==p and epoch(v["upper_break_level_time"])==h and
         D(v["upper_break_level"])==q and v["upper_break_bar_time"]==r["bar"] for v in seq)
    yield "time",all(v["event_at"]==r["seen"]==v["candidate_detected_at"] and
        epoch(v["upper_break_confirmed_at"])==bar+300<=t==b.at and
        v["symbol"]=="XAUUSD+" and v["upper_tf"]=="PERIOD_M5" and v["lower_tf"]=="PERIOD_M1" for v in seq)
    yield "break",h<o<bar and d*(q-p)>0 and d*(D(str(prev.c))-q)<=0<d*(D(str(b.c))-q) and d*(D(str(b.edge(-d)))-p)>=0
    for name,at,side,price in (("wave1_start",o,-d,p),("upper_break_level",h,d,q)):
        j=index[at]
        window=upper[j-2:j+3]
        yield name,len(window)==5 and window[-1].at<=bar and all(epoch(v[name+"_known_at"])==window[-1].at for v in seq) and any(
            u.side==side and u.t==at and D(str(u.price))==price for u in pivots(window,window[-1].at))
    yield "provisional",all(v["wave1_provisional_time"]==r["bar"] and
          D(v["wave1_provisional_price"])==D(str(b.edge(d))) for v in seq)
    yield "status",x["state"]=="WAVE1_BREAK_CANDIDATE" and x["entry_status"]=="CANDIDATE" and all(
          v["state"]=="WAVE1_TOP_TRACKING" for v in seq[1:]) and (not hidden or
          (seq[-1]["entry_status"]=="SKIPPED" and seq[-1]["reason"]==c.SAME))
    yield "reference",bool(x["h1_direction"]) and all(v["h1_direction"]==x["h1_direction"] and
          v["lower_recognition"]=="NORMALIZED_COUNTERTREND" and v["lower_entry_stage"]=="COUNTERTREND_NEGATION"
          and v["lower_unmet_reason"]=="WAITING_WAVE1_CONFIRMATION" for v in seq)
    yield "reset",all(all(not v[f] for f in ("wave1_peak_time","wave1_peak_known_at","wave2_extreme_time",
        "wave2_extreme_known_at","lower_structure_known_at","lower_pivot_times","fib_touch_at","order_sent_at",
        "fill_at","signal_at","signal_known_at","trigger_known_at","wave1_extension_started_at")) and
        all(D(v[f])==0 for f in ("wave1_revision","wave1_peak_fixed","wave1_peak_price","wave2_extreme_price",
        "trigger_line_price","wave1_extension_locked","wave1_extension_pending","connected_opposite_cancelled")) for v in seq)


def run():
    guard()
    targets=read(LOCAL/"keys.csv")
    controls=read(c.LOCAL/"targets.csv")
    extra={r["key"]:r for r in read(c.LANES/"keys.csv") if r["key"] in {t["key"] for t in controls}}
    check(len(extra)==18,"control count")
    upper=list(bars(300,Counter(),[]))
    index={b.t:j for j,b in enumerate(upper)}
    summary=[]
    failures=[]
    known={}
    for a in ARMS:
        current={t["key"] for t in controls if t["dest"]==a}
        ctrl=[v for v in read(c.LOCAL/(a+".csv")) if v["key"] in current]
        logs=ledger(a,targets,ctrl)
        for hidden,items in ((True,targets),(False,[extra[k] for k in sorted(current)])):
            if not items:
                continue
            good=Counter()
            for r in items:
                k=r["key"]
                try:
                    for name,passed in tests(logs[k],hidden,r,upper,index):
                        if passed:
                            good[name]+=1
                        else:
                            failures.append((a,k,name))
                    v=logs[k][0]
                    facts=tuple(v[f] for f in ("wave1_start_known_at","upper_break_level_known_at","h1_direction"))
                    if known.setdefault(k,facts)!=facts:
                        failures.append((a,k,"arm_disagreement"))
                except (KeyError,ValueError,IndexError,ArithmeticError) as e:
                    failures.append((a,k,type(e).__name__))
            summary.append(dict(arm=a,group="shadow" if hidden else "control",n=len(items),
                **{f:good[f] for f in "emission identity time break wave1_start upper_break_level provisional status reference reset".split()}))
    write(OUT,"initial",summary)
    if failures:
        write(LOCAL,"initial_stop",[dict(arm=a,key=k,issue=f) for a,k,f in failures])
        print("STOP",Counter(f for a,k,f in failures),len({k for a,k,f in failures}))
        raise ValueError("initial facts")
    data=[dict(key=r["key"],d=1 if r["side"]=="LONG" else -1,origin=epoch(r["origin"]),price=r["price"],
               bar=epoch(r["bar"]),seen=epoch(r["seen"]),known=epoch(known[r["key"]][0])) for r in targets]
    write(LOCAL,"starts",data)
    write(OUT,"initial_sha",[dict(n=len(data),sha=sha(LOCAL/"starts.csv"))])
    print("Initial projections verified",len(data),len(extra))


if __name__=="__main__":
    run()
