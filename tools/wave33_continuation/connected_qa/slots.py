"""Two direction slots around an unchanged Lane. Only one visible action at a time."""
from dataclasses import dataclass
from math import isfinite
from protocol import POINT, PAIR, check
from engine import Lane
from tape import Start


@dataclass(frozen=True)
class Seed:
    key: str
    start: Start
    known: int


class Owner:
    def __init__(self,s):
        self.s=s
        self.d=s.start.d
        self.lane=None
        self.pending=self.ever=self.held=False
        self.sent=self.filled=0
        self.peer=self.why=self.issue=""
        self.at=self.signal=0
        self.ext=False
        self.events=[]
        self.journal=[]
        self.shared=()
        self.stage="OPEN"
        self.h1=None
        self.decision=()

    def flag(self,reason):
        if not self.issue:
            self.issue=reason

    def blocked(self):
        return self.pending or self.held or self.sent>0 or self.filled>0 or bool(self.at)


def eligible(old,s,at):
    if old is None or old.blocked() or not old.lane:
        return False
    l=old.lane
    new=s.start
    return (old.s.key!=s.key and new.d==-old.d and old.d in (1,-1)
            and 0<old.s.start.seen<new.seen<=at and l.now<=at and 0<l.known<=at
            and 0<s.known<=at and 0<new.bar+300<=at
            and 0<l.peak_t==new.origin_time<=at and isfinite(new.origin)
            and isfinite(l.peak) and abs(new.origin-l.peak)<=POINT*(.5+1e-9))


class Book:
    def __init__(self):
        self.slots={}
        self.opaque={}
        self.recent={}
        self.i=0
        self.results={}
        self.last=0

    def release(self,o,at,reason):
        check(self.slots[o.d] is o and not o.at,"release")
        o.at,o.why=at,reason
        if o.signal or o.issue:
            self.recent[o.d]=(o.opened+96,o.ext,o.issue)
        del self.slots[o.d]

    def feed(self,b):
        check(b.at>=self.last,"clock")
        self.last=b.at
        if b.tf==300:
            self.i+=1
            self.recent={d:r for d,r in self.recent.items() if r[0]>self.i}
            for d,(t,n) in list(self.opaque.items()):
                if n+1>=96:
                    del self.opaque[d]
                else:
                    self.opaque[d]=(t,n+1)
        for d in (1,-1):
            o=self.slots.get(d)
            if not o:
                continue
            if o.signal:
                if not o.held:
                    o.flag("STATE_UNKNOWN:pending_across_bar")
                continue
            o.lane.feed(b)
            if o.lane.done:
                _,kind,_,facts=o.events[-1]
                if kind=="INVALIDATE":
                    self.release(o,b.at,facts[0])
                else:
                    check(kind=="SIGNAL","terminal")
                    o.signal=b.at
                    o.stage="RISK_CHECK"

        # Never adjudicate the other policy. Detect a dependence instead.
        if b.tf==60:
            live=[o for o in self.slots.values() if not o.ever and not o.blocked() and o.lane.known]
            for o in live:
                if len(live)>1 or self.opaque.get(-o.d,(0,0))[1]>=2:
                    o.flag("STATE_UNKNOWN:unresolved_other_policy")

    def barrier(self,d,b):
        # Anonymous admission. No anchors, pair, reason, update or termination imported.
        if d in self.slots:
            self.slots[d].flag("STATE_UNKNOWN:masked_same_owner")
        other=self.slots.get(-d)
        if other and not other.blocked() and other.lane.known and other.s.start.seen<b.at:
            other.flag("STATE_UNKNOWN:masked_new_origin")
        self.opaque[d]=(b.t,0)

    def admit(self,s,b,warm,adopted=True):
        d=s.start.d
        if not adopted:
            # Search/Create(false) restores the owner. Discovery/break reuse out of scope.
            return
        check(s.key not in self.results and b.at==self.last==s.start.seen and
              s.start.bar==b.t and b.tf==300 and 0<s.known<=b.at,"admission")
        new=Owner(s)
        new.opened=self.i
        for _,external,issue in self.recent.values():
            new.ext|=external
            if issue:
                new.flag('STATE_UNKNOWN:prior_release')
        self.recent.pop(d,None)
        self.results[s.key]=new
        self.opaque.pop(d,None)
        if d in self.slots:
            self.slots[d].flag("STATE_UNKNOWN:occupied")
            new.flag("STATE_UNKNOWN:occupied")
            return
        if -d in self.opaque:
            t,n=self.opaque[-d]
            if n>=2 and s.start.origin_time>=t:
                new.flag("STATE_UNKNOWN:masked_prior")
        old=self.slots.get(-d)
        self.slots[d]=new
        new.decision=(b.at,old.s.key if old else "",old.stage if old else "",
                      old.lane.known if old else 0,old.lane.rev if old else 0)
        if old:
            new.ext|=old.signal>0 or old.ext
            if old.issue:
                new.flag("STATE_UNKNOWN:affected_prior")
        if eligible(old,s,b.at):
            l=old.lane
            shared=(l.peak_t,l.peak,l.known,l.rev)
            for a,p,rev in ((old,new,l.rev),(new,old,0)):
                a.peer=p.s.key
                a.ext|=p.ext
                if p.issue:
                    a.flag('STATE_UNKNOWN:pair_member')
                a.shared=shared
                a.events.append((b.at,"INVALIDATE",rev,(PAIR,)))
                self.release(a,b.at,PAIR)
            return
        new.lane=Lane(s.start,warm,b)
        new.events=new.lane.events

    def external(self,k,at,kind,args):
        check(at>=self.last,"external clock")
        self.last=at
        o=self.results.get(k)
        if not o or not o.signal or o.at or (kind!=o.stage and not (kind=="REJECT" and o.pending)) or (
                kind not in ("FILL","EXIT","REJECT") and at!=o.signal):
            if o:
                o.flag("MISSING_INPUT:unexpected_"+kind)
            return
        o.ext=True
        o.journal.append((at,kind))
        d,l=o.d,o.lane
        if kind=="RISK_CHECK":
            entry,target,sl=args
            if min(entry,target,sl)<=0 or d*(entry-sl)<=0 or d*(target-entry)<=0:
                o.flag("MISSING_INPUT:risk")
            elif d*(l.peak-target)<0:
                self.release(o,at,"WAVE1_ROOM_TOO_SMALL")
            else:
                o.stage="MATURITY_CHECK"
                o.entry=entry
        elif kind=="MATURITY_CHECK":
            level,atr=args
            if at-l.w2_t>480 and (o.entry-l.w2)/(l.peak-l.w2)<=1/3+1e-10:
                self.release(o,at,"W2_LATE_WEAK")
            else:
                o.h1=(level,atr)
                o.stage="H1_PREORDER"
        elif kind=="H1_PREORDER":
            level,atr=o.h1
            if level>0 and atr>0 and d*(l.peak-level)/atr>.25+1e-10 and d*(args[0]-level)<0:
                self.release(o,at,"W1_BEYOND_H1_INSIDE")
            else:
                o.stage="ORDER"
        elif kind=="ORDER":
            o.pending=o.ever=True
            o.stage="FILL"
        elif kind=="FILL":
            o.pending=False
            o.held=True
            o.stage="EXIT"
        elif kind=="REJECT":
            o.pending=False
            o.flag("STATE_UNKNOWN:rejected_after_send")
        elif kind=="EXIT":
            o.held=False
            self.release(o,at,"TRADE")
        else:
            o.flag("MISSING_INPUT:execution")

    def step(self,action):
        kind,data=action
        if kind=="bar":
            self.feed(data)
        elif kind=="seed":
            self.admit(*data)
        elif kind=="opaque":
            self.barrier(*data)
        elif kind=="external":
            self.external(*data)
        else:
            raise ValueError(kind)
