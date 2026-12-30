"""Inputs and output integrity. No cohort or result lookup in the predictor."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/"connected_qa"
sys.path.insert(0,str(OLD))
from protocol import (ROOT, OUT as PRIOR, LANES, MODEL, verify, digest,
                      read, sha, epoch, check, project, write, manifest)
OUT=ROOT/"reports/qa/w33_wataame_confirmed_12"
LOCAL=OUT/"local"
WHY="OPPOSITE_CONFIRMED_W1_CONFLICT"
BLOCK="SIGNAL_CONFLICT_BLOCKED"


def sources():
    verify()
    files=[OUT/"PLAN.md",MODEL/"OppositeConflict.mqh",MODEL/"MaturityFilter.mqh",
           PRIOR/"seal.csv",PRIOR/"total.csv",PRIOR/"assignment_digest.csv",
           *sorted(OLD.glob("*.py"))]
    return manifest()+[dict(file=f.relative_to(ROOT).as_posix(),mode="utf8_lf",
                           sha=digest(f.read_text(encoding="utf8"))) for f in files]


def guard():
    check(sources()==read(OUT/"inputs.csv"),"source drift")


def frozen(names):
    guard()
    hashes={x["file"]:x["sha"] for x in read(OUT/"frozen.csv")}
    for name in names:
        path=(PRIOR if name.startswith("old/") else OUT)/"local"/name.split("/")[-1]
        check(sha(path)==hashes[name],name)


def code():
    return [dict(file=name+".py",sha=digest((HERE/(name+".py")).read_text(encoding="utf8")))
            for name in ("scope","freeze","phases","forecast","test_phases")]


def sealed():
    frozen(["seeds.csv"])
    check(read(OUT/"code.csv")==code(),"prediction code drift")
    check(sha(LOCAL/"sealed.jsonl")==read(OUT/"seal.csv")[0]["sha"],"prediction drift")
