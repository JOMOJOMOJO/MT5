"""Pure definitions. Prices are signed only after decimal conversion."""
from decimal import Decimal
from contract import check


def room(d,peak,w2,ref):
    if any(x is None for x in (peak,w2,ref)):
        return "missing",None,None
    p,w,e=[Decimal(str(x)) for x in (peak,w2,ref)]
    if d not in (-1,1) or not all(x.is_finite() and x>0 for x in (p,w,e)):
        return "missing",None,None
    reward=d*(p-e)
    risk=d*(e-w)
    label=("distance_nonpositive" if risk<=0 else "reward_nonpositive" if reward<=0 else
           "ge1" if reward>=risk else "lt1")
    return label,reward,risk


def linked(old_t,old_price,known,new_t,new_price,now,submitted=False):
    return (not submitted and 0<old_t==new_t<=known<=now and
            abs(Decimal(str(old_price))-Decimal(str(new_price)))<=Decimal("0.005"))


def stage(o):
    if o is None:
        return "free"
    if o.held:
        return "held"
    if o.pending:
        return "pending"
    return "watch"


def ownership(o,key):
    return stage(o) if o is not None and o.s.key==key else "released"


def stable(a,b):
    return a if a==b else "ORDER_AMBIGUOUS"


def clusters(intervals,owners=None):
    # receipt ordering is (received second, scheduled end, negative period)
    rep={k:k for k in intervals}
    overlap={k:set() for k in intervals}
    for i,(k,(start,end)) in enumerate(intervals.items()):
        check(start<=end,"negative interval")
        for j,(other,(a,b)) in enumerate(intervals.items()):
            if j>=i:
                break
            shared=max(a,start)<=min(b,end)
            if shared:
                overlap[k].add(other)
                overlap[other].add(k)
            if shared or (owners and owners[k]==owners[other]):
                old,new=rep[other],rep[k]
                if old!=new:
                    for key in rep:
                        if rep[key]==old:
                            rep[key]=new
    return rep,overlap
