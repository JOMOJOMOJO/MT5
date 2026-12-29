"""Portable table consistency check. No pandas, terminal files or MT5 needed."""
import csv
from collections import Counter
import json
from itertools import product

from model import CUTS, OUT, digest


def read(name):
    with (OUT/(name+".csv")).open(encoding="utf-8",newline="") as fp:
        return list(csv.DictReader(fp))


cases=read("cases")
assert len(cases)==len({x["setup"] for x in cases})==1846
assert Counter(x["kind"] for x in cases)==dict(filled=524,room=878,A=171,H1=47,expired=226)
assert Counter(x["kind"] for x in cases if int(x["lag_s"])>0)==dict(filled=5,room=12,A=1,expired=3)
for x in cases:
    assert x["origin"]<=x["peak_seen"]<=x["w2_seen"]<=x["accepted"]
    assert x["scheduled"]<=x["accepted"]
    assert bool(x["order_row"])==(x["kind"]=="filled")
    if x["order_row"]:
        assert int(x["order_row"])>int(x["decision_row"])
invalid={x["setup"] for x in cases if int(x["checks_failed"])}
assert len(invalid)==2 and all(x["kind"]=="A" for x in cases if x["setup"] in invalid)
assert invalid=={x["setup"] for x in read("exceptions")}=={x["setup"] for x in read("switches")}
for x in read("switches"):
    assert x["prior_at"]<=x["bar"]<x["selected"]<x["signal"]
    assert x["prior_price"]==x["price"] and x["inputs_known"]<=x["bar"]
    assert (x["prior_method"],x["method"])==("NORMALIZED_COUNTERTREND","SIMPLE_REACTION_BREAK")
assert sum(int(x["flags"]) for x in read("rules"))==2
assert sum(int(x["n"]) for x in read("unconfirmed"))==19
clocks={(x["scope"],x["clock"]):int(x["n"]) for x in read("clocks")}
assert clocks["all","same_second"]==211626 and clocks["all","upper_only"]==760
assert sum(n for (group,k),n in clocks.items() if group!="all" and k=="same_second")==329
assert {x["event"]:x["count"] for x in read("events")}["SIGNAL"]=="1620"
prefix=read("prefix")
assert len(prefix)==24 and {(int(x["cut"]),x["side"],x["path"]) for x in prefix}==set(
    product(CUTS,("L","S"),("reaction","extension")))
for x in prefix:
    assert digest(json.loads(x["events"]))==x["stop"]==x["normal"]==x["shock"]!=x["negative"]
stream=read("dispatch")
assert len(stream)==32
rows={(x["case"],x["fault"]):x for x in stream}
assert len(rows)==32
assert {k for (g,k),x in rows.items() if g=="timeout" and int(x["handle"])}=={
    "no_open","m5_fail","m5_zero","m5_recent","batch_m5_recent"}
assert rows["opposite","ok"]["handle"]==rows["new_low","ok"]["signal"]=="0"
assert rows["open","m1_fail"]["handle"]=="301" and rows["open","m1_zero"]["handle"]=="360"
print("OK: 1846 decisions, 2 selection-time flags, 24 prefixes, 32 delivery scenarios")
