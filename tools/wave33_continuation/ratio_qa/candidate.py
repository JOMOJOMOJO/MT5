"""Narrow 61/2000 comparison on proven decimal grids. No quote or trading access."""
from decimal import Decimal
from math import isfinite
import re
from typing import NamedTuple

MAX_POINTS=(1<<53)-1
MAX_SIGNED=(1<<63)-1


class Verdict(NamedTuple):
    status: str
    above: bool | None = None
    applied: bool | None = None
    budget: float | None = None


def units(token,digits):
    # Never turn an arbitrary floating price into a valid tick by rounding.
    if not isinstance(token,str) or not re.fullmatch(r"[0-9]{1,18}(?:\.[0-9]{1,32})?",token):
        raise ValueError("token")
    integer,_,tail=token.partition(".")
    if tail[digits:].strip("0"):
        raise ValueError("off_point")
    n=int(integer+tail[:digits].ljust(digits,"0"))
    if not 0<n<=MAX_POINTS:
        raise ValueError("point_range")
    factor=10**digits
    if not (float(token)==n/factor and (n-1)/factor<n/factor<(n+1)/factor):
        raise ValueError("ambiguous_float")
    return n


def evaluate(row):
    budget=float(row["budget"])
    if not isfinite(budget) or budget<=0:
        return Verdict("budget")
    if row["enabled"] is False:
        return Verdict("off",None,False,budget)
    if row["enabled"] is not True or row["side"] not in (-1,1):
        return Verdict("direction")
    if row["origin"]!="decimal_grid" or not row["plan_id"] or not (
            row["plan_id"]==row["stop_id"]==row["order_id"] and
            0<row["frozen_seq"]<row["entry_seq"]==row["ask_seq"]==row["bid_seq"]):
        return Verdict("provenance")
    if not re.fullmatch(r"0\.03050*",row["threshold"]):
        return Verdict("other_threshold")
    scale=Decimal(row["scale"])
    if not scale.is_finite() or not 0<scale<=1 or not 0<float(scale)<=1:
        return Verdict("scale")
    digits=row["digits"]
    if type(digits) is not int or not 0<=digits<=8:
        return Verdict("digits")
    try:
        point,tick,a0,b0,w2,a,b,e,s=(units(row[k],digits) for k in
            ("point","tick","ask0","bid0","w2","ask","bid","entry","sl"))
    except ValueError as err:
        return Verdict(str(err))
    if point!=1 or any(v%tick for v in (a0,b0,w2,a,b,e,s)):
        return Verdict("off_tick")
    d=row["side"]
    if a<b or a0<b0 or e!=(a if d==1 else b):
        return Verdict("quote")
    extra,dist=row["extra"],row["min_distance"]
    if any(type(v) is not int or v<0 for v in (extra,dist)):
        return Verdict("pad")
    pad=a0-b0+extra+dist
    if pad>MAX_SIGNED-w2:
        return Verdict("pad_range")
    # Verify the earlier frozen stop. Use the FINAL entry, not the signal entry.
    raw=w2-d*pad
    if raw<=0 or (raw//tick if d>0 else -(-raw//tick))*tick!=s:
        return Verdict("not_frozen")
    risk=d*(e-s)
    spread=a-b
    if risk<=0 or risk<=spread or risk-spread<dist:
        return Verdict("risk")
    if spread>MAX_SIGNED//2000 or risk>MAX_SIGNED//61:
        return Verdict("product_range")
    above=2000*spread>61*risk
    effective=budget*(float(scale) if above else 1.0)
    if not 0<effective<=budget:
        return Verdict("effective")
    return Verdict("grid",above,above and scale<1,effective)
