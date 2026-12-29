"""Create anonymous point-in-time review cards from the frozen first audit. No MT5 API."""
import argparse
import csv
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

from wataame_structure import Bars, OUT as SOURCE, epoch, pts, stamp

OUT = SOURCE.with_name("wave33_wataame_review_02")
SEED = 332528
LABELS = ["既に構造転換", "まだ必要な線の否定なし", "反応未確定", "判断不能"]
DEPTH = ["浅い②", "浅くない", "不明"]
FIELDS = ["case", "step", "構造", "②の深さ", "根拠メモ"]
if not __debug__:
    raise RuntimeError("Keep assertions enabled")


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def write(path, rows, fields=None):
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fields or list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def order(keys, label):
    def digest(key):
        return hashlib.sha256(f"{SEED}|{label}|{key}".encode()).digest()
    return sorted(keys, key=digest)


def select():
    # Remove outcomes before any sampling. Only verify outcome coverage afterwards.
    raw = read(SOURCE / "cases.csv")
    cols = "setup period side method kind stage line_pt w2_pt peak_pt plan_r".split()
    data = {row["setup"]: {k: row[k] for k in cols} for row in raw}
    prev = {r["setup"] for r in read(SOURCE / "key.csv")}
    early = {r["setup"]: r for r in read(SOURCE / "earlier.csv") if r["before_first_line"] == "True"}
    pools = {"early": set(early), "far": set(), "close": set(), "control": set()}
    for k, r in data.items():
        if r["kind"] == "filled" and float(r["plan_r"]) >= 1:
            pools["control"].add(k)
        elif r["stage"] == "close":
            pools["close"].add(k)
        elif r["kind"] == "room" and r["method"] == "simple":
            d = 1 if r["side"] == "LONG" else -1
            if d * (2*int(r["line_pt"]) - int(r["peak_pt"]) - int(r["w2_pt"])) >= 0:
                pools["far"].add(k)
    assert [len(g) for g in pools.values()] == [30, 484, 160, 524]
    assert not prev.intersection(early)
    chosen = dict.fromkeys(early, "early")
    focus, counts = [], []
    for y in range(3):
        for s, side in enumerate(["LONG", "SHORT"]):
            year = str(2023 + y)
            group = {k for k, r in data.items() if r["period"] == year and r["side"] == side}
            slot = 2*y+s
            for category, cohort in pools.items():
                for method in ["simple", "four", "none"]:
                    members = {k for k in cohort & group if data[k]["method"] == method}
                    if not members:
                        continue
                    eligible = members if category == "early" else members - prev - set(early)
                    if category == "early":
                        n = len(members)
                    elif category == "close":
                        n = int(method == ("simple" if (y+s) % 2 == 0 else "four"))
                    else:
                        n = 2 if category == "far" else 1
                    pick = order(eligible, "pick")[:n]
                    assert len(pick) == n
                    counts.append(dict(period=year, side=side, group=category, method=method, total=len(members),
                                       in_A=len(members & set(early)), in_old=len(members & prev),
                                       eligible=len(eligible), selected=n))
                    if category != "early":
                        assert not set(pick).intersection(chosen)
                        chosen.update(dict.fromkeys(pick, category))
            cat = ["early", "far", "close", "early", "control", "control"][slot]
            options = [k for k in group if chosen.get(k) == cat and
                       (slot < 4 or data[k]["method"] == ("simple" if slot == 4 else "four"))]
            if slot == 3:
                options = [k for k in options if early[k]["first_structure"] == early[k]["fresh_prior"]] or options
            focus.append(order(options, "fast")[0])
    assert Counter(chosen.values()) == dict(early=30, far=12, close=6, control=12)
    ids = {}
    for deck, source in [("A", set(early)), ("B", set(chosen)-set(early))]:
        ids.update({k: f"{deck}{i:02}" for i, k in enumerate(order(source, "show"), 1)})
    full = {r["setup"]:r for r in raw}
    assert {full[k]["tp"] for k in ids if chosen[k] == "control"} == {"0", "1"}
    assert len(set(focus)) == 6 and not (prev & set(ids))
    return {ids[k]: (full[k], chosen[k]) for k in ids}, [ids[k] for k in order(focus, "order")], counts


def schedule(r, category):
    times = [r["ready2"]]
    if category == "early":
        times.append(r["fresh_prior"])
        assert not r["first_structure"] or r["first_structure"] > r["fresh_prior_bar"]
    else:
        times.extend([r["active_at"], r["decision"]])
    assert all(times) and times == sorted(times) and times[-1] <= r["decision"]
    return list(dict.fromkeys(times))


def event_rows(path, selected):
    """Keep chronological states, never substitute a final line for an earlier one."""
    keys = {r["setup"].encode(): cut for r, cat in selected.values() for cut in [schedule(r, cat)[-1]]}
    result = {k.decode(): [] for k in keys}
    with path.open("rb") as f:
        names = next(f).decode("utf-8-sig").strip().split(";")
        for line in f:
            key = line.split(b";", 5)[4].strip(b'"')
            if key not in keys:
                continue
            obs = dict(zip(names, next(csv.reader([line.decode()], delimiter=";")), strict=True))
            if obs["event_at"] <= keys[key] and obs["event_type"] in {
                    "LOWER_STRUCTURE_CONFIRMED", "LOWER_STRUCTURE_LOST", "WAVE2_EXTREME", "SIGNAL",
                    "WAVE1_PEAK_CONFIRMED", "WAVE1_EXTENDED_CONFIRMED", "FIB_TOUCH"}:
                result[key.decode()].append(obs)
    return result


def pack(bars, lo, hi, base, cutoff):
    assert hi >= lo and bars.k[hi] <= cutoff and bars.t[hi] + bars.period <= cutoff
    return [[int(series[i]) - base for series in (bars.o, bars.h, bars.l, bars.c)]
            + [int(i > lo and bars.t[i]-bars.t[i-1] > bars.period)] for i in range(lo, hi+1)]


def snapshot(r, cutoff, events, m, u):
    t, ready = epoch(cutoff), epoch(r["ready2"])
    peak, extreme = epoch(r["peak_bar"]), epoch(r["w2_bar"])
    d = 1 if r["side"] == "LONG" else -1
    w, p = int(r["w2_pt"]), int(r["peak_pt"])
    # There is no selected terminal price, result, or future bar in a frame.
    timeline = [e for e in events if e["event_at"] <= cutoff]
    assert all(r[c] <= cutoff for c in ("origin_known", "break_anchor_seen", "break_known",
                                         "peak_known", "w2_seen", "fib_seen", "w2_swing", "ready2"))
    live = signal = peak_event = w2 = fib = None
    for e in timeline:
        kind = e["event_type"]
        if kind in ("WAVE1_PEAK_CONFIRMED", "WAVE1_EXTENDED_CONFIRMED"):
            peak_event, w2, live, fib = e, None, None, None
        elif kind == "WAVE2_EXTREME":
            w2 = e
        elif kind == "FIB_TOUCH":
            fib = e
        elif kind == "LOWER_STRUCTURE_LOST":
            live = None
        elif kind == "LOWER_STRUCTURE_CONFIRMED":
            live = e
        elif kind == "SIGNAL":
            signal = e
    assert peak_event["wave1_peak_time"] == r["peak_bar"] and peak_event["event_at"] == r["peak_known"]
    assert w2["wave2_extreme_time"] == r["w2_bar"] and w2["event_at"] == r["w2_seen"]
    assert fib["event_at"] == r["fib_seen"] and pts(w2["wave2_extreme_price"]) == w
    assert pts(peak_event["wave1_peak_price"]) == p
    j = m.idx(extreme)
    assert m.confirmed(j, -d, t) == epoch(r["w2_swing"])
    assert u.confirmed(u.idx(peak), d, t) == epoch(r["peak_known"])
    assert t >= ready == max(epoch(r[k]) for k in ["w2_swing", "w2_seen", "fib_seen"])
    end = m.k.searchsorted(t, side="right")-1
    if cutoff == r["decision"]:
        assert m.t[end] == epoch(r["trigger_bar"]) and m.c[end] == int(r["close_pt"])
    assert m.k[end] == t
    # Where multiple M1 bars match the M5 extreme, highlight the entire M5 bar.
    lo = max(0, m.t.searchsorted(peak)-5)
    ulo = max(0, u.idx(min(epoch(r["origin"]), epoch(r["break_anchor"])))-6)
    uend = u.k.searchsorted(t, side="right")-1
    window = slice(m.t.searchsorted(peak), m.t.searchsorted(peak+300))
    assert (d * m.price(window, d)).max() == d * p
    def band(bars, start, price, source, known):
        # marker on source candle, horizontal segment from first eligible bar
        limit = end if bars is m else uend
        prefix = bars.t[start:limit+1]
        return [int(price-w), int(bars.idx(source)-start),
                int(prefix.searchsorted(known)), bool(known <= bars.t[limit])]
    prior = m.prior(peak+300, j, d)
    compare = active = None
    if prior is not None:
        assert m.confirmed(prior, d, ready) and stamp(m.t[prior]) == r["prior_bar"]
        assert m.price(prior, d) == int(r["prior_pt"])
        compare = band(m, lo, m.price(prior, d), m.t[prior], ready)
    else:
        assert not r["prior_pt"]
    if live:
        assert live["lower_wave2_time"] == r["w2_bar"] and live["wave1_peak_time"] == r["peak_bar"]
        simple = live["lower_recognition"] == "SIMPLE_REACTION_BREAK"
        times = [int(q) for q in live["lower_pivot_times"].split("|")]
        prices = [pts(q) for q in live["lower_pivot_prices"].split("|")]
        born = epoch(live["event_at"])
        for tm, pr, sign in zip(times, prices, [-d,d] if simple else [1,1,-1,-1], strict=True):
            i = m.idx(tm)
            assert m.confirmed(i, sign, born) and m.price(i, sign) == pr
        slot = 1 if simple or d > 0 else 3
        assert prices[slot] == pts(live["trigger_line_price"])
        active = band(m, lo, prices[slot], times[slot], born)
    # SL is a plan at SIGNAL, never a fill or a backfilled stop.
    sl = None
    if signal:
        assert signal["event_at"] == cutoff and live and active[3]
        assert pts(signal["sl_price"]) == int(r["sl_pt"])
        assert active[0] == int(r["line_pt"])-w
        sl = int(r["sl_pt"])-w
    if cutoff == r["decision"]:
        assert signal
    if cutoff == r["fresh_prior"]:
        assert compare and compare[3] and m.t[end] == epoch(r["fresh_prior_bar"])
        assert d*(m.c[end]-w-compare[0]) > 0 >= d*(m.c[end-1]-w-compare[0])
    origin = int(r["origin_pt"])-w
    frame = dict(upper=pack(u, ulo, uend, w, t), lower=pack(m, lo, end, w, t),
                 origin=[origin, int(u.idx(epoch(r["origin"]))-ulo)],
                 peak=[p-w, int(u.idx(peak)-ulo)],
                 reference=band(u, ulo, int(r["break_pt"]), epoch(r["break_anchor"]), epoch(r["break_anchor_seen"])),
                 top=band(m, lo, p, peak, epoch(r["peak_known"])),
                 low=band(m, lo, w, extreme, epoch(r["w2_seen"])),
                 compare=compare, active=active, sl=sl, elapsed=t-ready)
    evidence = dict(cutoff=cutoff, last_m1=stamp(m.t[end]), last_m5=stamp(u.t[uend]),
                    ready=r["ready2"], line_source=stamp(times[slot]) if live else "",
                    line_known=live["event_at"] if live else "", prior_source=r["prior_bar"],
                    plan_observed=int(sl is not None))
    return frame, evidence


def template(deck, priority):
    source = Path(__file__).with_name("wataame_review.template.html").read_text(encoding="utf8")
    contents = dict(deck=deck, priority=priority, labels=LABELS, depth=DEPTH, fields=FIELDS)
    return source.replace("__FRAMES__", json.dumps(contents, ensure_ascii=False, separators=(",", ":")))


def build(logs, out):
    selected, focus, counts = select()
    paths = []
    for line in (SOURCE / "inputs.sha256").read_text().splitlines()[:3]:
        expected, filename = line.split()
        path = logs / filename
        with path.open("rb") as fp:
            assert hashlib.file_digest(fp, "sha256").hexdigest() == expected, filename
        paths.append(path)
    m, u = Bars(paths[0], 60), Bars(paths[1], 300)
    events = event_rows(paths[2], selected)
    deck, audit, key, blank = {}, [], [], []
    for name, (r, cat) in selected.items():
        frames = []
        for num, cutoff in enumerate(schedule(r, cat), 1):
            snap, proof = snapshot(r, cutoff, events[r["setup"]], m, u)
            frames.append(snap)
            audit.append(dict(case=name, step=num, **proof))
            blank.append(dict(case=name, step=num))
        deck[name] = dict(buy=r["side"] == "LONG", frames=frames)
        key.append(dict(case=name, priority=focus.index(name)+1 if name in focus else "",
                        group=cat, **{field:r[field] for field in ("setup","period","side","method","kind","tick_window")}))
    out.mkdir(exist_ok=True, parents=True)
    write(out/"population.csv", counts)
    write(out/"selection.csv", key)
    write(out/"timeline.csv", audit)
    write(out/"blank.csv", blank, FIELDS)
    (out/"review.html").write_text(template(deck, focus), encoding="utf8", newline="\n")
    verify(out)


def verify(out):
    """Check anonymity, schedules and selection without machine-local logs."""
    chosen, fast, counts = select()
    html = (out/"review.html").read_text(encoding="utf8")
    payload = json.loads(html.split('id="frames">', 1)[1].split("</script>", 1)[0])
    assert payload["priority"] == fast and list(payload["deck"]) == list(chosen)
    assert payload["labels"] == LABELS and payload["depth"] == DEPTH and payload["fields"] == FIELDS
    assert not re.search(r"W33_|202[3456][./-]|net_r|realized|profit|setup_id|tp_price|<script src|https?://", html, re.I)
    assert read(out/"population.csv") == [{k:str(v) for k,v in row.items()} for row in counts]
    audit, blank = read(out/"timeline.csv"), read(out/"blank.csv")
    assert len(audit) == len(blank) == 143
    keys = read(out/"selection.csv")
    assert len(keys) == len(chosen) == 60
    length = 0
    for key, (name, (r, cat)) in zip(keys, chosen.items(), strict=True):
        assert key["case"] == name and key["group"] == cat and key["setup"] == r["setup"]
        assert key["priority"] == (str(fast.index(name)+1) if name in fast else "")
        case = payload["deck"][name]
        assert set(case) == {"buy","frames"} and case["buy"] == (r["side"]=="LONG")
        previous = None
        for i, (snap, cut) in enumerate(zip(case["frames"], schedule(r,cat), strict=True),1):
            row, answer = audit[length], blank[length]
            length += 1
            assert row["case"] == answer["case"] == name and str(i) == answer["step"] == row["step"]
            assert not any(answer[label] for label in FIELDS[2:])
            assert row["cutoff"] == cut and row["ready"] <= cut and row["line_known"] <= cut
            assert epoch(row["last_m1"])+60 <= epoch(cut) and epoch(row["last_m5"])+300 <= epoch(cut)
            assert set(snap) == set("upper lower origin peak reference top low compare active sl elapsed".split())
            assert snap["elapsed"] == epoch(cut)-epoch(r["ready2"])
            assert snap["sl"] == (int(r["sl_pt"])-int(r["w2_pt"]) if cat!="early" and cut==r["decision"] else None)
            assert int(row["plan_observed"]) == int(snap["sl"] is not None)
            assert (snap["active"] is None) == (row["line_known"] == "")
            for series in ("lower","upper"):
                candles = snap[series]
                assert candles and all(len(bar)==5 and all(type(x) is int for x in bar) for bar in candles)
                if previous:
                    assert candles[:len(previous[series])] == previous[series]
            for field in ("compare", "active", "low", "top", "reference"):
                ln = snap[field]
                if ln:
                    n = len(snap["upper" if field=="reference" else "lower"])
                    assert 0 <= ln[1] < ln[2] <= n and type(ln[3]) is bool
                    assert ln[3] == (ln[2] < n)
            if snap["active"]:
                assert snap["active"][3] == (row["line_known"] <= row["last_m1"])
            if snap["compare"]:
                assert snap["compare"][3] == (row["ready"] <= row["last_m1"])
            previous = snap
    print("PASS: 60 cases, 143 prefix snapshots, 6 quick picks, anonymous deck and blank responses.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--logs", type=Path)
    cli.add_argument("--out", type=Path, default=OUT)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.verify:
        verify(args.out)
    else:
        if args.out.resolve() != OUT.resolve() and args.out.exists() and any(args.out.iterdir()):
            raise RuntimeError("Select an empty output directory")
        build(args.logs or Path(os.environ["APPDATA"])/"MetaQuotes/Terminal/Common/Files", args.out)
