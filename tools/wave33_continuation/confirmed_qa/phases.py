"""Causal scheduler for the two slots. No reference log, cohort or order tape access."""
from math import isfinite
from scope import WHY, BLOCK, check
from slots import Book
from engine import pivots

PHASES=("begin","buy","sell","append","structure","resolve","dispatch")


def qualifies(o,now):
    if not o or not o.lane or o.blocked() or o.ever or o.peer:
        return False
    l,s=o.lane,o.s.start
    # reset_peak clears known during a pending extension.
    return (o.d in (-1,1) and bool(o.s.key) and 0<s.seen<=now and
            0<s.bar+300<=now and 0<s.origin_time<=o.s.known<=now and
            s.origin_time<l.peak_t<=l.known<=now and l.now<=now and
            isfinite(l.peak) and isfinite(s.origin) and o.d*(l.peak-s.origin)>0)


class Dual(Book):
    def __init__(self):
        super().__init__()
        self.cases=[]
        self.frame=None
        self.gates={}
        self.rivals={}
        self.last_upper=0
        self.exit_seen=None

    def external(self,k,at,kind,args):
        # Only a previously dispatched signal can consume an external event.
        o=self.results.get(k)
        if not o or self.gates.get(k)!=(o.signal,"PASS"):
            if not o:
                raise ValueError("external before admission")
            o.flag("MISSING_INPUT:unexpected_execution")
            return
        super().external(k,at,kind,args)
        if kind=="EXIT" and o.at==at:
            self.exit_seen=(k,at)

    def begin(self,b):
        check(b.tf==60 and b.at>=self.last and not self.frame,"M1 clock")
        self.last=b.at
        members=tuple(self.slots[d].s.key for d in (1,-1) if d in self.slots)
        flags=[]
        if len(members)==2:
            flags.append("both_live")
            if any(not o.lane.known for o in self.slots.values()):
                flags.append("unfixed")
            if any(o.lane.rev and not o.lane.known for o in self.slots.values()):
                flags.append("extending")
            if all(o.lane.known for o in self.slots.values()) and any(o.ever for o in self.slots.values()):
                flags.append("fixed_submitted")
            if any(o.held for o in self.slots.values()):
                flags.append("holding")
            if self.last_upper==(b.at,b.t+60):
                flags.append("same_close")
            if b.at>b.t+60:
                flags.append("delayed")
        if self.exit_seen:
            flags.append("first_after_exit")
            self.exit_seen=None
        self.frame=dict(members=members,flags=flags,signals=[],pair=False)

    def observe(self,d,b):
        o=self.slots.get(d)
        if not o:
            return
        if o.signal:
            if not o.held:
                o.flag("STATE_UNKNOWN:pending_across_bar")
            return
        l=o.lane
        check(not l.done and l.now<=b.at and b.t+60<=b.at,"lower clock")
        l.now=b.at
        if l.known and b.t>=l.from_t:
            l.retrace(b,True)
        if not l.done:
            return
        _,kind,_,facts=l.events[-1]
        if kind=="INVALIDATE":
            self.release(o,b.at,facts[0])
            if self.frame["signals"]:
                self.frame["flags"].append("signal_then_other_invalid")
        else:
            check(kind=="SIGNAL","unexpected terminal")
            o.signal=b.at
            o.stage="STAGED"
            self.frame["signals"].append(o.s.key)

    def resolve(self,b):
        x,y=(self.slots.get(d) for d in (1,-1))
        if len(self.frame["members"])==2 and len(self.slots)==1:
            self.frame["flags"].append("one_invalid")
        if not (qualifies(x,b.at) and qualifies(y,b.at) and x.s.key!=y.s.key):
            return
        self.frame["pair"]=True
        for o,p in ((x,y),(y,x)):
            self.rivals[o.s.key]=p.s.key
            o.ext|=p.ext
            if p.issue:
                o.flag("STATE_UNKNOWN:other_side")
            o.events.append((b.at,"INVALIDATE",o.lane.rev,(WHY,)))
            self.release(o,b.at,WHY)

    def dispatch(self,b):
        f=self.frame
        for k in f["signals"]:
            o=self.results[k]
            check(k not in self.gates and o.stage=="STAGED","double dispatch")
            if o.at:
                check(o.why==WHY,"unknown late cancellation")
                self.gates[k]=(b.at,BLOCK)
                f["flags"].append("blocked")
            else:
                self.gates[k]=(b.at,"PASS")
                o.stage="RISK_CHECK"
        if f["flags"]:
            self.cases.append((b.at,f["members"],f["pair"],tuple(f["flags"])))
        self.frame=None

    def apply(self,action):
        kind,data=action
        if kind=="bar":
            check(data.tf==300 and not self.frame,"upper")
            self.last_upper=(data.at,data.t+300)
            super().feed(data)
        elif kind=="begin":
            self.begin(data)
        elif kind in ("buy","sell"):
            self.observe(1 if kind=="buy" else -1,data)
        elif kind in ("append","structure"):
            for d in (1,-1):
                o=self.slots.get(d)
                if not o or o.signal:
                    continue
                l=o.lane
                if kind=="append":
                    l.lower.append(data)
                    l.raw.extend(pivots(l.lower[-5:],data.at))
                else:
                    l.structure()
        elif kind=="resolve":
            self.resolve(data)
        elif kind=="dispatch":
            self.dispatch(data)
        elif kind in ("seed","external"):
            check(not self.frame,"dispatch not finished")
            super().step(action)
        else:
            raise ValueError(kind)

    def consume(self,a):
        if a[0]=="bar" and a[1].tf==60:
            for name in PHASES:
                self.apply((name,a[1]))
        else:
            self.apply(a)
