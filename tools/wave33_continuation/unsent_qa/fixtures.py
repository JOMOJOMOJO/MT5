"""Protocol fixtures. No quote, order or historical input."""
from dataclasses import dataclass

# t0 is an accepted M1 close. A has consumed level K0, elapsed=94.
T0, M5, K0, K1 = 30000, 300, 600, 25500
PRIMARY = ("plan_tick_false", "disabled", "calc_false", "check_false",
           "room_short", "refresh_tick_false", "risk_invalid")
FOLLOW = ("fresh", "repeat", "connected", "timeout")
EXTRA = (("calc_false", "confirmed"), ("calc_false", "origin"),
         ("loss_nonnegative", "fresh"), ("volume_false", "fresh"),
         ("inside", "fresh"), ("calc_false", "prior_break"))
GUARDS = ("send_false", "send_rejected", "send_unknown", "done", "partial",
          "placed", "filled", "other_position", "other_pending", "diagnostic",
          "tester_guard", "inactive", "no_signal", "already_done", "backdated",
          "before_last", "id_reused", "duplicate", "sequence_unknown",
          "proof_missing", "ever_only", "pending_self", "other_busy_at_return",
          "late_return")


@dataclass(frozen=True)
class Fixture:
    group: str
    direction: int
    path: str
    follow: str


def cases():
    for d in (1, -1):
        for path in PRIMARY:
            for event in FOLLOW:
                yield Fixture("matrix", d, path, event)
        for path, event in EXTRA:
            yield Fixture("extra", d, path, event)
        for path in GUARDS:
            yield Fixture("guard", d, path, "protect")
