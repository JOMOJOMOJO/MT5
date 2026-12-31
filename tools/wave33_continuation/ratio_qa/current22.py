"""Binary64 transcription. No MQL compiler, feed, broker, account or order calls."""
from math import ceil, floor, isfinite, nan
from typing import NamedTuple
from fixtures22 import inputs
from scope22 import QA, ROOT, MQL, manifest


def guard():
    if manifest()!=(QA/"inputs.sha256").read_text():
        raise ValueError("source or vector drift")
    def ordered(path,*tokens):
        body=path.read_text(encoding="utf-8-sig")
        i=0
        for token in tokens:
            i=body.index(token,i)+len(token)
    ordered(ROOT/"mql/Experts/Wave33Current.mq5",
            "MathCeil(v-1e-9):MathFloor(v+1e-9)", "(tick.ask-tick.bid)/_Point",
            "(s.spread_points+InpSLExtraPoints)*_Point+minDist",
            "PriceRound(s.wave2_extreme_price-s.direction*pad,-s.direction)",
            "PrepareDayPartial(n);","RefreshFixedEntry(n,s,reason)",
            "OrderCalcProfit(type,_Symbol,1.0,s.entry_price,s.sl_price,loss)",
            "s.direction,s.entry_price,g_records[n].initial_sl_price,_Point,s.spread_points,baseBudget",
            "W33RelativeCostRiskVolume(budget,-loss,minLot,step,maxLot")
    ordered(MQL/"DayTradePartialExecution.mqh","initial_sl_price=g_records[i].setup.sl_price;")
    ordered(MQL/"CurrentCapExecution.mqh","bool RefreshFixedEntry(",
            "s.entry_price=s.direction>0?tick.ask:tick.bid;s.sl_price=g_records[i].initial_sl_price;",
            "s.spread_points=(tick.ask-tick.bid)/_Point;")
    ordered(MQL/"RelativeCostRisk.mqh","direction*(entry-original_sl)/point",
            "spread_points/r.risk_points","bool above=r.ratio>threshold;",
            "r.scale=above?multiplier:1.0;","r.effective_budget=base_budget*r.scale;",
            "raw=budget/one_lot_loss;capped=MathMin(raw,maximum);",
            "NormalizeDouble(MathFloor(capped/step+1e-9)*step,8)","volume<minimum")


class Result(NamedTuple):
    ratio: float | None
    above: bool | None
    applied: bool
    budget: float


def plan(enabled,d,entry,sl,point,spread,budget,threshold,scale):
    if not isfinite(budget) or budget<=0:
        return None
    ratio=None
    if d in (-1,1) and all(isfinite(v) and v>0 for v in (entry,sl,point)) and isfinite(spread) and spread>=0:
        risk=d*(entry-sl)/point
        if isfinite(risk) and risk>0 and isfinite(spread/risk):
            ratio=spread/risk
    if not enabled:
        return Result(ratio,None,False,budget)
    if ratio is None or not (0<threshold<1 and 0<scale<=1):
        return None
    above=ratio>threshold
    effective=budget*(scale if above else 1.0)
    if not 0<effective<=budget:
        return None
    return Result(ratio,above,above and scale<1,effective)


def refresh(x):
    # Only geometries known to be on-grid enter this comparison.
    d=x["side"]
    p,tick,ask0,bid0,w2,a,b=map(float,(x[k] for k in ("point","tick","ask0","bid0","w2","ask","bid")))
    pad=((ask0-bid0)/p+x["extra"])*p+x["min_distance"]*p
    v=(w2-d*pad)/tick
    fixed=round((ceil(v-1e-9) if -d>0 else floor(v+1e-9))*tick,x["digits"])
    entry=a if d>0 else b
    return fixed,plan(x["enabled"],d,entry,fixed,p,(a-b)/p,float(x["budget"]),
                      float(x["threshold"]),float(x["scale"]))


def volume(budget,loss,minimum,step,maximum):
    if not all(isfinite(v) and v>0 for v in (budget,loss,minimum,step,maximum)) or maximum<minimum:
        return None
    raw=budget/loss
    capped=min(raw,maximum)
    if not isfinite(raw) or not isfinite(capped):
        return None
    v=round(floor(capped/step+1e-9)*step,8)
    return (raw,capped,v,v>=minimum and v>0)


def regression():
    # Mirror 48 assertions in RelativeCostRiskTests.mqh, including the unused
    # invalid inputs for OFF. No native tests are invoked.
    checks=[]
    for d in (-1,1):
        def probe(spread,scale=.5):
            return plan(True,d,100.,100.-d*10,.001,spread,50.,.0305,scale)
        off=plan(False,d,100.,100.-d*10,.001,400.,49.687154321,.0305,.5)
        checks.extend([not off.applied and off.budget==49.687154321,
                       off.ratio==.04 and d*(100.-(100.-d*10))/.001==10000,
                       not probe(304).applied and probe(304).budget==50,
                       not probe(305).applied and probe(305).budget==50 and probe(305).ratio==.0305,
                       probe(306).applied and probe(306).budget==25,
                       probe(0).ratio==0 and not probe(0).applied,
                       not probe(306,1).applied and probe(306,1).budget==50])
    for i,v in [(0,0),(1,0),(2,110),(2,100),(3,0),(4,-1),(5,0),(6,0),(6,1),(7,0),(7,1.1),(2,0),
                (4,nan),(5,nan),(6,nan),(7,nan)]:
        a=[1,100.,90.,.01,7.,50.,.0305,.5]
        a[i]=v
        checks.append(plan(True,*a) is None)
    checks.append(plan(False,0,0,0,0,nan,49.687154321,nan,nan).budget==49.687154321)
    for budget,loss,maximum,want in [(50,100,100,.5),(25,100,100,.25),(49.99,100,100,.49),
                                      (25,10000,100,0),(500,100,2,2),(1.5,100,100,.01)]:
        raw,cap,v,ok=volume(budget,loss,.01,.01,maximum)
        checks.append(raw==budget/loss and cap==min(raw,maximum) and v==want and ok==(want>0))
    for i,v in [(0,0),(1,0),(2,0),(3,0),(4,.001),(1,nan)]:
        a=[50.,100.,.01,.01,100.]
        a[i]=v
        checks.append(volume(*a) is None)
    for budget,want in zip((1.5,25.,49.99,50.,500.),(.01,.25,.49,.50,2.)):
        checks.append(volume(budget,100,.01,.01,2)[2:]==(want,True))
    return len(checks),[i+1 for i,ok in enumerate(checks) if not ok]


if __name__=="__main__":
    guard()
    print(regression())
    for name,kind,x in inputs():
        if name in ("buy_2_300000_x1_0","sell_2_300000_x1_0"):
            print(name,refresh(x))
