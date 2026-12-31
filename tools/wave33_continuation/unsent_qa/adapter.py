"""Reduced branch adapter. No broker, callbacks, tick feed or order interface."""
from dataclasses import dataclass

from fixtures import T0
from scope25 import EA, ENGINE


def source_guards():
    # The manifest also pins the complete source. Check the specific wiring,
    # including unguarded returns where the adapter does NOT call Finish.
    lines = EA.read_text(encoding="utf-8-sig").splitlines()
    for start, end, token, finish in (
        (549, 549, '!SymbolInfoTick', False),
        (578, 580, 'RecordIndex(s.setup_id)>=0', False),
        (672, 679, 'reason=="WAVE1_ROOM_TOO_SMALL"', True),
        (728, 733, 'reason=="WEEKEND_ENTRY_GUARD"', True),
        (734, 735, '!RefreshFixedEntry', True),
        (749, 753, 'W1_BEYOND_H1_INSIDE', True),
        (777, 778, '!OrderCalcProfit', False),
        (782, 783, '!riskPlan.valid', True),
        (790, 792, 'if(InpReduceHighRelativeCostRisk)', True),
        (808, 810, '!OrderCheck(request,check)', False),
        (828, 834, 'MarkOrderSubmitted(s.setup_id,false', False),
    ):
        block = "\n".join(lines[start-1:end])
        if token not in block or ('g_engine.FinishUnordered(' in block) != finish:
            raise ValueError(f"source branch changed at {start}")
    engine = ENGINE.read_text(encoding="utf-8-sig")
    for token in ("if(m_setup[slot].signal_emitted) return;", "m_last_break[i]=level.time;",
                  "if(submitted) m_order_ever_submitted[i]=true;", "m_timeout>0",
                  "m_order_submitted[0] || m_order_ever_submitted[0]"):
        if token not in engine:
            raise ValueError(token)


@dataclass
class Lane:
    key: str = "A"
    active: bool = True
    signal: bool = True
    signal_known: int = T0
    updated: int = T0
    elapsed: int = 94
    submitted: bool = False
    ever: bool = False
    position: bool = False
    fixed: bool = True
    ended: str = ""
    finishes: int = 0

    def mutable(self, key, at):
        return (key == self.key and self.active and self.signal and not self.position
                and at >= self.signal_known and at >= self.updated)

    def finish(self, key, at):
        # OppositeConflictEngine 1044. The API alone does not check ever.
        if not self.mutable(key, at) or self.submitted:
            return False
        self.active, self.ended, self.updated = False, "finish", at
        self.finishes += 1
        return True

    def mark(self, state):
        if not self.mutable("A", T0):
            raise ValueError("unexpected submission state")
        self.submitted = state
        self.ever |= state


@dataclass
class Record:
    key: str = "A"
    at: int = T0
    terminal: str = ""
    unique: bool = True
    synchronous: bool = True
    ordered: bool = True
    complete: bool = True
    other_busy: bool = False
    attempted: bool = False
    accepted: bool = False
    pending: bool = False
    fill: str = ""
    retcode_known: bool = False
    sends: int = 0


def current(a, path):
    """Each injection presumes all earlier gates passed. Existing arm 3 only."""
    r = Record()
    if path in ("plan_tick_false", "room_short"):  # Plan / HandleSignal
        if path == "room_short":
            a.finish(r.key, r.at)
        r.terminal = "room_return" if path == "room_short" else "plan_tick_return"
        return r
    if path in ("diagnostic", "tester_guard", "other_position", "other_pending", "disabled"):
        r.other_busy = path in ("other_position", "other_pending")
        if path == "disabled":  # passed busy check
            r.terminal = "disabled_return"
        return r
    if path in ("refresh_tick_false", "inside"):
        a.finish(r.key, r.at)
        r.terminal = "refresh_return" if path == "refresh_tick_false" else "h1_return"
        return r
    if path in ("calc_false", "loss_nonnegative"):
        r.terminal = "calc_return"
        return r
    if path in ("risk_invalid", "volume_false"):  # relative cost ON
        a.finish(r.key, r.at)
        r.terminal = "risk_return"
        return r
    if path == "check_false":
        r.terminal = "check_false_return"  # no inference about check.retcode
        return r
    if path in ("send_false", "send_rejected", "send_unknown",
                "done", "partial", "placed", "filled"):
        a.mark(True)
        r.attempted = r.pending = True
        r.sends = 1
        if path in ("send_false", "send_rejected"):
            r.pending = False
            a.mark(False)  # 831-834: never clear ever
            r.retcode_known = path == "send_rejected"
        elif path == "send_unknown":
            r.complete = False  # cut before response
        else:
            r.retcode_known = r.accepted = True
            if path in ("partial", "filled"):  # after a synthetic DEAL_IN callback
                a.position, a.submitted, r.pending = True, False, False
                r.fill = path
        return r

    # Fault injection at the handoff, not evidence that MT5 can reach these
    # combinations. A putative calc_return alone must NOT authorize completion.
    r.terminal = "calc_return"
    if path == "inactive":
        a.active = False
    elif path == "no_signal":
        a.signal = False
    elif path == "already_done":
        a.finish("A", T0)
    elif path == "backdated":
        r.at -= 1
    elif path == "before_last":
        a.updated += 1
    elif path == "id_reused":
        a.key = "B"
    elif path == "duplicate":
        r.unique = False
    elif path == "sequence_unknown":
        r.ordered = False
    elif path == "proof_missing":
        r.complete = False
    elif path == "ever_only":
        a.ever = True
    elif path == "pending_self":
        r.pending = True
    elif path == "other_busy_at_return":
        r.other_busy = True
    elif path == "late_return":
        r.at += 1
        r.synchronous = False
    else:
        raise ValueError(path)
    return r


def proposal(a, r):
    """Non-connected delta only, derived from synchronous evidence, never SKIP text."""
    if not (r.unique and r.ordered and r.complete and r.synchronous
            and a.key == r.key and r.at >= max(a.updated, a.signal_known)):
        return "UNKNOWN"
    if (not a.active or not a.signal or a.submitted or a.ever or a.position
            or r.attempted or r.accepted or r.pending or r.other_busy or r.fill or r.sends):
        return "PROTECTED"
    if r.terminal not in {"plan_tick_return", "disabled_return", "calc_return", "check_false_return"}:
        return "PROTECTED"
    return "RELEASED" if a.finish(r.key, r.at) else "REFUSED"
