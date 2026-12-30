"""Freeze the six-field cohort without loading any owner's future."""
import sys
from pathlib import Path
from collections import Counter
from decimal import Decimal as D
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/"added_qa"
sys.path.insert(0,str(OLD))
import cohort as c
from cohort import ARMS,LANES,check,epoch,read,write,digest,sha,ROOT,MODEL
from trial import sealed
OUT=ROOT/"reports/qa/w33_wataame_shadow_14"
LOCAL=OUT/"local"
STAGES={"pre_peak","line_known","waiting","extending"}


def manifest():
    sealed()
    files=[OUT/"PLAN.md",HERE/"contract.py",LANES/"inputs.csv",LANES/"keys.csv",
           LANES/"competition.csv",MODEL/"Ledger.mqh",MODEL/"Wave1StructuralBreak.mqh",
           MODEL/"OppositeConflictEngine.mqh",*sorted(OLD.glob("*.py")),
           *sorted(c.OUT.glob("*.csv"))]
    for module,names in (("replay_qa","engine compare tape"),("confirmed_qa","phases judge")):
        files.extend(HERE.parent/module/(n+".py") for n in names.split())
    return [dict(file=p.relative_to(ROOT).as_posix(),sha=digest(p.read_text(encoding="utf8"))) for p in files]


def flags():
    out={}
    with (LANES/"competition.csv").open("rb") as f:
        next(f)
        for b in f:
            parts=b.split(b",",12)
            idx=parts[0].decode(),parts[3].decode()
            check(idx not in out,"duplicate status")
            out[idx]=parts[11].decode()
    return out


def identity(r):
    return r["side"],r["origin"],D(r["price"]),r["level_time"],D(r["level"]),r["bar"]


def select():
    pos=flags()
    rows=[]
    for r in read(LANES/"keys.csv"):
        k=r["key"]
        if pos.get(("inside",k)) not in STAGES:
            continue
        check(all(r[a]==c.SAME and pos[a,k] in STAGES for a in ARMS),"membership")
        rows.append({f:r[f] for f in ("key","side","origin","price","level_time","level","bar","seen")})
    check(len(rows)==len({x["key"] for x in rows})==len(set(map(identity,rows)))==175,"scope")
    check(Counter(year(x) for x in rows)=={2024:64,2025:64,2026:47} and
          Counter(r["side"] for r in rows)=={"LONG":112,"SHORT":63},"strata")
    return rows


def year(r):
    return int(r["seen"][:4])+int(r["seen"][5:7]=="12")


def guard():
    check(read(OUT/"contract.csv")==manifest(),"input drift")
    check(sha(LOCAL/"keys.csv")==read(OUT/"scope.csv")[0]["sha"],"key drift")


def freeze():
    sources=manifest()
    rows=select()
    write(LOCAL,"keys",rows)
    write(OUT,"contract",sources)
    write(OUT,"scope",[dict(n=len(rows),sha=sha(LOCAL/"keys.csv"))])
    print("Scope:",len(rows),"Hash references:",len(sources))


if __name__=="__main__":
    freeze()
