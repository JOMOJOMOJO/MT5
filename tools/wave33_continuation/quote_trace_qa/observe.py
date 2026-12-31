"""Passive consistency checks on the fixed, single-attempt synthetic schema."""
from fixtures import PHASES

U, C = "UNKNOWN", "CONFLICT"


def legacy(t):
    """Common saved fields, not a reconstruction of a terminal CSV."""
    s = t["stages"]
    _, _, side, entry, sl, tp, size = s["request"]["payload"]
    return dict(side=side, entry=entry, sl=sl, tp=tp, size=size,
                peak=t["frozen"][1][1], level=t["frozen"][2][1],
                spread=s["cost"]["spread"], scale=s["cost"]["scale"],
                event_seconds=[s[x]["received"]//1000 for x in ("h1", "lots", "send")],
                retcode=s["result"]["retcode"], fill_price=s["fill"]["price"],
                fill_time=s["fill"]["market"])


def present(row, *keys):
    return all(row.get(k) is not None for k in keys)


def binding(t, s, a):
    """Compare identifiers and copies only. Never recompute the frozen levels."""
    fixed = t["frozen"]
    if len(fixed) != 3 or any(None in item for item in fixed):
        return U
    if any(known > a["received"] for _, _, known in fixed):
        return C
    if any(not present(s[k], "sid", "frozen") for k in PHASES[:6]):
        return U
    if any(s[k]["sid"] != a["sid"] or s[k]["frozen"] != fixed for k in PHASES[:6]):
        return C
    if not (present(s["cost"], "budget_id", "scale", "spread")
            and present(s["lots"], "budget_id", "size") and present(s["room"], "tp")
            and all(present(s[k], "passed") for k in ("room", "h1", "distance"))
            and all(present(s[k], "payload") for k in PHASES[5:9])
            and present(s["check_out"], "ok")):
        return U
    if (s["cost"]["budget_id"] != s["lots"]["budget_id"]
            or s["cost"]["spread"] != a["ask"] - a["bid"]
            or not all(s[k]["passed"] for k in ("room", "h1", "distance"))
            or not s["check_out"]["ok"] or s["lots"]["size"] <= 0):
        return C
    expected = (s["room"]["attempt"], a["sid"], "BUY", a["ask"], fixed[0][1],
                s["room"]["tp"], s["lots"]["size"])
    return "BOUND" if all(s[k]["payload"] == expected for k in PHASES[5:9]) else C


def inspect(t):
    # A flat legacy record has no independent stage or quote-generation witness.
    s, quotes = t.get("stages", {}), t.get("quotes", [])
    if not quotes or not present(t, "frozen") or any(
            not present(s.get(k, {}), "seq", "received", "attempt") for k in PHASES[:9]):
        return U, U
    if any(not present(q, "seq") for q in quotes):
        return U, U
    before = [q for q in quotes if q["seq"] < s["send"]["seq"]]
    if not before or any(not present(q, "sid", "received", "bid", "ask") for q in before):
        return U, U
    a = before[0]
    process = [s[k] for k in PHASES[:9]]
    if (len({e["attempt"] for e in process}) != 1
            or any(x["seq"] >= y["seq"] for x, y in zip(process, process[1:]))
            or a["seq"] >= process[0]["seq"]):
        return C, C
    bound = binding(t, s, a)
    if bound == C:
        return C, C
    events = sorted(process + before, key=lambda e: e["seq"])
    if (len({q["sid"] for q in before}) != len(before)
            or any(not 0 < q["bid"] <= q["ask"] for q in before)
            or any(x["seq"] >= y["seq"] for x, y in zip(before, before[1:]))
            or any(x["seq"] == y["seq"] or x["received"] > y["received"]
                   for x, y in zip(events, events[1:]))):
        return bound, C
    if any(not present(q, "source", "generation", "market") for q in before):
        return bound, U
    if any(q["source"] != a["source"] for q in before):
        return bound, U
    for x, y in zip(before, before[1:]):
        if (y["generation"] < x["generation"] or
                (y["generation"] == x["generation"] and
                 any(x[k] != y[k] for k in ("market", "bid", "ask")))):
            return bound, C
    if (bound != "BOUND" or t.get("complete") is not True
            or not any(q["seq"] > s["check_out"]["seq"] for q in before)):
        return bound, U
    if any((q["bid"], q["ask"]) != (a["bid"], a["ask"]) for q in before):
        return bound, "PRICE_DIFF"
    return bound, "NEW_EQUAL" if before[-1]["generation"] != a["generation"] else "CONSISTENT"


def outcome(t):
    """Separate downstream witness. Neither fill price nor result drives inspect()."""
    s = t.get("stages", {})
    sent, result, fill = (s.get(k, {}) for k in ("send", "result", "fill"))
    if not (present(sent, "payload") and present(result, "ticket", "retcode")
            and present(fill, "ticket", "price", "market") and
            all(present(x, "seq", "attempt", "received") for x in (sent, result, fill))):
        return U
    if (sent["attempt"] != result["attempt"] or result["attempt"] != fill["attempt"]
            or result["ticket"] != fill["ticket"] or result["retcode"] != "done"
            or not sent["seq"] < result["seq"] < fill["seq"]
            or not sent["received"] <= result["received"] <= fill["received"]):
        return C
    return "SAME_PRICE" if sent["payload"][3] == fill["price"] else "FILL_DIFF"
