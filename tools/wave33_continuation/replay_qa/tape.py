"""Verified, ordered bar windows. No labels, gaps filled or terminal services."""
from collections import Counter, deque
from dataclasses import dataclass
import csv
from datetime import datetime, timezone
from heapq import merge
from controls import source, epoch, check, output


def fmt(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y.%m.%d %H:%M:%S") if t else ""


@dataclass(frozen=True, slots=True)
class Bar:
    tf: int
    t: int
    at: int
    o: float
    h: float
    l: float
    c: float

    def order(self):
        return self.at, self.t+self.tf, -self.tf

    def edge(self,d):
        return self.h if d==1 else self.l


@dataclass(frozen=True, slots=True)
class Start:
    d: int
    origin_time: int
    origin: float
    bar: int
    seen: int


def bars(tf, stats, gaps):
    last = None
    fn = source("upper_bars" if tf==300 else "lower_bars")
    with fn.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f,delimiter=";")
        check(next(reader)==["symbol","tf","bar_time","closed_at","known_at","open","high","low","close"],tf)
        for n,(sym,period,t,end,at,o,h,l,c) in enumerate(reader,2):
            check(sym=="XAUUSD+" and period=="PERIOD_M"+str(tf//60),n)
            check("2023.12.01"<=at<"2026.12.01" and "2023.11.30"<=t<"2026.12.01",n)
            b = Bar(tf,epoch(t),epoch(at),float(o),float(h),float(l),float(c))
            check(epoch(end)==b.t+tf<=b.at and b.t%tf==0,(tf,n,"time"))
            check(0<b.l<=min(b.o,b.c)<=max(b.o,b.c)<=b.h and
                  all(round(x,2)==x for x in (b.o,b.h,b.l,b.c)),(tf,n,"OHLC"))
            if last:
                check(last.at<=b.at and last.t<b.t,(tf,n,"out of order"))
                if last.at==b.at:
                    stats["same_tf_same_second"]+=1
                gap=(b.t-last.t)//tf-1
                if gap:
                    gaps.append(dict(tf=tf,from_inclusive=fmt(last.t+tf),to_exclusive=t,
                                     empty_slots=gap,reason="no_accepted_bar_cause_unknown"))
                    stats["gaps"]+=1
                    stats["empty_slots"]+=gap
            lag = b.at-b.t-tf
            stats["bars"]+=1
            stats["delayed"]+=int(lag>0)
            stats["max_delay_s"]=max(lag,stats["max_delay_s"])
            last=b
            yield b


def load(starts):
    # Search the accepted input once. Each lane starts immediately after its own M5 close.
    todo={s.bar:k for k,s in starts.items()}
    check(len(todo)==len(starts),"ambiguous break")
    stats={300:Counter(),60:Counter()}
    gaps=[]
    history={tf:deque(maxlen=4) for tf in stats}
    windows={}
    active={}
    ties=Counter()
    upper_only={}
    last=None
    for b in merge(*(bars(tf,c,gaps) for tf,c in stats.items()),key=Bar.order):
        if b.tf==300:
            upper_only[b.t+300]=b.at
        if b.tf==60 and (b.t+60)%300==0:
            if last and last.tf==300 and last.t+300==b.t+60 and last.at==b.at:
                ties["same_close"]+=1
                del upper_only[b.t+60]
            else:
                ties["unpaired_lower"]+=1
        for k in tuple(active):
            windows[k][1].append(b)
            if b.tf==300:
                active[k]+=1
                if active[k]==96:
                    del active[k]
        if b.tf==300 and b.t in todo:
            k=todo.pop(b.t)
            check(starts[k].seen==b.at,(k,"receipt"))
            check(all(len(q)==4 for q in history.values()),(k,"insufficient warmup"))
            windows[k]=({tf:tuple(q) for tf,q in history.items()},[b])
            active[k]=0
        history[b.tf].append(b)
        last=b
    check(not todo,("missing start",todo))
    check(ties["same_close"]==211626 and not ties["unpaired_lower"] and
          stats[300]["bars"]-ties["same_close"]==760,("clocks",ties))
    fields=("bars","delayed","max_delay_s","same_tf_same_second","gaps","empty_slots")
    counts=[dict(tf=tf,**{key:c[key] for key in fields},tied=ties["same_close"],
                 unpaired=c["bars"]-ties["same_close"] if tf==300 else ties["unpaired_lower"]) for tf,c in stats.items()]
    check(len(upper_only)==760,"missing M5 pairing")
    missing=[dict(close=fmt(t),upper_seen=fmt(at),reason="no_M1_same_close_cause_unknown")
             for t,at in upper_only.items()]
    return windows, counts, missing, sorted(gaps,key=lambda g:(g["from_inclusive"],g["tf"]))


if __name__=="__main__":
    import argparse
    from pathlib import Path
    args=argparse.ArgumentParser()
    args.add_argument("--out",type=Path)
    dest=args.parse_args().out
    _, counts,missing,gaps=load({})
    print(counts)
    output(dest,"coverage",counts)
    output(dest,"gaps",gaps)
    output(dest,"upper_only",missing)
