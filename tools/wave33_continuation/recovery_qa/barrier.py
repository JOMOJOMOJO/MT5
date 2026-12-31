"""Pure synthetic recovery policy. No clock, network, execution or persistence APIs."""
from dataclasses import dataclass, replace
from typing import NamedTuple

from synthetic import BASE, TF


class Accepted(NamedTuple):
    processed: int
    tf: int
    start: int
    high: int
    low: int
    close: int
    fetched: int
    recovery: bool

    def projection(self):
        return self[:6]


@dataclass(frozen=True)
class State:
    committed: tuple = BASE  # start of first uncommitted slot by timeframe
    attempted: tuple = BASE  # latest observed source open, may be zero or stale
    pending: tuple = ()      # keyed by (tf, start), first payload and receipt
    trace: tuple = ()
    gaps: tuple = ()
    notices: tuple = ()
    halt: str = ""
    waiting: bool = False
    exit_checks: tuple = ()


def hold(state, at, reason, permanent=False):
    return replace(state, notices=state.notices+((at,reason),), waiting=True,
                   halt=reason if permanent else "")


def advance(prev, tick):
    # Model a separate clock for ordinary position maintenance, never a trade action.
    now = tick.at
    s = replace(prev,exit_checks=prev.exit_checks+(now,))
    if s.halt:
        return s
    if tick.restart == "lost":
        return hold(s,now,"CHECKPOINT_REQUIRED",True)
    wanted = tuple(now//f*f for f in TF)
    source = tuple(r.current for r in tick.replies)
    s = replace(s,attempted=source)
    pending = dict(s.pending)
    rows, gaps, failures = [], [], []
    for f,left,right,r in zip(TF,s.committed,wanted,tick.replies,strict=True):
        if r.current != right or right < left:
            failures.append(f"{f}:OPEN")
            continue
        if left == right:
            continue
        if r.negative:
            failures.append(f"{f}:NEG")
            continue
        received = set()
        for start,h,low,c in r.rows:
            if not left <= start < right:
                continue
            key = f,start
            if start%f or not (0 < low <= c <= h):
                return hold(s,now,"INVALID_BAR",True)
            if pending.setdefault(key,((h,low,c),now))[0] != (h,low,c):
                return hold(s,now,"REVISION",True)
            received.add(start)
        for start in range(left,right,f):
            key = f,start
            if start in r.empty_proof:
                if key in pending:
                    return hold(s,now,"DISPUTED_GAP",True)
                gaps.append((f,start,now))
            elif start not in received:
                failures.append(f"{f}:MISSING")
            else:
                prices,first = pending[key]
                rows.append(Accepted(now,f,start,*prices,first,s.waiting))
    if failures:
        return hold(replace(s,pending=tuple(sorted(pending.items()))),now,",".join(failures))
    # Atomic batch. Receipt alone never authorizes a partial commit.
    rows.sort(key=lambda b:(b.start+b.tf,-b.tf))
    return replace(s,committed=wanted,pending=(),waiting=False,
                   trace=s.trace+tuple(rows),gaps=s.gaps+tuple(gaps))


def classify(state, decision):
    kind,end,processed = decision
    if kind=="signal":
        bar = next(x for x in state.trace if x.tf==60 and x.start+60==end)
        return "live" if not bar.recovery and end==processed//60*60 else "history"
    if kind=="none":
        return "block" if state.waiting else "none"
    return "timeout" if kind.startswith("TIMEOUT") else kind
