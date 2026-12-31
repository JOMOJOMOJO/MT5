"""Fingerprints only, no history."""
from hashlib import sha256
import json
from pathlib import Path

from series import PATHS, minutes

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
QA = ROOT / "reports/qa/w33_wataame_abc_26"
INC = ROOT / "mql/Include/Wave33Visual"
REPLAY = HERE.parent/"replay_qa"/"engine.py"


def digest(s):
    return sha256(s.encode("utf-8")).hexdigest()


def manifest():
    for path in (QA/"PLAN.md", HERE/"series.py", HERE/"scope26.py", REPLAY,
                 ROOT/"mql/Experts/Wave33Current.mq5",
                 *(INC/(name+".mqh") for name in ("OppositeConflictEngine",
                   "ConnectedWave", "ConnectedPair", "OppositeConflict", "Wave1StructuralBreak"))):
        yield digest(path.read_text(encoding="utf-8-sig"))+"  "+path.relative_to(ROOT).as_posix()
    for name in PATHS:
        for d in (1,-1):
            yield digest(json.dumps(list(minutes(name,d))))+f"  artificial-{name}-{d}"


if __name__ == "__main__":
    print("\n".join(manifest()))
