"""Preregistered public source and artificial input fingerprints, LF canonical."""
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from fixtures import cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
QA = ROOT / "reports/qa/w33_wataame_stop_23"
EA = ROOT / "mql/Experts/Wave33Current.mq5"
CONFIG = ROOT / ("reports/backtest/runs/wave33_wataame_h1_01/"
                 "w33both_935a8e01/w33both_935a8e01_config.csv")
SPEC = dict(symbol="XAUUSD+", point="0.01", tick_size="0.01", stops_level="20",
            freeze_level="0", sl_extra_points="10.0")


def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"))


def manifest():
    for path in (EA, ROOT / "mql/Include/Wave33Visual/RewardRatioTests.mqh",
                 ROOT / "knowledge/experiments/2027-01-01-wataame-ratio.md",
                 HERE / "fixtures.py", HERE / "scope23.py", QA / "PLAN.md"):
        yield digest(path.read_text(encoding="utf-8-sig")) + "  " + path.relative_to(ROOT).as_posix()
    rows = [line.split(";", 1) for line in CONFIG.read_text(encoding="utf-8-sig").splitlines()
            if line.partition(";")[0] in SPEC]
    if len(rows) != len(SPEC) or dict(rows) != SPEC:
        raise ValueError("saved specification changed")
    yield digest(canonical(dict(rows))) + "  " + CONFIG.relative_to(ROOT).as_posix() + "#six-fields"
    yield digest(canonical([(g, asdict(c)) for g, c in cases()])) + "  synthetic-expanded"


if __name__ == "__main__":
    print("\n".join(manifest()))
