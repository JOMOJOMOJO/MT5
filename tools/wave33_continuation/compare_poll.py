"""Compare two completed symmetric tester runs without starting MT5."""
import argparse
import json
import re
from pathlib import Path

from apex_after_one_r import COMMON, ROOT
from native_ema import native, sha

RUNS = ROOT / "reports/backtest/runs/wave33_symmetric_20261229"


def audit(tag):
    if not re.fullmatch(r"w33both_[0-9a-f]{8}", tag):
        raise ValueError("unexpected run tag")
    run = RUNS / tag
    job = json.loads((run / "job.json").read_text(encoding="utf-8-sig"))
    if job["tag"] != tag or job["report"] != tag + ".htm":
        raise ValueError("wrong report")
    runtime = Path(job["runtime"])
    inputs = run / "inputs.set"
    if sha(inputs) != job["preset_sha256"] or sha(runtime / "MQL5/Profiles/Tester" / (tag + ".set")) != sha(inputs):
        raise ValueError("tester inputs changed")
    ini = (run / "tester_public.ini").read_text(encoding="utf-8-sig")
    expert = re.search(r"^Expert=(.+)$", ini, re.M)[1]
    if sha(runtime / "MQL5/Experts" / expert) != job["ex5_sha256"]:
        raise ValueError("tester binary changed")
    settings = (ini.replace("Expert=" + expert, "Expert=<build>").replace(tag, "<run>"),
                inputs.read_text(encoding="utf-8-sig").replace(tag, "<run>"))
    summary, deals = native(runtime / job["report"])
    summary.pop("html_sha256")
    if not deals or summary["count"] <= 0:
        raise ValueError("empty test")
    # Same start/end markers in both builds. Avoid time spent launching or logging in.
    start = (COMMON / (tag + "_lower_bars.csv")).stat().st_ctime_ns
    end = (COMMON / (tag + "_events.csv")).stat().st_mtime_ns
    if end <= start:
        raise ValueError("invalid local file timestamps")
    return settings, summary, deals, (end - start) / 1e9


def compare(base, new):
    if base == new:
        raise ValueError("distinct builds required")
    left, right = audit(base), audit(new)
    for label, a, b in zip(("settings", "native summary", "native deals"), left, right):
        if a != b:
            raise ValueError(label + " differ")
    checked = []
    for key in ("raw_deals", "events", "upper_bars", "lower_bars", "chop", "context", "htf_structure"):
        a, b = (COMMON / f"{tag}_{key}.csv" for tag in (base, new))
        if not a.stat().st_size or sha(a) != sha(b):
            raise ValueError(key + " CSV mismatch")
        checked.append(key)
    return dict(baseline=base, candidate=new, native=left[1], identical_csv=checked,
                ledger_seconds=[round(left[3], 3), round(right[3], 3)],
                ledger_speedup=round(left[3] / right[3], 4))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate")
    parser.add_argument("--base", default="w33both_8560fc01")
    args = parser.parse_args()
    print(json.dumps(compare(args.base, args.candidate), ensure_ascii=False, indent=2))
