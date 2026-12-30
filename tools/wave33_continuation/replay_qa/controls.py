"""Selection and adjudication side. The replay module never imports this module."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import io
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/qa/w33_wataame_replay_09"
LANES = ROOT / "reports/backtest/analysis/wave33_wataame_lanes_08"
CLOCK = ROOT / "reports/qa/w33_wataame_entry_06"
SEED = "330909"
TAG = "w33both_935a8e01"
NORMAL = {"TRADE", "WAVE1_ROOM_TOO_SMALL", "W2_LATE_WEAK", "W1_BEYOND_H1_INSIDE",
          "FIB_CLOSE_TOO_DEEP", "INITIAL_MOVE_MISSED", "WAVE1_ORIGIN_BROKEN",
          "TIMEOUT", "TIMEOUT|NO_LOWER_REVERSAL"}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def source(name):
    check(name in ("events", "upper_bars", "lower_bars"), name)
    path = Path(os.environ.get("W33_REPLAY_LOGS",
                str(Path(os.environ.get("APPDATA", "")) / "MetaQuotes/Terminal/Common/Files")))
    path = path / f"{TAG}_{name}.csv"
    ref, = [r for r in read(LANES/"inputs.csv") if r["tag"] == TAG]
    check(sha(path) == ref[name], f"STOP: {name} hash mismatch")
    return path


def output(folder, name, results, fields=None):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=fields or list(results[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(results)
    path = (folder or REPORT) / (name+".csv")
    if folder:
        folder.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf8", newline="") as fp:
            fp.write(stream.getvalue())
    else:
        check(path.read_text(encoding="utf8") == stream.getvalue(), f"mismatch: {name}")


def epoch(s):
    return int(datetime.fromisoformat(s.replace(".", "-")).replace(tzinfo=timezone.utc).timestamp())


def controls():
    result = {}
    for r in read(LANES/"keys.csv"):
        if r["inside"] not in NORMAL:
            continue
        sid = f"W33_XAUUSD+_5_1_{r['side']}_{epoch(r['bar'])}_{int(r['key'][1:])}"
        result[sid] = r
    check(len(result) == 3109, "control count")
    return result


def evidence(sids, types):
    check(set(sids) <= controls().keys(), "non-control ID")
    allowed = {s.encode() for s in sids}
    kinds = {t.encode() for t in types}
    with source("events").open("rb") as f:
        head = next(f).decode("utf-8-sig").strip().split(";")
        for n, b in enumerate(f, 2):
            if b.split(b";", 2)[1].strip(b'"') not in kinds:
                continue
            vals = next(csv.reader([b.decode()], delimiter=";", strict=True))
            check(len(vals) == len(head), n)
            if vals[4].encode() in allowed:
                yield n, dict(zip(head, vals))


def rank(key):
    return hashlib.sha256(f"{SEED}|{key}".encode()).hexdigest()


def freeze():
    records = controls()
    info = {}
    ended = set()
    for n, r in evidence(records, {"WAVE1_BREAK","WAVE1_EXTENSION_STARTED","LOWER_STRUCTURE_LOST",
                                   "SIGNAL","INVALIDATE"}):
        sid, kind = r["setup_id"], r["event_type"]
        k = records[sid]
        if sid in ended:
            continue
        if kind == "WAVE1_BREAK":
            check(sid not in info, n)
            values = ("direction","wave1_start_time","upper_break_level_time","upper_break_bar_time","event_at")
            check([r[j] for j in values] == [k[j] for j in ("side","origin","level_time","bar","seen")]
                  and float(r["wave1_start_price"]) == float(k["price"])
                  and float(r["upper_break_level"]) == float(k["level"]), n)
            info[sid] = dict(key=k["key"], sid=sid, year=int(k["seen"][:4])+int(k["seen"][5:7]=="12"),
                             side=k["side"], extension=0, loss=0, coincident=0)
        elif kind in ("SIGNAL", "INVALIDATE"):
            ended.add(sid)
            t = r["trigger_bar_time"] if kind == "SIGNAL" else r["first_progress_bar_time"]
            info[sid].update(end=kind if kind=="SIGNAL" else k["inside"],
                             mode=r["lower_recognition"], coincident=int(bool(t) and (epoch(t)+60)%300==0))
        else:
            info[sid]["extension" if kind=="WAVE1_EXTENSION_STARTED" else "loss"] = 1
    check(ended == records.keys(), "missing terminal")
    check(sum(v["end"]=="SIGNAL" for v in info.values())==1620, "signal coverage")
    flags = defaultdict(list)
    lag = [r for r in read(CLOCK/"cases.csv") if int(r["lag_s"])]
    check(len(lag)==21 and sum(r["kind"]=="expired" for r in lag)==3, "lags")
    for r in lag:
        flags[r["setup"]].append("lag"+r["lag_s"])
    for r in read(CLOCK/"exceptions.csv"):
        flags[r["setup"]].append("switch")
    prior, = [s for s,v in info.items() if v["key"]=="K2638"]
    flags[prior].append("release")
    strata = defaultdict(list)
    for sid,v in info.items():
        strata[v["year"],v["side"]].append(sid)
    selected = []
    order = lambda s: rank(info[s]["key"])
    for label, group in sorted(strata.items()):
        for attr in ("extension","loss","coincident"):
            flags[min((s for s in group if info[s][attr]),key=order)].append(attr)
        buckets = defaultdict(list)
        for s in sorted(group,key=order):
            if s not in flags:
                v = info[s]
                buckets["|".join(str(v[j]) for j in ("end","extension","mode"))].append(s)
        sequence = []
        while len(sequence)<20:
            for bucket in sorted(buckets,key=rank):
                if buckets[bucket]:
                    sequence.append(buckets[bucket].pop(0))
        for i,s in enumerate(sequence[:20]):
            selected.append(dict(**info[s],group="dev" if i%2==0 else "comparison",why="sample"))
    for s in sorted(flags,key=order):
        selected.append(dict(**info[s],group="edge",why="|".join(flags[s])))
    check(len({r["sid"] for r in selected})==len(selected)==120+len(flags), "overlap")
    return selected


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",type=Path)
    table = freeze()
    print(Counter(r["group"] for r in table))
    output(parser.parse_args().out,"selection",table)
