"""Conditional ABC trace over synthetic M1 only. No execution or external input."""
import importlib.util

from scope26 import REPLAY
from series import BASE, Bar, Seed

spec = importlib.util.spec_from_file_location("fixed_lane26", REPLAY)
fixed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixed)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def index(t):
    return (t-BASE)//300


def stream(source):
    group = []
    for b in source:
        require(b.at == b.t+60 and b.l <= min(b.o, b.c) <= max(b.o, b.c) <= b.h, "minute")
        group.append(b)
        if len(group) == 5:
            require(group[0].t+300 == b.at, "gap")
            yield Bar(300, group[0].t, b.at, group[0].o, max(x.h for x in group),
                      min(x.l for x in group), b.c)
            group.clear()
        yield b
    require(not group, "partial")


def counter(ps, d, t):
    # The current close may confirm a pivot, but it cannot explain this break.
    h, l = [[p for p in ps if p.side == side and p.at <= t][-2:] for side in (1, -1)]
    if len(h) < 2 or len(l) < 2:
        return
    if not (h[0].t < l[0].t < h[1].t < l[1].t or l[0].t < h[0].t < l[1].t < h[1].t):
        return
    if any(d*(pair[1].price-pair[0].price) >= 0 for pair in (h, l)):
        return
    levels, origins = (h, l) if d == 1 else (l, h)
    origin = origins[1]
    return levels[int(levels[1].t < origin.t)], origin


class Tracker:
    """Wave1StructuralBreak.mqh Consider / Update, one tracker per side."""
    def __init__(self, d):
        self.d, self.examined, self.minimum = d, 0, 0
        self.armed = None

    def beyond(self, b, origin):
        return self.d*(b.edge(-self.d)-origin.price) < 0

    def consider(self, bars, level, origin):
        if origin.t <= self.examined or origin.t < self.minimum:
            return
        self.examined = origin.t
        if not (0 < level.t < origin.t < bars[-1].t and self.d*(level.price-origin.price) > 0):
            return
        if self.armed and self.d*(origin.price-self.armed[1].price) >= 0:
            return
        self.armed = None
        for b in reversed(bars[:-1]):
            if b.t < origin.t:
                break
            if self.d*(b.c-level.price) > 0:
                self.minimum = b.t+1
                return
            if self.beyond(b, origin):
                self.minimum = b.t
                return
        self.armed = level, origin

    def update(self, bars, pivots):
        b = bars[-1]
        pair = counter(pivots, self.d, b.t)
        if pair:
            self.consider(bars, *pair)
        if not self.armed:
            return
        level, origin = self.armed
        if self.beyond(b, origin):
            self.armed, self.minimum = None, b.t
        elif self.d*(bars[-2].c-level.price) <= 0 < self.d*(b.c-level.price):
            self.armed, self.minimum = None, b.t+1
            return level, origin


def shared(peak, origin):
    return peak and peak[0] == origin.t and abs(peak[1]-origin.price) <= .01*(.5+1e-9)


def run(source, release):
    # Both arms use the same structural generator, including skipped breaks.
    history = {60: [], 300: []}
    tracks = {d: Tracker(d) for d in (1, -1)}
    ps, live, last, records, lanes = [], {}, {}, [], {}
    signal = None
    cancelled = []
    for bar in stream(source):
        dlist = (1, -1)
        upper = history[300]
        if bar.tf == 300:
            ps.extend(fixed.pivots(upper[-4:]+[bar], bar.at))
        for d in dlist:
            if d not in live:
                continue
            i = live[d]
            lane = lanes[i]
            if lane.done:
                # The port ends on SIGNAL. For this signalled, unsubmitted A,
                # only origin/timeout may end it here. No extension after SIGNAL.
                require(i == 0 and signal and not release, "unexpected terminal")
                lane.elapsed += int(bar.tf == 300)
                require(lane.elapsed < 96 and d*(bar.edge(-d)-lane.start.origin) > 0,
                        "A timeout/origin")
            else:
                lane.feed(bar)
                if lane.done:
                    require(i == 0 and lane.events[-1][1] == "SIGNAL", "early end or B signal")
        if bar.tf == 300:
            for d in dlist:
                pair = tracks[d].update(upper+[bar], ps)
                if not pair or pair[0].t == last.get(d):
                    continue
                level, origin = pair
                require(max(level.at, origin.at) <= bar.t, "unknown pivot")
                last[d] = level.t
                i = len(records)
                row = dict(d=d, bar=index(bar.t), level=[index(level.t), level.price],
                           origin=[index(origin.t), origin.price], origin_known=origin.at,
                           received=bar.at, outcome="skipped" if d in live else "active")
                records.append(row)
                if d in live:
                    continue
                older = live.get(-d)
                if older is not None:
                    old = lanes[older]
                    require(old.start.seen < bar.at and old.known <= bar.at, "order")
                    peak = [old.peak_t, old.peak] if old.known else None
                    if shared(peak, origin):
                        # Both confirmed-peak and order flags for new side start clear.
                        # Connection is tested before publishing any provisional peak.
                        del live[-d]
                        row["outcome"] = records[older]["outcome"] = "paired"
                        cancelled.append([older, i, bar.at])
                        continue
                live[d] = i
                lanes[i] = fixed.Lane(Seed(d, origin.t, origin.price, bar.t, bar.at), history, bar)
        else:
            # Any simultaneous two-fixed state would need the full resolver.
            require(sum(bool(lanes[i].known) for i in live.values()) <= 1, "confirmed conflict")
            if signal is None and 0 in live.values() and lanes[0].done:
                a = lanes[0]
                signal = [bar.at, a.events[-1][3][3], a.w2, a.line.level, bar.c]
                # Exogenous pre-send return, no booking or pending transition.
                if release:
                    del live[a.d]
                    records[0]["outcome"] = "finished"
        history[bar.tf].append(bar)
    for i, lane in lanes.items():
        if lane.known:
            records[i]["peak"] = [index(lane.peak_t), lane.peak, lane.known, lane.rev]
    return dict(breaks=records, signal=signal, pairs=cancelled)
