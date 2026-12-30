"""Protocol for a single, offline replay. Names are relative to the repository."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
QA = HERE.parent / "replay_qa"
sys.path.insert(0, str(QA))
from controls import (ROOT, LANES, REPORT, TAG, sha, read, output, epoch,
                      controls, check, source)
from tape import Start, load

OUT = ROOT/"reports/qa/w33_wataame_replay_10"
BASE = "c1f5b36f7c1347e68a1bbe9cbe41ff7fa14b491e"
STATUSES = ("EXACT","MISMATCH","MISSING_INPUT","MISSING_REFERENCE","UNTERMINATED","REPLAY_ERROR")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def encode(data):
    return json.dumps(data, ensure_ascii=True, separators=(",",":"), sort_keys=True)


def protocol():
    rows = []
    for path in [QA/f for f in ("engine.py","controls.py","compare.py","gate.py","tape.py")] + [
            REPORT/"selection.csv", REPORT/"coverage.csv", REPORT/"upper_only.csv", REPORT/"gaps.csv",
            LANES/"keys.csv", LANES/"inputs.csv", OUT/"PLAN.md", OUT/"ids.csv"]:
        data=path.read_text(encoding="utf-8")
        rows.append(dict(input=path.relative_to(ROOT).as_posix(),encoding="utf8_lf",sha256=digest(data)))
    record, = [r for r in read(LANES/"inputs.csv") if r["tag"]==TAG]
    for col in ("upper_bars","lower_bars","events"):
        rows.append(dict(input=f"{TAG}_{col}.csv",encoding="raw",sha256=record[col]))
    return rows


def lock():
    old={r["key"] for r in read(REPORT/"selection.csv")}
    ids=[]
    for r in controls().values():
        ids.append({k:r[k] for k in ("key","side","origin","price","bar","seen")} |
                   {"cohort":"prior" if r["key"] in old else "new"})
    check(len(ids)==len({x["key"] for x in ids})==len({x["bar"] for x in ids})==3109,"ambiguous")
    check(Counter(x["cohort"] for x in ids)=={"prior":158,"new":2951},"coverage")
    for name in ("lower_bars","upper_bars","events"):
        source(name)  # validate byte hashes, do not parse the event ledger
    output(OUT,"ids",ids)
    output(OUT,"inputs",protocol())


def roster():
    check(read(OUT/"inputs.csv")==protocol(),"protocol changed")
    ids=read(OUT/"ids.csv")
    check(len(ids)==len({r["key"] for r in ids})==3109,"denominator")
    return {r["key"]:r for r in ids}


def initial(r):
    return Start(1 if r["side"]=="LONG" else -1,epoch(r["origin"]),float(r["price"]),
                 epoch(r["bar"]),epoch(r["seen"]))


def windows(ids):
    starts={k:initial(r) for k,r in ids.items()}
    windows,counts,missing,gaps=load(starts)
    for name,rows in (("coverage",counts),("upper_only",missing),("gaps",gaps)):
        output(None,name,rows)
    return starts,windows


def cohort(r):
    return int(r["seen"][:4])+int(r["seen"][5:7]=="12"),r["side"]


def seal(folder, name, names):
    output(folder,name,[dict(file=f,sha256=sha(folder/f)) for f in names])


def verify(folder,name):
    for r in read(folder/(name+".csv")):
        check(sha(folder/r["file"])==r["sha256"],r["file"])


if __name__=="__main__":
    lock()
