"""Compare exits at unchanged v2.09 entry times and sizes using recorded MT5 Ask thresholds."""
import json
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP

from native_ema import rows, sha
from apex_after_one_r import ROOT, cents, date, write_table

BASE = ROOT / "reports/backtest"
SOURCE = BASE / "runs/wave33_ema5r_20261228/w33er_only_a69d81ad"
PROBE = BASE / "analysis/wave33_short_protection_20261226"
OUT = BASE / "analysis/wave33_take_profit_20261228"
PLANS = {"5R": 5, "4R": 4, "3R": 3, "2R": 2, "2R_half_5R": 2}


def load_data():
    meta = json.loads((PROBE / "probe.json").read_text(encoding="utf-8"))
    for name in ("paths", "shorts"):
        assert sha(PROBE / (name + ".csv")) == meta[name + "_sha256"]
    quotes = defaultdict(list)
    for q in rows(PROBE / "paths.csv"):
        quotes[q["pid"]].append((int(q["ms"]), int(q["ask_points"])))
    ids = {t["entry_ms"]: t for t in rows(PROBE / "shorts.csv")}
    locks = {t["position"]: t for t in rows(SOURCE / "runner.csv") if t["event"] == "LOCK_CONFIRMED"}
    swaps = defaultdict(int)
    for deal in rows(SOURCE / "raw_deals.csv"):
        swaps[deal["position_id"]] += cents(deal["swap"])
    trades = list(rows(SOURCE / "trades.csv"))
    native = json.loads((SOURCE / "native.json").read_text(encoding="utf-8"))
    assert len(trades) == native["count"] == len(swaps) == 121
    assert sum(int(t["net_cents"]) for t in trades) == cents(native["net_usd"])
    assert len(locks) == 58
    for t in trades:
        pid = t["pid"]
        start, end = int(t["entry_ms"]), int(t["exit_ms"])
        entry, risk = int(t["entry"]), int(t["risk"])
        move = entry - int(t["exit_price"])
        size, swap, net = cents(t["volume"]), swaps[pid], int(t["net_cents"])
        assert net == size * (move - 6) + swap
        assert (pid in locks) == (t["hit"] == "1")
        path = []
        if pid in locks:
            orig = ids[t["entry_ms"]]
            assert (orig["entry"], orig["risk"]) == (t["entry"], t["risk"])
            q = quotes[orig["pid"]]
            assert q[0] == (int(locks[pid]["ms"]), cents(locks[pid]["ask"]))
            assert all(z[0] <= w[0] for z, w in zip(q, q[1:]))
            assert q[-1][0] >= end or q[-1][0] >= start + 86400000
            path = [(ms, entry - ask) for ms, ask in q if ms <= end]
            # Weekend reopen may fill the broker TP after the observation deadline.
            if t["kind"] == "TP":
                assert move >= 5 * risk
                path.append((end, move))
        best = max((4 * m // risk for _, m in path), default=0)
        first = {k: next(((ms, m) for ms, m in path if m >= k * risk), None)
                 for k in range(2, 6)}
        assert bool(first[5]) == (t["kind"] == "TP")
        group = t["kind"] if path else "below_1R"
        yield dict(pid=pid, month=str(date(start))[:7], original=group,
                   units=size, risk=risk, start=start, end=end, move=move, swap=swap,
                   net=net, reached_floor_R=best / 4 if path else "", first=first)


def simulate(t, name, k):
    qty = t["units"]
    hit = t["first"][k]
    result = dict(plan=name, pid=t["pid"], month=t["month"], original=t["original"],
                  reached_floor_R=t["reached_floor_R"], target_hit=int(bool(hit)),
                  hit_ms=hit[0] if hit else "", units=qty, early_units=0,
                  net_cents=t["net"], delta_cents=0, capped_cents=t["net"])
    if not hit or k == 5:
        return result
    ms, points = hit
    take = (qty + 1) // 2 if name == "2R_half_5R" else qty
    assert date(ms) in (date(t["start"]), date(t["end"]))
    assert ms <= t["end"]
    lost_swap = 0
    if date(ms) != date(t["end"]):
        lost_swap = int((Decimal(t["swap"] * take) / qty).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    delta = take * (points - t["move"]) - lost_swap
    # Entry commission already paid. Use unchanged remainder at the observed exit.
    result.update(early_units=take, net_cents=t["net"] + delta, delta_cents=delta,
                  capped_cents=t["net"] + delta - take * (points - k * t["risk"]))
    return result


def summarize(name, records, monthly):
    pnl = [r["net_cents"] for r in records]
    months = {f"{2023 + j // 12}-{j % 12 + 1:02d}": 0 for j in range(11, 47)}
    for r in records:
        months[r["month"]] += r["net_cents"]
    for m, value in months.items():
        monthly[m][name] = value / 100
    return dict(plan=name, reached=sum(r["target_hit"] for r in records),
                wins=sum(n > 0 for n in pnl), net_USD=sum(pnl) / 100,
                capped_early_USD=sum(r["capped_cents"] for r in records) / 100,
                pf=round(sum(n for n in pnl if n > 0) / -sum(n for n in pnl if n < 0), 3),
                green=sum(v > 0 for v in months.values()), red=sum(v < 0 for v in months.values()),
                worst_month=min(months.values()) / 100,
                **{f"ex_top_{n}": sum(sorted(pnl)[:-n]) / 100 for n in (3, 5, 10)},
                **{f"delta_{g}": sum(r["delta_cents"] for r in records if r["original"] == g) / 100
                   for g in ("SL", "TP", "TIME")})


def main():
    trades = list(load_data())
    assert Counter(t["original"] for t in trades) == dict(SL=36, TP=21, TIME=1, below_1R=63)
    OUT.mkdir(exist_ok=True)
    details, summary, monthly = [], [], defaultdict(dict)
    for name, k in PLANS.items():
        records = [simulate(t, name, k) for t in trades]
        details.extend(records)
        summary.append(summarize(name, records, monthly))
    write_table(OUT / "trades.csv", details)
    write_table(OUT / "summary.csv", summary)
    write_table(OUT / "monthly.csv", [dict(month=m, **a) for m, a in monthly.items()])
    print((OUT / "summary.csv").read_text())


if __name__ == "__main__":
    main()
