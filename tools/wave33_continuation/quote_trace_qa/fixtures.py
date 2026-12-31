"""W33 R24-A synthetic facts only. Relative milliseconds, integer price ticks."""
from copy import deepcopy

PHASES = ("room", "h1", "distance", "cost", "lots", "request",
          "check_in", "check_out", "send", "result", "fill")
FROZEN = (("SL1", 299800, 700), ("W1v1", 300200, 500), ("H1v1", 300000, 300))


def quote(sid, seq, gen, bid=299994, ask=300000, market=1000):
    return dict(sid=sid, source="S", generation=gen, market=market, seq=seq,
                received=1000+seq, bid=bid, ask=ask)


def trace():
    q = quote("A", 1, 7)
    stages = {}
    for i, name in enumerate(PHASES, 1):
        stages[name] = dict(seq=i*10, received=1000+i*10, attempt="X")
    for name in PHASES[:6]:
        stages[name].update(sid="A", frozen=FROZEN)
    stages["room"].update(tp=300200, passed=True)
    stages["h1"].update(passed=True)
    stages["distance"].update(passed=True)
    stages["cost"].update(spread=6, budget_id="E1", scale="full")
    stages["lots"].update(budget_id="E1", size=10)
    for name in ("request", "check_in", "check_out", "send"):
        # Attempt, snapshot, side, entry, SL, TP, size (hundredths of a lot).
        stages[name]["payload"] = ("X", "A", "BUY", 300000, 299800, 300200, 10)
    stages["check_out"]["ok"] = True
    stages["result"].update(ticket="T", retcode="done")
    stages["fill"].update(ticket="T", price=300000, market=1095)
    return dict(frozen=FROZEN, quotes=[q, quote("Z", 85, 7)], stages=stages,
                complete=True)


def cases():
    # Expected classification and case names are never passed to the observer.
    t = trace()
    yield "same", "CONSISTENT", deepcopy(t)
    z = t["quotes"][1]
    z.update(generation=8, market=1081)
    yield "same_second_new", "NEW_EQUAL", deepcopy(t)
    z.update(ask=300001)
    yield "ask_changed_old_request", "PRICE_DIFF", deepcopy(t)
    z.update(ask=300000, bid=299993)
    yield "spread_only", "PRICE_DIFF", deepcopy(t)
    z.update(bid=299994, generation=9, market=1084)
    t["quotes"].insert(1, quote("Y", 82, 8, ask=300001, market=1081))
    yield "returned", "PRICE_DIFF", t
    for label, edit in (
        ("no_observation", lambda t: t["quotes"].pop()),
        ("same_second_unproven", lambda t: t["quotes"][1].update(generation=None)),
        ("no_initial_generation", lambda t: t["quotes"][0].pop("generation")),
        ("sequence_missing", lambda t: t["quotes"][1].pop("seq")),
        ("missing_receive", lambda t: t["quotes"][0].pop("received")),
        ("missing_binding", lambda t: t["stages"]["lots"].pop("sid")),
        ("missing_known", lambda t: t.pop("frozen")),
        ("check_out_missing", lambda t: t["stages"].pop("check_out")),
        ("truncated", lambda t: t.update(complete=False)),
        ("only_after_send", lambda t: t["quotes"][1].update(seq=95, received=1095)),
        ("same_market_unproven", lambda t: t["quotes"][1].pop("source")),
    ):
        t = trace()
        edit(t)
        yield label, "UNKNOWN", t
    for label, edit in (
        ("mixed_cost", lambda t: t["stages"]["cost"].update(sid="Z")),
        ("mixed_distance", lambda t: t["stages"]["distance"].update(sid="Z")),
        ("mixed_budget", lambda t: t["stages"]["lots"].update(budget_id="E2")),
        ("changed_sl", lambda t: t["stages"]["room"].update(
            frozen=(("SL2", 299799, 700), *FROZEN[1:]))),
        ("changed_h1", lambda t: t["stages"]["h1"].update(
            frozen=(*FROZEN[:2], ("H1v2", 300000, 300)))),
        ("future_w1", lambda t: t.update(
            frozen=(FROZEN[0], ("W1v1", 300200, 1300), FROZEN[2]))),
        ("crossed", lambda t: t["quotes"][1].update(ask=299990)),
        ("alias", lambda t: t["quotes"][1].update(sid="A")),
        ("same_gen_drift", lambda t: t["quotes"][1].update(bid=299993)),
        ("check_reordered", lambda t: t["stages"]["check_out"].update(seq=91)),
        ("send_changed", lambda t: t["stages"]["send"].update(
            payload=(*t["stages"]["request"]["payload"][:-1], 11))),
        ("wrong_attempt", lambda t: t["stages"]["check_in"].update(attempt="B")),
    ):
        t = trace()
        edit(t)
        yield label, "CONFLICT", t
    t = trace()
    t["stages"]["fill"].update(price=300001)
    yield "different_fill", "CONSISTENT", t
