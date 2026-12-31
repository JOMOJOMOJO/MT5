"""R19-A allowlist. Hash repository text independent of checkout newlines."""
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUNS = ROOT / "reports/backtest/runs"
CURRENT = RUNS / "wave33_wataame_h1_01/w33both_935a8e01"
OLD = RUNS / "wave33_current_v207_3y/w33_3y_20261206_045802_d01a2"
PROBE = OLD / "apex_after_1r"
QA = ROOT / "reports/qa/w33_wataame_extension_19"
CLOCK = QA.parent / "w33_wataame_entry_06/cases.csv"


def log(run, kind):
    return run / f"{run.name}_{kind}.csv"


def fingerprint():
    paths = [CLOCK, PROBE / "native_quotes.csv", PROBE / "winners.csv",
             PROBE / "probe_public.ini", ROOT / "mql/Experts/Wave33ApexQuoteProbe.mq5",
             ROOT / "mql/Experts/Wave33Current.mq5",
             ROOT / "mql/Include/Wave33Visual/CurrentCapExecution.mqh",
             ROOT / "tools/wave33_continuation/apex_after_one_r.py"]
    for run in CURRENT, OLD:
        paths.extend([run / "inputs.set", run / "tester_public.ini"])
        paths.extend(log(run, k) for k in ("wave1_cap", "relative_cost_risk", "raw_deals"))
    return "".join(sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                   + "  " + p.relative_to(ROOT).as_posix() + "\n" for p in sorted(paths))


if __name__ == "__main__":
    print(fingerprint(), end="")
