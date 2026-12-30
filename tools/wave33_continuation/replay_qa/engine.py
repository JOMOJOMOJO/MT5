"""Pure single-candidate replay for the fixed pivot-break configuration.

Constructor receives only a break snapshot and already visible bar history.
No I/O, selection labels, execution logic, interactions or future bar buffer.
"""
from typing import NamedTuple


class Pivot(NamedTuple):
    t: int
    at: int
    side: int
    price: float


class Line(NamedTuple):
    mode: str
    at: int
    pivots: tuple
    extreme: Pivot
    level: float
    key: int


SIMPLE = "SIMPLE_REACTION_BREAK"
FOUR = "NORMALIZED_COUNTERTREND"


def pivots(five, now):
    if len(five)!=5:
        return []
    mid=five[2]
    return [Pivot(mid.t,now,d,mid.edge(d)) for d in (1,-1)
            if all(d*(mid.edge(d)-b.edge(d))>0 for i,b in enumerate(five) if i!=2)]


def pick_line(raw, d, w2, peak_known):
    """Return preferred four pivots and first simple pair separately (L190-261)."""
    both={p.t for i,p in enumerate(raw) if i and raw[i-1].t==p.t}
    norm=[]
    extreme=simple=four=None
    for p in raw:
        if p.t in both:
            norm.clear()
            continue
        if norm and norm[-1].side==p.side:
            if p.side*(p.price-norm[-1].price)>0:
                norm[-1]=p
        else:
            norm.append(p)
        if extreme is None:
            if p.side==-d and abs(p.price-w2)<=0.005:
                extreme=p
        elif p.side==d and simple is None and p.t>extreme.t:
            simple=Line(SIMPLE,max(peak_known,p.at,extreme.at),(extreme,p),extreme,p.price,p.t)
    if len(norm)>=4:
        h1,h2,l1,l2=sorted(norm[-4:],key=lambda p:-p.side)
        if d*(h2.price-h1.price)<0 and d*(l2.price-l1.price)<0:
            four=Line(FOUR,max(peak_known,*(p.at for p in norm[-4:])),(h1,h2,l1,l2),
                      l2 if d>0 else h2,(h2 if d>0 else l2).price,max(l2.t,h2.t))
    return four,simple,bool(both),extreme is not None


class Lane:
    def __init__(self, start, history, first):
        if (first.tf,first.t,first.at)!=(300,start.bar,start.seen) or not start.origin_time<first.t:
            raise ValueError("bad initial break")
        self.start=start
        self.d=start.d
        self.upper=list(history[300])+[first]
        self.lower=list(history[60])
        self.raw=[]
        self.now=first.at
        self.elapsed=self.rev=0
        self.events=[]
        self.done=False
        self.reset_peak(first)
        self.emit("WAVE1_PROVISIONAL",*self.provisional)

    def reset_peak(self,b):
        self.provisional=(b.t,b.edge(self.d))
        self.peak=self.known=self.from_t=0
        self.peak_t=self.w2_t=self.w2=self.touch=self.rejected=0
        self.locked=self.deep=False
        self.line=None
        self.f38=self.f61=0

    def emit(self,kind,*facts):
        self.events.append((self.now,kind,self.rev,facts))

    def invalidate(self,why):
        if not self.done:
            self.emit("INVALIDATE",why)
            self.done=True

    def lock(self,b):
        if self.locked or b.t<self.from_t:
            return
        span=self.d*(self.peak-self.start.origin)
        if self.d*(b.edge(-self.d)-self.f38)<=span*1e-12:
            self.locked=True
            ambiguous=b.tf==300 and self.d*(b.edge(self.d)-self.peak)>0
            self.emit("WAVE1_EXTENSION_LOCKED",b.t,"AMBIGUOUS_EXTREME_AND_FIB_TOUCH"
                      if ambiguous else "MIN_FIB_RETRACEMENT_OBSERVED")

    def upper_retrace(self,b):
        if b.t<self.from_t:
            return
        self.lock(b)
        if self.d*(b.c-self.f61)<-abs(self.peak-self.start.origin)*1e-12:
            self.emit("FIB_CLOSE_TOO_DEEP",b.t,b.t+300,b.c)
            self.invalidate("FIB_CLOSE_TOO_DEEP")

    def on_upper(self,b):
        self.upper.append(b)
        confirmed=pivots(self.upper[-5:],self.now)
        self.elapsed+=1
        d=self.d
        if self.elapsed>=96:
            self.invalidate("TIMEOUT|NO_LOWER_REVERSAL" if self.known else "TIMEOUT")
            return
        if d*(b.edge(-d)-self.start.origin)<=0:
            self.invalidate("WAVE1_ORIGIN_BROKEN")
            return
        if self.known:
            self.upper_retrace(b)
            if (not self.done and not self.locked and not self.touch and b.t>=self.from_t
                    and d*(b.edge(d)-self.peak)>0):
                self.rev+=1
                self.reset_peak(b)
                self.emit("WAVE1_EXTENSION_STARTED",*self.provisional)
            return
        if d*(b.edge(d)-self.provisional[1])>0:
            self.provisional=(b.t,b.edge(d))
            self.emit("WAVE1_EXTENSION_TRACKING" if self.rev else "WAVE1_PROVISIONAL",*self.provisional)
        for p in confirmed:
            if p.side!=d or p.t<self.start.bar or d*(p.price-self.provisional[1])<0:
                continue
            span=d*(p.price-self.start.origin)
            if span<=0:
                continue
            self.peak,self.peak_t,self.known,self.from_t=p.price,p.t,self.now,p.t+300
            self.f38=p.price-d*span*0.382
            self.f61=p.price-d*span*0.618
            self.emit("WAVE1_EXTENDED_CONFIRMED" if self.rev else "WAVE1_PEAK_CONFIRMED",
                      p.t,p.price,self.known)
            # Historical classification at NOW, never historic trigger attempts.
            for prev in self.upper:
                if prev.t>=self.from_t:
                    self.upper_retrace(prev)
                    if self.done:
                        return
            for prev in self.lower:
                if prev.t>=self.from_t:
                    self.retrace(prev,False)
                    if self.done:
                        return
            self.structure()
            return

    def lose(self,why):
        if self.line:
            self.line=None
            self.emit("LOWER_STRUCTURE_LOST",why)

    def retrace(self,b,live):
        d=self.d
        prior=bool(self.touch and self.touch<b.t)
        price=b.edge(-d)
        if d*(price-self.start.origin)<=0:
            self.invalidate("WAVE1_ORIGIN_BROKEN")
            return
        self.lock(b)
        if not self.w2_t or d*(price-self.w2)<0:
            self.w2_t,self.w2=b.t,price
            self.emit("WAVE2_EXTREME",b.t,price,self.now)
        if not self.touch and b.l<=max(self.f38,self.f61) and b.h>=min(self.f38,self.f61):
            self.touch=b.t
            self.emit("FIB_TOUCH",b.t,self.now)
        if not self.deep and d*(self.peak-self.w2)/abs(self.peak-self.start.origin)>0.618:
            self.deep=True
            self.emit("FIB_TOO_DEEP",self.w2_t,self.w2)
        if live and self.line and abs(self.line.extreme.price-self.w2)>0.005:
            self.lose("WAVE2_EXTREME_CHANGED")
        progressed=prior and d*(b.c-self.peak)>0
        if progressed:
            self.emit("INITIAL_MOVE_PROGRESS",b.t,b.t+60,self.now,b.c)
        line=self.line
        if (live and line and self.touch and b.t>=max(line.at,self.known) and
                d*(self.lower[-1].c-line.level)<=0 and d*(b.c-line.level)>0):
            self.emit("PIVOT_TRIGGER",b.t+60,self.now,b.c)
            self.emit("SIGNAL",b.t,b.t+60,self.now,line.mode,line.level,line.at,
                      self.peak_t,self.peak,self.w2_t,self.w2)
            self.done=True
        elif progressed:
            self.invalidate("INITIAL_MOVE_MISSED")

    def structure(self):
        if not self.known or self.done:
            return
        raw=[p for p in self.raw if p.t>=self.from_t]
        four,simple,both,has_extreme=pick_line(raw,self.d,self.w2,self.known)
        if four and abs(four.extreme.price-self.w2)>0.005:
            if not (self.line and self.line.mode==SIMPLE and abs(self.line.extreme.price-self.w2)<=0.005):
                self.lose("LOWER_COUNTERTREND_OUTSIDE_WAVE2")
            if self.rejected!=four.key:
                self.rejected=four.key
                self.emit("LOWER_STRUCTURE_REJECTED",*(p.t for p in four.pivots))
            four=None
        line=four or simple
        if not line:
            self.lose("AMBIGUOUS_PIVOT_ORDER" if both else
                      "WAITING_REACTION_PIVOT" if has_extreme else "WAITING_WAVE2_PIVOT")
            return
        if self.line and (self.line.mode,self.line.key)==(line.mode,line.key):
            return
        self.line=line
        self.emit("LOWER_STRUCTURE_CONFIRMED",line.mode,line.at,line.level,
                  *(p.t for p in line.pivots),*(p.price for p in line.pivots))

    def feed(self,b):
        if self.done:
            return
        if b.at<self.now or b.at<b.t+b.tf:
            raise ValueError("invalid clock")
        self.now=b.at
        if b.tf==300:
            self.on_upper(b)
        elif b.tf==60:
            if self.known and b.t>=self.from_t:
                self.retrace(b,True)
            if not self.done:
                self.lower.append(b)
                self.raw.extend(pivots(self.lower[-5:],self.now))
                self.structure()
        else:
            raise ValueError("unsupported timeframe")
