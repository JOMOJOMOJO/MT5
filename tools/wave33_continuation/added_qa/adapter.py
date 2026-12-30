"""External measurements for one arm. Structural feed remains the frozen Dual."""
from collections import Counter,deque,defaultdict
from heapq import merge
from decimal import Decimal
import csv
import re
from cohort import ARMS,LOCAL,check,read,path,epoch
from phases import Dual
from slots import Seed
from tape import Bar,Start,bars

EXEC={"RISK_CHECK","MATURITY_CHECK","H1_PREORDER","ORDER","FILL","EXIT"}
MINIMUM="RISK_SIZE_BELOW_MIN_LOT"


def seeds(a):
    table=read(LOCAL/(a+".csv"))
    byid={r["sid"]:r["key"] for r in table}
    s={r["key"]:Seed(r["key"],Start(int(r["d"]),int(r["origin"]),float(r["price"]),
                                      int(r["bar"]),int(r["seen"])),int(r["known"])) for r in table}
    check(len(s)==len(byid)==len(table),"multiplicity")
    return s,byid


def events(a,ids,types):
    allowed={k.encode():v for k,v in ids.items()}
    wanted={x.encode() for x in types}
    with path(a,"events").open("rb") as fp:
        fields=next(fp).decode("utf-8-sig").strip().split(";")
        for n,line in enumerate(fp,2):
            h=line.split(b";",5)
            if h[1].strip(b'"') not in wanted:
                continue
            k=allowed.get(h[4].strip(b'"'))
            if not k:
                continue
            values=next(csv.reader([line.decode()],delimiter=";",strict=True))
            check(len(values)==len(fields) and "2023.12.01"<=values[0]<"2026.12.01","event scope")
            yield k,n,dict(zip(fields,values))


def sizes(a,ids):
    # Project both sizing states identically. No reason, volume or phase goes to the model.
    data={}
    with path(a,"relative_cost_risk").open(encoding="utf-8-sig",newline="") as fp:
        for r in csv.DictReader(fp,delimiter=";"):
            if r["phase"] not in ("SIZE_READY","SIZE_REJECT") or r["setup_id"] not in ids:
                continue
            check("2023.12.01"<=r["observed_at"]<"2026.12.01","size scope")
            i=(ids[r["setup_id"]],epoch(r["observed_at"]))
            check(i not in data,"duplicate size")
            data[i]=tuple(r[f] for f in ("effective_budget","one_lot_loss","volume_min","volume_step","volume_max"))
    return data


def quantity(args):
    budget,loss,minimum,step,maximum=map(Decimal,args)
    check(min(budget,loss,minimum,step)>0 and maximum>=minimum,"invalid lot facts")
    return (int(min(budget/loss,maximum)/step+Decimal("1e-9"))*step).quantize(Decimal(".00000001"))>=minimum


def beyond(d,peak,level,atr):
    return level>0 and atr>0 and d*(peak-level)/atr>.25+1e-10


class Arm(Dual):
    def __init__(self,arm):
        super().__init__()
        check(arm in ARMS,arm)
        self.arm=arm
        self.sized={}

    def external(self,k,at,kind,args):
        if kind=="SIZE":
            o=self.results[k]
            if not (self.gates.get(k)==(at,"PASS") and not o.at and
                    o.stage=="SIZE" and at==o.signal and k not in self.sized):
                o.flag("MISSING_INPUT:size_order")
                return
            self.sized[k]=quantity(args)
            if self.sized[k]:
                o.stage="ORDER"
            else:
                self.release(o,at,MINIMUM)
            return
        super().external(k,at,kind,args)
        o=self.results[k]
        if o.at or o.issue:
            return
        if kind=="RISK_CHECK" and self.arm=="base":
            o.stage="SIZE"
        if kind=="MATURITY_CHECK" and self.arm in ("A","AB"):
            if self.arm=="AB" and beyond(o.d,o.lane.peak,*o.h1):
                self.release(o,at,"W1_BEYOND_H1_24")
            else:
                o.stage="SIZE"
        if kind=="H1_PREORDER" and self.arm=="inside":
            o.stage="SIZE"


def observations(a,ids):
    data=sizes(a,ids)
    after=dict(base="RISK_CHECK",A="MATURITY_CHECK",AB="MATURITY_CHECK",inside="H1_PREORDER")[a]
    for k,n,r in events(a,ids,EXEC):
        kind=r["event_type"]
        t=epoch(r["event_at"])
        args=()
        if kind=="RISK_CHECK":
            args=tuple(float(r[f]) for f in ("entry_price","tp_rr_price","sl_price"))
        elif kind=="MATURITY_CHECK":
            args=tuple(float(re.search(r"(?:^| )"+f+r"=([^ ]+)",r["reason"])[1])
                       for f in ("h1_level","atr14"))
        elif kind=="H1_PREORDER":
            args=(float(r["entry_price"]),)
        yield (t,2,n),("external",(k,t,kind,args))
        if kind==after and (k,t) in data:
            yield (t,2,n),("external",(k,t,"SIZE",data.pop((k,t))))
    check(not data,"unmatched sizing inputs")


def accepted(s):
    # The four input hashes must match before this canonical copy can be used.
    todo={u.start.bar:u for u in s.values()}
    check(len(todo)==len(s),"multiple admissions at a bar")
    stats={tf:Counter() for tf in (300,60)}
    gaps=[]
    hist={tf:deque(maxlen=4) for tf in stats}
    last=None
    for b in merge(*(bars(tf,c,gaps) for tf,c in stats.items()),key=Bar.order):
        check(not last or last.order()<b.order(),"bar order")
        yield (b.at,1,0),("bar",b)
        if b.tf==300 and b.t in todo:
            u=todo.pop(b.t)
            check(u.start.seen==b.at and all(len(q)==4 for q in hist.values()),"warm-up")
            yield (b.at,1,0),("seed",(u,b,{tf:tuple(q) for tf,q in hist.items()}))
        hist[b.tf].append(b)
        last=b
    check(not todo and stats[300]["bars"]==212386 and stats[60]["bars"]==1060213,"stream")


def timeline(a,s,ids):
    # Stable within-second ledger order. Check the other callback order separately.
    last=0
    for (t,_,_),action in merge(accepted(s),observations(a,ids),key=lambda it:it[0]):
        check(t>=last,"backdated external")
        last=t
        yield action
