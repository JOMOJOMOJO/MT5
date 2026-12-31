"""Conditional event projection of OppositeConflictEngine, not a wave finder."""
from copy import deepcopy
from dataclasses import asdict

from adapter import Lane, current, proposal
from fixtures import T0, M5, K0, K1


class Engine:
    def __init__(self, d):
        self.d = d
        self.a = Lane()
        self.slots = {d: self.a}
        self.last = {d: K0}
        self.log = []

    def upper(self, now, broken=False):
        for x in self.slots.values():
            if not x.active:
                continue
            x.elapsed += 1
            if not x.position and (x.elapsed >= 96 or broken):
                x.ended = "timeout" if x.elapsed >= 96 else "origin"
                x.active, x.updated = False, now
                self.log.append(x.ended)

    def search(self, d, level, now, shared=False):
        # Caller supplies a known structural crossing at Search's last-break
        # gate. Re-presentation also stress-tests that gate in isolation.
        if level >= now or d not in (-1, 1):
            raise ValueError("invalid assumed break")
        if self.last.get(d) == level:
            self.log.append("consumed")
            return
        self.last[d] = level
        # Create(false) retains only the consumed key in this projection.
        old = self.slots.get(d)
        if old and old.active:
            self.log.append("skip")
            return
        key = "B" if d == self.d else "C"
        new = Lane(key, signal=False, signal_known=0, elapsed=0, updated=now, fixed=False)
        self.slots[d] = new
        self.log.append(key)
        prior = self.slots.get(-d)
        if (shared and prior and prior.active and prior.fixed
                and not (prior.position or prior.submitted)):
            self.cancel(prior, new, now, "connected")

    def cancel(self, old, new, now, reason):
        for x in (old, new):
            x.active, x.updated, x.ended = False, now, reason
        self.log.append(reason)

    def lower_after_both(self, now):
        # This fixture has two known non-connected peaks after M5 then M1,
        # no pending extension, no other terminal condition and no new signal.
        pair = [self.slots[self.d], self.slots[-self.d]]
        if all(x.active and x.fixed and x.updated <= now and
               not (x.position or x.submitted or x.ever) for x in pair):
            self.cancel(*pair, now, "confirmed")

    def owner(self, d):
        x = self.slots.get(d)
        return x.key if x and x.active else "-"


def simulate(case, candidate):
    d, event = case.direction, case.follow
    e = Engine(d)
    a = e.a
    if event == "prior_break":
        # M5 Search ran earlier than SIGNAL even though both carry T0.
        a.signal = False
        e.search(d, K1, T0)
        a.signal = True
    if event == "confirmed":
        # C was already active, provisional and non-connected at T0.
        e.slots[-d] = Lane("C", signal=False, signal_known=0, elapsed=5,
                           updated=T0-M5, fixed=False)
    r = current(a, case.path)
    order_state = deepcopy(r)
    before = deepcopy(a)
    verdict = proposal(a, r) if candidate else "BASE"
    after = deepcopy(a)
    errors = []
    if candidate:
        if verdict != "RELEASED" and a != before:
            errors.append("unauthorized mutation")
        if proposal(a, r) in ("RELEASED", "REFUSED") or a != after:
            errors.append("second finish")
    # The order flags are not resources the candidate may change.
    for attr in ("key", "submitted", "ever", "position", "signal", "signal_known"):
        if getattr(before, attr) != getattr(a, attr):
            errors.append(attr)

    t, u = T0+M5, T0+2*M5
    if event != "protect":
        # A quote recovery has no submission path: the existing setup record
        # blocks duplicate HandleSignal and Trigger stops at signal_emitted.
        emit_again = a.active and not a.signal
        duplicate_can_plan = a.key not in {r.key}
        if emit_again or duplicate_can_plan or r.sends:
            errors.append("retry guard")
        e.upper(t, broken=event == "origin")
        if event == "fresh":
            e.search(d, K1, t)
            e.upper(u)
            e.search(d, K1, u)
        elif event in ("repeat", "prior_break"):
            e.search(d, K0 if event == "repeat" else K1, t)
        elif event == "connected":
            e.search(-d, K1, t, shared=True)
        elif event == "timeout":
            e.upper(u)
            e.search(d, K1, u)
        elif event == "origin":
            e.search(d, K1, t)
        elif event == "confirmed":
            c = e.slots[-d]
            c.fixed, c.updated = True, t
            e.lower_after_both(t)
        else:
            raise ValueError(event)
        if e.owner(d) == "B":
            # Stale A completion must fail even after B becomes signal-eligible.
            successor = deepcopy(e.slots[d])
            successor.signal, successor.signal_known = True, u
            previous = deepcopy(successor)
            if successor.finish("A", u) or successor != previous:
                errors.append("stale completion on successor")
    if r != order_state:
        errors.append("execution record changed")
    return dict(events=e.log, owner=e.owner(d), reverse=e.owner(-d),
                key=e.last[d], end=a.ended, finishes=a.finishes,
                ended_at=a.updated if a.ended else None,
                submitted=a.submitted, ever=a.ever, position=a.position,
                active_on_return=after.active, record=asdict(r)), verdict, errors
