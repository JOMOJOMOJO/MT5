"""Text fingerprints use UTF-8 without BOM and LF."""
from pathlib import Path
from hashlib import sha256
from dataclasses import asdict
import json

from fixtures import cases

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
QA = ROOT / "reports/qa/w33_wataame_unsent_25"
EA = ROOT / "mql/Experts/Wave33Current.mq5"
INC = ROOT / "mql/Include/Wave33Visual"
ENGINE = INC / "OppositeConflictEngine.mqh"


def digest(s):
    return sha256(s.encode("utf-8")).hexdigest()


def manifest():
    for path in (QA/"PLAN.md", HERE/"fixtures.py", HERE/"scope25.py", EA, ENGINE,
                 ROOT/"mql/Experts/Wave33MaturityOneR.mq5", ROOT/"mql/Experts/Wave33BothOneR.mq5",
                 *(INC/(name + ".mqh") for name in ("CurrentCapExecution", "ConnectedWave",
                   "ConnectedPair", "OppositeConflict", "Wave1StructuralBreak"))):
        yield digest(path.read_text(encoding="utf-8-sig")) + "  " + path.relative_to(ROOT).as_posix()
    yield digest(json.dumps([asdict(x) for x in cases()], sort_keys=True)) + "  synthetic-only"


if __name__ == "__main__":
    print("\n".join(manifest()))
