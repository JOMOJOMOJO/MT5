"""Observer around an unchanged Lane. No reference, execution or cohort labels."""
from scope15 import check
from engine import Lane,pick_line,SIMPLE,FOUR


def pt(v):
    return round(float(v)*100)


def ratio(d,p,w,e,pad):
    if None in (p,w,e) or min(p,w,e)<=0:
        return "unknown"
    gain=d*(p-e)
    risk=d*(e-w)+pad
    return ("invalid_risk" if risk<=0 else "no_reward" if gain<=0 else
            "ge" if gain>=risk else "lt")


def crossing(d,line,prev,close):
    return d*(prev-line)<=0<d*(close-line)


def choices(l):
    if not l.known or not l.w2_t:
        return {}
    four,simple,_,_=pick_line([p for p in l.raw if p.t>=l.from_t],l.d,l.w2,l.known)
    return {a.mode:a for a in (four,simple) if a and a.extreme.t>=l.from_t
            and abs(a.extreme.price-l.w2)<=0.005}


def levels(l,b,line,chosen,prev):
    # Called on the pre-append line, with W2 and touch as of this close.
    d=l.d
    v=pt(line.level)
    valid=abs(line.extreme.price-l.w2)<=0.005 and line.extreme.t>=l.from_t
    known=max(l.known,line.at)
    code=("cancelled" if not valid else "not_known" if known>b.t else
          "not_selected" if chosen>b.t else "no_fib" if not l.touch else "usable")
    cross=crossing(d,v,prev,pt(b.c))
    return dict(m="simple" if line.mode==SIMPLE else "four",key=line.key,
                l=v,known=known,chosen=chosen,why=code,cross=cross,above=d*(prev-v)>0,
                pure=ratio(d,pt(l.peak),pt(l.w2),v+d,0),pad=ratio(d,pt(l.peak),pt(l.w2),v+d,30))


def signature(a):
    return (a.mode,a.key,pt(a.level),a.at,a.extreme.t) if a else None


class Trace:
    def __init__(self,start,bar,hist):
        self.l=Lane(start,{tf:h[-4:] for tf,h in hist.items()},bar)
        self.last={300:bar.t,60:hist[60][-1].t}
        self.gaps=self.delays=0
        self.chosen=0
        self.formed={}
        self.steps=[]
        self.end=bar.order()

    def step(self,b):
        l=self.l
        if l.done:
            return
        self.gaps+=int(b.t>self.last[b.tf]+b.tf)
        self.delays+=int(b.at>b.t+b.tf)
        self.last[b.tf]=b.t
        self.end=b.order()
        n=len(l.events)
        before=l.line
        known=l.known
        prev=pt(l.lower[-1].c)
        forms=self.formed
        l.feed(b)
        events=l.events[n:]
        active=b.tf==60 and known and b.t>=l.from_t
        if not (active or events):
            return
        item=dict(b=b.t,t=b.at,tf=b.tf,rev=l.rev,peak=pt(l.peak),pk=l.known,
                  w=pt(l.w2),wt=l.w2_t,fib=l.touch,prev=prev,c=pt(b.c),idx=n,count=len(events))
        if active:
            item["close"]=ratio(l.d,item["peak"],item["w"],pt(b.c),30)
            item["close0"]=ratio(l.d,item["peak"],item["w"],pt(b.c),0)
            if before:
                item["cur"]=levels(l,b,before,self.chosen,prev)
                for mode,(a,t) in forms.items():
                    if mode!=before.mode:
                        item["alt"]=levels(l,b,a,t,prev)
            if l.done and l.events[-1][1]=="SIGNAL":
                check(item["cur"]["why"] in ("usable","not_selected") and item["cur"]["cross"],"trigger")
        if not l.done and (b.tf==60 or known!=l.known):
            candidates=choices(l)
            self.formed={m:(v,forms[m][1] if m in forms and signature(forms[m][0])==signature(v) else b.at)
                         for m,v in candidates.items()}
            if signature(before)!=signature(l.line) or any(e[1]=="LOWER_STRUCTURE_CONFIRMED" for e in events):
                self.chosen=b.at if l.line else 0
            if l.line:
                check(l.line.mode in candidates and signature(candidates.get(FOUR) or candidates.get(SIMPLE))==
                      signature(l.line),"priority projection")
            # Store only changes, including switching back to an already known pair.
            if forms!=self.formed or any(e[1]=="LOWER_STRUCTURE_CONFIRMED" for e in events):
                item["forms"]=[]
                for m,(a,first) in self.formed.items():
                    price=pt(a.level)
                    anchor=next(p for p in a.pivots if p.side==l.d and pt(p.price)==price)
                    last_cross=any(l.d*(pt(q.c)-price)>0 for q in l.lower
                                   if anchor.t<=q.t and q.at<=a.at)
                    item["forms"].append(dict(m="simple" if m==SIMPLE else "four",first=first,
                        at=a.at,anchor=anchor.t,pivot_known=anchor.at,level=price,prepassed=last_cross,
                        already=l.d*(pt(l.lower[-1].c)-price)>0,selected=signature(l.line)==signature(a),
                        pivots=[(p.t,p.at,p.side,pt(p.price)) for p in a.pivots]))
        self.steps.append(item)

    def pack(self,k):
        return dict(key=k,events=self.l.events,steps=self.steps,end=self.end,done=self.l.done,
                    gaps=self.gaps,delay=self.delays)
