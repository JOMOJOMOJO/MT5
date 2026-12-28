"""Replay the predeclared first stop adjustment using observed short Ask quotes."""
from collections import defaultdict
import json

import short_protection as prior
from short_protection import src

OUT = prior.OUT.parent / "wave33_fine_stops_20261226"


def observations(positions, original):
    meta = json.loads((OUT / "probe.json").read_text())
    assert meta["status"] == "COLLECTED"
    for k, path in [("paths", OUT / "paths.csv"), ("plan", OUT / "plan.md"),
                    ("shorts", prior.OUT / "shorts.csv")]:
        assert prior.digest(path) == meta[k + "_sha256"]
    paths = defaultdict(list)
    by_id = {p["pid"]: p for p in positions}
    for row in prior.read_csv(OUT / "paths.csv"):
        key = int(row["pid"])
        p = by_id[key]
        ms = int(row["ms"])
        move = p["entry"] - int(row["ask_points"])
        end = move <= 0 or move >= 5 * p["risk"] or ms >= p["entry_ms"] + src.DAY
        assert end == bool(int(row["terminal"]))
        if paths[key]:
            prev_ms, prev_move, prev_end = paths[key][-1]
            assert not prev_end and prev_ms <= ms
            if not end:
                assert any(20 * move <= i * p["risk"] < 20 * prev_move for i in range(1, 6))
        paths[key].append((ms, move, end))
    assert set(paths) == set(original)
    for key, path in paths.items():
        assert path[0] == original[key][0] and path[-1] == original[key][-1]
    return paths


def replay(p, path, pct):
    # Round the short stop down in profit units towards entry, to the quote grid.
    points = pct * p["risk"] // 100
    ms, move, _ = next(q for q in path if q[1] <= points or q[2])
    kind = "STOP" if move <= points else "TP5" if move >= 5*p["risk"] else "TIME"
    original_move = p["entry"] - p["exit_price"]
    delta = (move - original_move) * p["units"] + src.rollover(p, ms, p["units"])
    return dict(kind=kind, ms=ms, net=p["net"]+delta, taken=0, lock=pct/100,
                stop_points=points, move_points=move,
                excess=max(0, move-5*p["risk"]) * p["units"])


def main():
    positions, old = prior.load_paths()
    paths = observations(positions, old)
    ref = {(int(t["pid"]), t["rule"]): t for t in prior.read_csv(prior.OUT/"exit_details.csv")}
    details, results = [], []
    for pct in range(0, 26, 5):
        rule = f"stop{pct:02d}"
        trades = []
        for p in positions:
            key = p["pid"]
            if key in paths:
                t = replay(p, paths[key], pct)
                b = ref[key, "B"]
                t.update(b_net=int(b["net"]), b_tp5=b["kind"] == "TP5")
                if pct in (0, 25):
                    check = ref[key, "B" if not pct else "lock25"]
                    assert (t["kind"], t["ms"], t["net"]) == (
                        check["kind"], int(check["ms"]), int(check["net"]))
                details.append(t)
            else:
                t = dict(kind="UNCHANGED", ms=p["exit_ms"], net=p["net"],
                         taken=p["units"], excess=0)
            t.update(rule=rule, pid=key, selected=key in paths, base=p["net"],
                     risk_cents=p["risk"]*p["units"], units=p["units"],
                     first_ms=p["exit_ms"], entry_ms=p["entry_ms"],
                     entry_date=str(src.date(p["entry_ms"])),
                     overlap=any(p["exit_ms"] < x["entry_ms"] < t["ms"] for x in positions))
            trades.append(t)
        for period, group in [("all", trades),
                              ("early", [t for t in trades if t["entry_date"] < prior.SPLIT]),
                              ("late", [t for t in trades if t["entry_date"] >= prior.SPLIT]),
                              ("from_aug24", [t for t in trades if t["entry_date"] >= "2024-08-01"])]:
            s = prior.summary(group, rule, period)
            assert s["overlap"] == 0
            results.append(s)
        assert src.cents(results[-4]["net_usd"]) == sum(src.cents(s["net_usd"]) for s in results[-3:-1])
        print(rule, *(results[-4][k] for k in ["net_usd", "tp5", "reds", "min_r", "reds_extra_005r"]))
    assert len(details) == 360
    src.write_table(OUT/"comparison.csv", results)
    src.write_table(OUT/"exit_details.csv", details)


if __name__ == "__main__":
    main()
