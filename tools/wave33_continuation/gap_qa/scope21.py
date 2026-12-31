"""Pin offline inputs as LF text and the expanded in-memory test vector."""
from hashlib import sha256
from pathlib import Path

from fixtures import digest, suite

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
QA=ROOT/"reports/qa/w33_wataame_gap_21"


def manifest():
    paths=[HERE/"fixtures.py",QA/"PLAN.md",ROOT/"mql/Include/Wave33Visual/EntryObserver.mqh",
           HERE.parent/"observer_qa/compare.py",QA.parent/"w33_wataame_recovery_20/PLAN.md",
           QA.parent/"w33_wataame_evidence_18/README.md",QA.parent/"w33_wataame_aggregation_17/README.md"]
    return "".join(sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()+"  "+
                   p.relative_to(ROOT).as_posix()+"\n" for p in paths)+digest(suite())+"  synthetic-expanded\n"


if __name__=="__main__":
    print(manifest(),end="")
