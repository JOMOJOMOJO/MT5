"""Replay the fixed v2.07 fills, with M1 bounds or a native bid/ask probe."""
from collections import Counter
import csv
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt":
    ROOT = Path("\\\\?\\" + str(ROOT))
TAG = "w33_3y_20261206_045802_d01a2"
SOURCE = ROOT / "reports/backtest/runs/wave33_current_v207_3y" / TAG
COMMON = Path(os.environ.get("APPDATA", ".")) / "MetaQuotes/Terminal/Common/Files"
OUT = SOURCE / "apex_after_1r"
DAY = 86400000


def cents(value):
    return int((Decimal(value) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def date(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).date()


def read_rows(key):
    path = SOURCE / f"{TAG}_{key}.csv"
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    expected = json.loads((SOURCE / "result.json").read_text())["evidence_sha256"]
    assert digest == expected[path.name]
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream, delimiter=";"))


def cohort():
    caps = {x["position_id"]: x for x in read_rows("wave1_cap") if x["phase"] == "FILL_OFF"}
    raw = read_rows("raw_deals")
    entries = {x["position_id"]: x for x in raw if x["entry"] == "DEAL_ENTRY_IN"}
    positions = []
    for exit_deal in raw:
        if exit_deal["entry"] != "DEAL_ENTRY_OUT":
            continue
        pid = exit_deal["position_id"]
        entry = entries.pop(pid)
        cap = caps[pid]
        side = int(cap["direction"])
        price = cents(entry["price"])
        tp = cents(cap["selected_tp"])
        apex = cents(cap["peak_price"])
        spread = round(float(cap["order_spread_points"]))
        volume = cents(entry["volume"])
        risk = side * (tp - price)
        assert price == cents(cap["entry"]) and risk == side * (price - cents(cap["original_sl"])) > 0
        assert entry["volume"] == exit_deal["volume"] and side * (apex - tp) >= 0
        net = sum(cents(x[k]) for x in [entry, exit_deal] for k in ["profit", "commission", "fee", "swap"])
        assert (net > 0) == (exit_deal["reason"] == "DEAL_REASON_TP")
        filled = cents(exit_deal["price"])
        target = apex - side * max(10, spread)
        positions.append(dict(pid=int(pid), side=side, entry_ms=int(entry["time_msc"]),
                              exit_ms=int(exit_deal["time_msc"]), entry=price, tp=tp,
                              exit_price=filled, apex=apex, target=target, spread=spread,
                              units=volume, risk=risk, net=net))
    assert not entries and len(positions) == 467 and sum(p["net"] for p in positions) == -95605
    return positions


def rollover(p, end_ms, units):
    # Extra nights only. XAUUSD+ in USD, point=0.01, contract size=100.
    start = date(p["exit_ms"])
    nights = (date(end_ms) - start).days
    weight = sum([1, 1, 3, 1, 1, 0, 0][(start.weekday() + i) % 7] for i in range(nights))
    rate = Decimal("-66.43" if p["side"] == 1 else "29.61")
    return int((rate * weight * units).to_integral_value(rounding=ROUND_HALF_UP))


def write_table(path, data):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0]), delimiter=";")
        w.writeheader()
        w.writerows(data)


def m1_paths(winners):
    import pandas as pd
    frame = pd.read_csv(SOURCE / "lower_bars.csv.gz", sep=";",
                        usecols=["bar_time", "open", "high", "low", "close"])
    index = pd.to_datetime(frame.pop("bar_time"), format="%Y.%m.%d %H:%M:%S")
    assert index.is_monotonic_increasing and index.is_unique
    times = index.array.as_unit("ms").asi8
    prices = (frame[["open", "high", "low", "close"]].to_numpy() * 100).round().astype(int)
    estimates = {}
    for p in winners:
        start = p["exit_ms"] // 60000 * 60000
        i = int(times.searchsorted(start))
        assert times[i] == start
        deadline = p["entry_ms"] + DAY
        side = p["side"]
        spread = p["spread"] if side < 0 else 0
        dist = (p["target"] - p["entry"]) * side
        possible_early_be = False
        for j in range(i, len(times)):
            ms = int(times[j])
            first, high, low, last = [int(x + spread - p["entry"]) * side for x in prices[j]]
            best, worst = max(high, low), min(high, low)
            if ms >= deadline:
                kind, move = "TIME", first
            elif j > i and (first >= dist or first <= 0):
                kind, move = ("TARGET", first) if first >= dist else ("BE", first)
            elif best >= dist:
                # Optimistic first touch when both levels appear within one minute.
                possible_early_be |= worst <= 0
                kind, move = "TARGET", dist
            elif j == i and last > 0:
                # The low/high may precede the original TP inside this minute.
                possible_early_be |= worst <= 0
                continue
            elif worst <= 0:
                kind, move = "BE", 0
            else:
                continue
            estimates[p["pid"]] = dict(kind=kind, move=move, ms=max(ms,p["exit_ms"]),
                                        ambiguous=bool(possible_early_be and kind != "BE"))
            break
    return estimates, len(set(index.dt.date))


def compare(positions, paths, mode, days):
    data = []
    for p in positions:
        units = p["units"] // 2
        reason = "ORIGINAL_LOSS"
        result = dict(kind=reason, ms=p["exit_ms"], move=0, ambiguous=False)
        if p["net"] > 0:
            if p["side"] * (p["target"] - p["exit_price"]) <= 0:
                result["kind"] = "FULL_AT_1R"
            elif not units:
                result["kind"] = "MIN_LOT"
            else:
                result = paths[p["pid"]]
        actual = p["side"] * (p["exit_price"] - p["entry"])
        changed = result["kind"] in ("BE", "TARGET", "TIME")
        # With price in cents and volume in hundredths of a lot, delta is USD cents.
        delta = (result["move"] - actual) * units + rollover(p, result["ms"], units) if changed else 0
        worse = -actual * units if result["ambiguous"] else delta
        data.append(dict(position=p["pid"], exit_date=str(date(p["exit_ms"])),
                         side=p["side"], units=p["units"], runner_units=units if changed else 0,
                         event=result["kind"], ambiguous=result["ambiguous"], runner_exit_ms=result["ms"],
                         base_cents=p["net"], new_cents=p["net"]+delta, conservative_cents=p["net"]+worse,
                         delta_cents=delta, delta_r=delta/(p["risk"]*p["units"])))
    def stats(group):
        summary = dict(events=dict(Counter(x["event"] for x in group)), n=len(group),
                       ambiguous=sum(x["ambiguous"] for x in group),
                       delta_r=round(sum(x["delta_r"] for x in group), 4))
        for key in ("base", "new", "conservative"):
            values = [x[key+"_cents"] for x in group]
            pos = sum(max(0,y) for y in values)
            neg = sum(min(0,y) for y in values)
            summary[key] = dict(usd=sum(values)/100, wins=sum(y>0 for y in values),
                                mean_usd=round(sum(values)/len(group)/100,3),
                                pf=round(-pos/neg,4) if neg else None)
        summary["delta_usd"] = sum(x["delta_cents"] for x in group)/100
        return summary
    summary = dict(all=stats(data), trading_days=days, trades_per_day=round(len(data)/days,3))
    for event in ("BE", "TARGET", "TIME"):
        group = [x for x in data if x["event"] == event]
        summary[event] = dict(count=len(group), delta_usd=sum(x["delta_cents"] for x in group)/100)
    for label, test in [("first24", lambda x:x["exit_date"]<"2025-12-01"),
                        ("last12", lambda x:x["exit_date"]>="2025-12-01"),
                        ("long",lambda x:x["side"]==1), ("short",lambda x:x["side"]==-1)]:
        summary[label] = stats([x for x in data if test(x)])
    write_table(OUT / (mode+"_trades.csv"), data)
    (OUT / (mode+"_summary.json")).write_text(json.dumps(summary, indent=2)+"\n")
    print(json.dumps(summary["all"]))


def collect(winners):
    probe = json.loads((OUT / "probe.json").read_text())
    path = OUT / "native_quotes.csv"
    if not path.exists():
        path = COMMON / (probe["tag"] + "_quotes.csv")
    with path.open() as stream:
        records = list(csv.DictReader(stream,delimiter=";"))
    assert len(records) == len(winners) == 228
    by_id = {int(x["pid"]): x for x in records}
    assert len(by_id) == len(winners)
    paths = {}
    excursions = []
    for p in winners:
        row = by_id[p["pid"]]
        assert int(row["probe_time"]) == p["exit_ms"] and int(row["probe_price"]) == p["exit_price"], p
        move = int(row["exit_move"])
        ms = int(row["exit_time"])
        assert p["exit_ms"] <= ms <= int(row["end_time"])
        target_points = p["side"] * (p["target"] - p["entry"])
        apex_points = p["side"] * (p["apex"] - p["entry"])
        best = int(row["best_points"])
        assert best >= p["side"] * (p["exit_price"] - p["entry"])
        assert (best >= apex_points) == (int(row["apex_time"]) > 0)
        if ms <= p["entry_ms"] + DAY:
            assert (row["kind"] == "TARGET") == (best >= target_points)
        if row["kind"] == "BE":
            assert move <= 0 and ms == int(row["end_time"])
        elif row["kind"] == "TARGET":
            assert move >= target_points
        else:
            assert row["kind"] == "TIME" and ms >= p["entry_ms"] + DAY
        paths[p["pid"]] = dict(kind=row["kind"], move=move, ms=ms, ambiguous=False)
        excursions.append(int(row["best_points"]) / p["risk"])
    summary = dict(matched=len(paths), median_mfe_r=round(median(excursions),4),
                   reached_apex=sum(int(x["apex_time"])>0 for x in records),
                   reached_r={r:sum(y>=r for y in excursions) for r in [1.5,2,3,5]})
    print(summary)
    (OUT/"native_paths.json").write_text(json.dumps(summary,indent=2)+"\n")
    if path.parent != OUT:
        (OUT/"native_quotes.csv").write_bytes(path.read_bytes())
    return paths


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    positions = cohort()
    winners = [p for p in positions if p["net"]>0]
    assert len(winners)==228
    if sys.argv[1:] == ["--collect"]:
        days = json.loads((OUT/"m1_summary.json").read_text())["trading_days"]
        compare(positions, collect(winners), "native", days)
    else:
        write_table(OUT / "winners.csv", winners)
        estimates, days = m1_paths(winners)
        compare(positions, estimates, "m1", days)
