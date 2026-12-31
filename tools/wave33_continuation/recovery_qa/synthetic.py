"""Finite synthetic market and R12 observation boundary. No trading adapters."""
import json
import sys
from dataclasses import dataclass

from scope20 import HERE, QA, manifest

sys.path.insert(0, str(HERE.parent / "confirmed_qa"))
from phases import Dual, BLOCK
from slots import Seed, Owner
from engine import Lane, Pivot, Line, SIMPLE
from tape import Start, Bar

T = 36000
TF = (3600, 900, 300, 60)
BASE = tuple((T-120)//f*f for f in TF)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


@dataclass(frozen=True)
class Reply:
    current: int
    negative: bool
    rows: tuple  # (open time, high, low, close)
    empty_proof: tuple = ()


@dataclass(frozen=True)
class Tick:
    at: int
    replies: tuple
    restart: str


def reply(f, start, now, cross, d, fault):
    current = now//f*f
    bars = []
    for t in range(start, current+1, f):
        if t == current:
            bars.append((t, -99999, -99999, -99999))
            continue
        # Synthetic buy in integer units. Mirror all prices for the sell series.
        c = 109 if t+f >= T+cross else 107
        h, low = max(c,107), 106
        bars.append((t,h,low,c) if d == 1 else (t,210-low,210-h,210-c))
    proof = ()
    if fault == "noopen":
        current = 0
    elif fault == "stale":
        current -= f
    elif fault in ("empty","neg"):
        bars = []
    elif fault == "tail":
        bars = bars[1:]
    elif fault == "reverse":
        bars.reverse()
    elif fault == "dup":
        bars.insert(0,bars[0])
    elif fault in ("conflict","revised"):
        changed = (bars[0][0],bars[0][1]+1,*bars[0][2:])
        if fault == "conflict":
            bars.append(changed)
        else:
            bars[0] = changed
    elif fault in ("gap","closed"):
        bars = [b for b in bars if b[0] != T-120]
        if fault == "closed":
            proof = (T-120,)
    else:
        require(not fault, "unknown fault")
    return Reply(current, fault == "neg", tuple(bars), proof)


def fixtures():
    require(manifest() == (QA/"inputs.sha256").read_text(), "plan/source drift")
    scenarios = json.loads((HERE/"fixtures.json").read_text())
    require(len({s[0] for s in scenarios}) == len(scenarios) == 26, "fixture set")
    for name, age, cross, expected, schedule in scenarios:
        for d in (1,-1):
            ticks = []
            for offset, flags in schedule:
                faults = dict(s.split(":") for s in flags.split() if ":" in s)
                restart = next((x for x in flags.split() if ":" not in x), "")
                t = T+offset
                replies = tuple(reply(f,b,t,cross,d,faults.get(str(f),"")) for f,b in zip(TF,BASE))
                ticks.append(Tick(t, replies, restart))
            yield name, d, age, expected, tuple(ticks)


def owner(d, age):
    # Condition on a valid pre-existing reaction line, no setup discovery.
    start = T-(age+1)*300
    side = lambda p: p if d == 1 else 210-p
    seed = Seed(str(d), Start(d,start-900,side(100),start,start+300), start)
    o = Owner(seed)
    anchor = Bar(300,start,start+300,side(107),110,100,side(108))
    l = Lane(seed.start,{60:[],300:[]},anchor)
    o.lane, o.events, o.opened = l,l.events,0
    l.now, l.known, l.peak_t, l.from_t = T-120,start+900,start,start+300
    l.elapsed, l.peak, l.w2 = age,side(110),side(105)
    l.f38,l.f61 = side(106.18),side(103.82)
    l.w2_t = l.touch = T-900
    l.locked = True
    l.lower = [Bar(60,T-180,T-120,side(107),max(side(106),side(107)),
                   min(side(106),side(107)),side(107))]
    a = Pivot(T-900,T-720,-d,l.w2)
    b = Pivot(T-480,T-300,d,side(108))
    l.raw = [a,b]
    l.line = Line(SIMPLE,b.at,(a,b),a,b.price,b.t)
    return o


def decisions(d, age, pair, trace):
    """Consume a committed prefix. Stop at the first structural gate, before R12 external()."""
    dual = Dual()
    for side in ((d,-d) if pair else (d,)):
        o = owner(side,age)
        dual.results[o.s.key] = dual.slots[side] = o
    snapshots = []
    for now,f,t,h,low,c in trace:
        require(t+f <= now and low > 0, "forming input")
        if f not in (60,300):
            continue
        dual.consume(("bar", Bar(f,t,now,c,h,low,c)))
        snapshots.append(repr([(k,o.stage,o.why,o.lane.__dict__) for k,o in dual.results.items()]))
        if dual.gates:
            decision = dual.gates[str(d)][1]
            return ("pair" if decision == BLOCK else "signal",t+f,now),snapshots
        if not dual.slots:
            return (dual.results[str(d)].why,t+f,now),snapshots
    return ("none",0,0),snapshots
