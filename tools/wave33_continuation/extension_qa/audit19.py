"""Offline R19-A first gate. No individual identifiers in stdout or reports."""
import csv
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
from statistics import median

from scope19 import CLOCK, CURRENT, OLD, PROBE, QA, fingerprint, log

DAY = 86400000


def check(ok, message):
    if not ok:
        raise ValueError(message)


def pt(x):
    n = D(x) * 100
    check(abs(n - round(n)) <= D("0.000001"), "off grid")
    return round(n)


def ms(s):
    return int(datetime.strptime(s, "%Y.%m.%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()) * 1000


def rows(path, sep=";"):
    with path.open(encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp, delimiter=sep))


def index(data, key="setup_id", **filters):
    result = {}
    for row in data:
        if all(row[k] == v for k, v in filters.items()):
            check(row[key] and row[key] not in result, "missing or nonunique key")
            result[row[key]] = row
    return result


def eligible(d, peak, entry, sl):
    r = d * (entry - sl)
    check(d in (1, -1) and r > 0, "direction or risk")
    return 2 * d * (peak - entry) >= 3 * r


def cohort(run, n):
    trades = rows(log(run, "raw_deals"))
    cap = rows(log(run, "wave1_cap"))
    costs = rows(log(run, "relative_cost_risk"))
    entries = index(trades, entry="DEAL_ENTRY_IN")
    exits = index(trades, entry="DEAL_ENTRY_OUT")
    orders = index(cap, phase="ORDER_OFF")
    fills = index(cap, phase="FILL_OFF")
    sent = index(costs, phase="ORDER_SEND")
    risks = index(costs, phase="FILL")
    check(len(trades) == 2*n and len(entries) == n and entries.keys() <= orders.keys()
          and all(entries.keys() == x.keys() for x in (exits, fills, sent, risks)), "incomplete log")
    result = {}
    for key, a in entries.items():
        b, o, f, s, u = (x[key] for x in (exits, orders, fills, sent, risks))
        pid = a["position_id"]
        d = int(o["direction"])
        e, sl, peak, tp = (pt(o[x]) for x in ("entry", "original_sl", "peak_price", "selected_tp"))
        fill, out = pt(a["price"]), pt(b["price"])
        start, end = int(a["time_msc"]), int(b["time_msc"])
        when, known, plan, send = map(ms, (o["peak_at"], o["peak_known_at"], o["observed_at"], s["observed_at"]))
        dt = datetime.fromtimestamp(start/1000, timezone.utc)
        year = dt.year + int(dt.month == 12)
        qty, risk = D(a["volume"]), D(s["initial_risk_money"])
        check(2024 <= year <= 2026 and when <= known <= plan <= send <= start <= end, "clock")
        check(all(x["position_id"] == pid for x in (b, f, u))
              and a["type"] == ("DEAL_TYPE_BUY" if d == 1 else "DEAL_TYPE_SELL")
              and b["type"] != a["type"] and d == int(s["direction"]) == int(f["direction"]), "side/id")
        check(e == pt(s["entry_now"]) and fill == pt(f["entry"]) and tp == 2*e-sl
              and sl == pt(s["original_sl"]) == pt(f["original_sl"]) and tp == pt(f["selected_tp"])
              and peak == pt(f["peak_price"]) and known == ms(f["peak_known_at"])
              and when == ms(f["peak_at"]), "price or peak identity")
        check(qty == D(b["volume"]) == D(u["filled_volume"]) == D(s["volume"]) and risk > 0
              and abs(risk-D(u["initial_risk_money"])) < D("0.000001"), "size/risk")
        check(all(D(x[c]).is_finite() for x in (a,b) for c in ("commission", "swap", "profit", "fee")), "cost")
        r = d*(e-sl)
        reason = b["reason"].removeprefix("DEAL_REASON_")
        result[key] = dict(pid=pid, d=d, year=year, e=e, sl=sl, peak=peak, tp=tp,
                           when=when, known=known, plan=plan, send=send, start=start, end=end,
                           fill=fill, out=out, qty=qty, risk=risk, reason=reason,
                           target=e+d*((3*r+1)//2), chosen=eligible(d, peak, e, sl),
                           by_fill=eligible(d, peak, fill, sl))
    check(len({p["pid"] for p in result.values()}) == n, "duplicate position")
    return result


def probes(old):
    w = index(rows(PROBE/"winners.csv"), "pid")
    q = index(rows(PROBE/"native_quotes.csv"), "pid")
    check(len(w) == 228 and w.keys() == q.keys() == {p["pid"] for p in old.values() if p["reason"] == "TP"},
          "probe coverage")
    for p in old.values():
        if p["reason"] != "TP":
            continue
        ref = w[p["pid"]]
        for col, k in zip(("side","entry_ms","exit_ms","entry","tp","exit_price","apex"),
                          ("d","start","end","fill","tp","out","peak")):
            check(int(ref[col]) == p[k], "probe key mismatch")
        check(int(ref["units"]) == pt(p["qty"]) and int(ref["risk"]) == p["d"]*(p["fill"]-p["sl"]),
              "probe input")
    return q


def equal(p, other, fields):
    return all(p[k] == other[k] for k in fields.split())


def old_path(p, q):
    # Old-run quote excursion only. Neither the first 1.5R tick nor an execution.
    distance = p["d"]*(p["target"]-p["fill"])
    if int(q["best_points"]) >= distance:
        return "threshold_seen"
    if q["end_reason"] == "BE":
        return "BE_censored"
    if q["end_reason"] == "TIME":
        return "time_window_ended"
    return "unknown"


def audit():
    check(fingerprint() == (QA/"inputs.sha256").read_text(encoding="utf-8"), "input hash")
    current, old = cohort(CURRENT, 524), cohort(OLD, 467)
    quotes = probes(old)
    signals = index([r for r in rows(CLOCK, ",") if r["kind"] != "expired"], "setup")
    check(len(signals) == 1620 and set(current) == {k for k,r in signals.items() if r["kind"] == "filled"}
          and all(ms(signals[k]["accepted"]) <= p["send"] for k,p in current.items()), "signal clock")
    check(Counter(p["year"] for p in current.values()) == {2024:153,2025:169,2026:202}, "periods")
    for d in (-1, 1):
        check(eligible(d, 3*d, 0, -2*d) and not eligible(d, 3*d-d, 0, -2*d), "boundary")
    buckets, details = {}, {}
    for year in (0, 2024, 2025, 2026):
        for side in (0, 1, -1):
            group = [p for p in current.values() if year in (0,p["year"]) and side in (0,p["d"])]
            picked = [p for p in group if p["chosen"]]
            tp = [p for p in picked if p["reason"] == "TP"]
            buckets[f"{year or 'all'}_{ {0:'all',1:'buy',-1:'sell'}[side]}"] = dict(
                total=len(group), selected=len(picked), unchanged=len(group)-len(picked), unknown=0,
                tp1_ms=len(tp), no_tp1=dict(Counter(p["reason"] for p in picked if p["reason"] != "TP")),
                tp1_median_elapsed_ms=median(p["end"]-p["start"] for p in tp) if tp else None)
    for name, subset in (("all",current), ("selected",{k:v for k,v in current.items() if v["chosen"]})):
        counts = Counter()
        samples = Counter()
        for key, p in subset.items():
            is_tp = p["reason"] == "TP"
            counts["tp1"] += is_tp
            counts["plan_fill_price_diff"] += p["e"] != p["fill"]
            counts["selection_diff"] += p["by_fill"] != p["chosen"]
            counts["tp1_price_diff"] += is_tp and p["out"] != p["tp"]
            counts["tp1_gap_to_target"] += is_tp and p["d"]*(p["out"]-p["target"]) >= 0
            counts["send_fill_second_diff"] += p["send"] != p["start"]//1000*1000
            hits = [x for x in old.values() if equal(p,x,"start d fill sl")]
            counts["unique_economic"] += len(hits) == 1
            counts["ambiguous_economic"] += len(hits) > 1
            counts["unique_economic_tp1"] += (is_tp and len(hits) == 1 and
                                              equal(p,hits[0],"tp reason end out"))
            if key not in old:
                continue
            v = old[key]
            counts["id"] += 1
            if not equal(p,v,"start d fill sl tp"):
                continue
            counts["entry_terms"] += 1
            if not equal(p,v,"e peak when known plan send"):
                continue
            counts["plan_peak"] += 1
            if not is_tp or not equal(p,v,"reason end out"):
                continue
            counts["tp1_exact"] += 1
            q = quotes[v["pid"]]
            if int(q["probe_time"]) != p["end"] or int(q["probe_price"]) != p["out"]:
                continue
            counts["probe_start"] += 1
            counts["same_quantity"] += p["qty"] == v["qty"]
            counts["same_money"] += abs(p["risk"]-v["risk"]) < D("0.000001")
            samples[old_path(p,q)] += 1
        counts["tp1_without_probe_match"] = counts["tp1"]-counts["probe_start"]
        details[name] = dict(funnel=dict(counts), old_only=dict(samples))
    return current, signals, dict(groups=buckets, matches=details)


def exposure(current, signals):
    windows = [(p["end"], p["start"]+DAY) for p in current.values() if p["chosen"] and p["reason"] == "TP"]
    events = {k: ms(v["accepted"]) for k,v in signals.items()}
    starts = {k:p["start"] for k,p in current.items()}
    summary = {}
    for label, times, precision in (("signals",events,1000), ("entries",starts,1)):
        pairs = [(i,k) for i,(a,b) in enumerate(windows) for k,t in times.items()
                 if a//precision < t//precision < b//precision]
        boundary = sum(t//precision in (a//precision,b//precision)
                       for a,b in windows for t in times.values())
        summary[label] = dict(windows_with_overlap=len({i for i,k in pairs}), pairs=len(pairs),
                              unique=len({k for i,k in pairs}), boundary_pairs=boundary)
    return summary


if __name__ == "__main__":
    positions, ticks, result = audit()
    result["possible_exposure_only"] = exposure(positions, ticks)
    print(json.dumps(result, indent=2, sort_keys=True))
