"""Causal M1 observations. Reporting an anchor retrospectively never supplies a signal."""
from collections import Counter
from scope16 import check
from trace15 import Trace, pt, signature


def state(h,x,b):
    if h is None or x is None:
        return "missing"
    if x+b<=0:
        return "risk"
    if h<=x:
        return "reward"
    return "ge" if 2*x+b<=h else "lt"


def observe(h,s,g,bars,pad,ambiguous=False):
    # tuples (receipt second, M1 start second, signed distance). Only strict pre-G can qualify.
    rows=[(at,t,state(h,x,pad)) for at,t,x in bars if s<=at<=g]
    starts=[v for at,t,v in rows if at==s]
    first=starts[0] if len(starts)==1 else "multiple" if starts else "missing"
    interior=[(at,v) for at,t,v in rows if s<at<g]
    at_g=any(at==g and v=="lt" for at,t,v in rows)
    times=Counter(at for at,t,v in rows)
    # A gap between available receipts, or a missing M1 slot before G.
    gap=any(y[1]-x[1]>60 for x,y in zip(rows,rows[1:]))
    if s<g and (not rows or rows[-1][1]+120<g):
        gap=True
    flags={k:int(any(v==k for _,_,v in rows)) for k in ("risk","reward","missing")}
    flags.update(gap=int(gap),tie=int(at_g),multi=int(any(v>1 for v in times.values())),
                 ambiguous=int(ambiguous))
    pairs=[(t,v) for t,v in interior if v in ("ge","lt")]
    first_loss=next((t for t,v in pairs if v=="lt"),0)
    regained=next((t for t,v in pairs if first_loss and t>first_loss and v=="ge"),0)
    again=next((t for t,v in pairs if regained and t>regained and v=="lt"),0)
    possible=bool(first_loss or at_g or gap or flags["missing"])
    if not s or not g or g<s:
        status="unknown_clock"
    elif first=="lt":
        status="left"
    elif first in ("risk","reward"):
        status="invalid_start"
    elif s==g:
        status="no_interval"
    elif first!="ge":
        status="unknown_start" if possible else "no_possible_loss"
    elif ambiguous:
        status="unknown_selection" if possible else "no_possible_loss"
    elif first_loss:
        status="hit"
    elif at_g:
        status="unknown_order"
    elif gap or flags["missing"]:
        status="unknown_gap"
    else:
        status="not_lost"
    return dict(status=status,start=first,loss=first_loss,recovery=regained,again=again,
                n=len(interior),**flags)


def wave_pivot(l):
    # Same first eligible equal-price extreme and ambiguity rejection as pick_line.
    if not l.known or not l.w2_t:
        return None
    raw=[p for p in l.raw if p.t>=l.from_t]
    both={p.t for i,p in enumerate(raw) if i and p.t==raw[i-1].t}
    return next((p for p in raw if p.side==-l.d and p.t not in both
                 and abs(p.price-l.w2)<=0.005),None)


class Stream:
    def __init__(self,*args):
        self.tr=Trace(*args)
        self.episodes=[]
        self.cur=None
        self.active=None
        self.fib=0
        self.receipts=[]
        self.stages=[]
        self.first=None
        self.signal=None

    def step(self,b):
        l=self.tr.l
        old=l.line
        old_chosen=self.tr.chosen
        ne=len(l.events)
        i=len(self.tr.steps)
        self.tr.step(b)
        events=l.events[ne:]
        now=b.at
        if b.tf==60:
            self.receipts.append((b.t,now,pt(b.c)))
        for at,event,rev,facts in events:
            if event=="WAVE1_EXTENSION_STARTED":
                self.fib=0
            if event=="FIB_TOUCH":
                self.fib=at
            if event.startswith("WAVE1") or event in ("WAVE2_EXTREME","FIB_TOUCH"):
                self.stages.append((at,event,rev,facts))
        if not l.known or not l.w2_t:
            self.cur=None
            return
        mark=(l.rev,l.peak_t,pt(l.peak),l.w2_t,pt(l.w2))
        if mark!=self.cur:
            self.cur=mark
            self.active=dict(mark=mark,A=l.known,B=now,C=self.fib,D=0,pivot=0,S=0,
                             H=l.d*(pt(l.peak)-pt(l.w2)),bars=[],choices=[])
            self.episodes.append(self.active)
        q=self.active
        check(bool(l.touch)==bool(self.fib),"fib")
        q["C"]=self.fib
        pivot=wave_pivot(l)
        if pivot and not q["D"]:
            q.update(D=pivot.at,pivot=pivot.t)
        if self.fib and pivot and not q["S"]:
            q["S"]=max(l.known,q["B"],pivot.at,self.fib)
            check(q["S"]==now,"backdating readiness")
        if b.tf==60:
            q["bars"].append((now,b.t,l.d*(pt(b.c)-pt(l.w2))))
        # Test against the pre-append selection, never a new pivot on this close.
        step=self.tr.steps[-1] if len(self.tr.steps)>i else {}
        cur=step.get("cur",{})
        if cur.get("why")=="usable" and self.first is None:
            check(old and cur["chosen"]==old_chosen and old_chosen<=b.t,"strict selection")
            anchor=next(p for p in old.pivots if p.side==l.d and pt(p.price)==pt(old.level))
            g=max(q["S"],cur["known"],old_chosen) if q["S"] else 0
            prior=any(t<g and sig!=signature(old) for t,sig in q["choices"])
            self.first=dict(j=len(self.episodes)-1,G=g,chosen=old_chosen,input_at=cur["known"],
                            F=anchor.at,E=anchor.t,mode=cur["m"],level=cur["l"],open=b.t,
                            usable=now,initial=cur["pad"],ambiguous=prior)
        if not l.done and l.line and q["S"]:
            pair=(max(q["S"],l.line.at,self.tr.chosen),signature(l.line))
            if not q["choices"] or pair!=q["choices"][-1]:
                q["choices"].append(pair)
        if l.done and l.events[-1][1]=="SIGNAL":
            self.signal=dict(j=len(self.episodes)-1,t=now,mode=cur["m"],line=cur["l"],
                             level_state=cur["pad"],close_state=step["close"],why=cur["why"])

    def export(self,key):
        l=self.tr.l
        r=dict(key=key,d=l.d,origin=pt(l.start.origin),first=self.first,signal=self.signal,
               episodes=self.episodes,receipts=self.receipts,stages=self.stages,end=self.tr.end,
               terminal=l.events[-1][1])
        if self.first:
            f=self.first
            q=self.episodes[f["j"]]
            check(f["G"]<=f["usable"] and f["F"]<=f["input_at"],"clock")
            for b in (30,0):
                r[str(b)]=observe(q["H"],q["S"],f["G"],q["bars"],b,f["ambiguous"])
        return r
