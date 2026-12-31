"""Frozen synthetic decimal tokens. No quote, broker, or risk log reader."""
from decimal import Decimal


def price(n,digits):
    return format(Decimal(n).scaleb(-digits),"f")


def geometry(side=1,base=300000,digits=2,step=1,width=2000,spread=61,shift=0):
    # Point counts, including signal-time spread and final refresh displacement.
    a,b=(base,base-spread) if side==1 else (base+spread,base)
    stop=base-side*width
    initial=spread if not shift else 20
    pad=initial+10+20
    w2=stop+side*(pad+(-pad)%step)
    quote=base-shift
    old=(quote,quote-initial) if side==1 else (quote+initial,quote)
    fields=dict(ask=a,bid=b,entry=base,sl=stop,w2=w2,ask0=old[0],bid0=old[1],tick=step,point=1)
    return dict(**{k:price(v,digits) for k,v in fields.items()},digits=digits,side=side,
                plan_id="s1",stop_id="s1",order_id="s1",ask_seq=2,bid_seq=2,entry_seq=2,
                frozen_seq=1,origin="decimal_grid",threshold="0.0305",scale="0.5",
                enabled=True,budget="30",min_distance=20,extra=10)


def inputs():
    rows=[]
    def add(label,kind,x,**changes):
        rows.append((label,kind,dict(x,**changes)))

    for side in (1,-1):
        s="buy" if side==1 else "sell"
        for digits,base in ((2,300000),(2,300012),(2,100000),(2,15000),
                            (3,156000),(5,120000),(4,300000),(0,300000),(8,100000000)):
            for k in (1,2,5):
                for diff in (-1,0,1):
                    add(f"{s}_{digits}_{base}_x{k}_{diff}","grid",
                        geometry(side,base,digits,1,2000*k,61*k+diff))
        for step in (4,5,10):
            for diff in (-step,-1,0,1,step):
                add(f"{s}_tick{step}_{diff}","grid" if diff%step==0 else "unknown",
                    geometry(side,300000,2,step,2000*step,61*step+diff))
        for shift in (-2,2):
            add(f"{s}_refresh_{shift}","grid",geometry(side,shift=shift))
        for spread in (0,8,100,350):
            add(f"{s}_ordinary_{spread}","grid",geometry(side,spread=spread))
        x=geometry(side)
        add(s+"_scale_one","grid",geometry(side,spread=62),scale="1")
        add(s+"_off","off",x,enabled=False)
        add(s+"_off_other","off",x,enabled=False,threshold="0.04",scale="NaN")
        add(s+"_other","unknown",x,threshold="0.04")
        add(s+"_near_other","unknown",x,threshold="0.0305000000000000001")
        add(s+"_wrong_sl","unknown",x,sl=price(300000+side*2000,2))
        add(s+"_zero","unknown",x,sl=x["entry"])
    x=geometry()
    for name,patch in (
        ("price_off_grid",dict(bid="2999.39001")),
        ("tiny_off_grid",dict(bid="2999.39000000000001")),
        ("sl_off_grid",dict(sl="2980.001")),("sl_not_plan",dict(sl="2980.01")),
        ("wrong_source",dict(origin="unverified_float")),("stale_id",dict(stop_id="s2")),
        ("ask_lag",dict(ask_seq=1)),("entry_lag",dict(entry_seq=1)),
        ("future_sl",dict(frozen_seq=3)),("mismatched_entry",dict(entry="2999.99")),
        ("negative_spread",dict(bid="3000.01")),("zero_bid",dict(bid="0")),
        ("bad_tick",dict(tick="0.015")),("zero_tick",dict(tick="0")),
        ("zero_point",dict(point="0")),("bad_digits",dict(digits=9)),
        ("wrong_point",dict(point="0.001")),("nan",dict(ask="NaN")),
        ("inf",dict(sl="Infinity")),("overflow_token",dict(entry="1e500")),
        ("bad_side",dict(side=0)),("bad_scale",dict(scale="1.1")),
        ("nan_scale",dict(scale="NaN")),("budget_nan",dict(budget="NaN")),
        ("budget_zero",dict(budget="0")),("budget_inf",dict(budget="Infinity")),
        ("threshold_nan",dict(threshold="NaN")),("zero_scale",dict(scale="0"))):
        add(name,"unknown",x,**patch)
    add("unsafe_integer","unknown",geometry(base=10000000000000000,digits=0))
    add("product_overflow","unknown",geometry(base=8000000000000000,digits=0,
        width=6000000000000000,spread=5000000000000000))
    return rows


# id, budget USD, one-lot loss USD, min, step, max. No volume correction.
SIZES=[
    ("illustration","30","2000","0.01","0.01","100"),
    ("halved","15","2000","0.01","0.01","100"),
    ("at_min","20","2000","0.01","0.01","100"),
    ("below_min","19.99","2000","0.01","0.01","100"),
    ("above_min","20.01","2000","0.01","0.01","100"),
    ("cap","500","100","0.01","0.01","2"),
    ("step","49.99","100","0.01","0.01","100"),
    ("coarse","100","300","0.1","0.1","100"),
    ("quarter","79","100","0.25","0.25","2"),
    ("fine","49.99","100","0.001","0.001","100"),
    ("floor_epsilon","0.9999999995","100","0.01","0.01","100"),
    ("floor_control","0.999999998","100","0.01","0.01","100"),
    ("off_budget","49.687154321","100","0.01","0.01","100")]
