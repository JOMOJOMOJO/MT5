"""Lock R16-A inputs. Selection is separate from the observation loop."""
from collections import Counter
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
PRE=HERE.parent/"reaction_qa"
sys.path.insert(0,str(PRE))
import scope15 as old
from scope15 import ROOT,read,write,sha,digest,check,guard
OUT=ROOT/"reports/qa/w33_wataame_readiness_16"
LOCAL=OUT/"local"
BASE=old.LOCAL
TARGET={"all":1846,"floor":674,"other_room":204,"filled":524,"expired":226,
        "A":171,"H1":47,"main":637,"control":136}


def manifest():
    guard()
    paths=[OUT/"PLAN.md",HERE/"scope16.py",*sorted(PRE.glob("*.py")),
           *sorted(old.OUT.glob("*.csv"))]
    rows=[dict(source=p.relative_to(ROOT).as_posix(),mode="lf",sha=digest(p.read_text(encoding="utf8"))) for p in paths]
    for file in ("seeds.csv","reference.csv","first.csv","diagnosis.csv","projection.jsonl"):
        rows.append(dict(source=file,mode="private",sha=sha(BASE/file)))
    rows.extend(dict(source=r["source"],mode="archive",sha=r["sha"]) for r in read(old.OUT/"manifest.csv")
                if r["mode"]=="raw")
    return rows


def cohort():
    group=Counter()
    fixed=[]
    for r in read(BASE/"diagnosis.csv"):
        g=r["kind"]
        if g=="room":
            g="floor" if r["stage"]=="floor" else "other_room"
        group.update(["all",g])
        focus=""
        if r["initial"] in ("lt","no_reward","invalid_risk") and g in ("floor","filled"):
            focus="main" if g=="floor" else "control"
            group[focus]+=1
        fixed.append(dict(key=r["key"],group=g,focus=focus))
    check(group==TARGET and len(set(r["key"] for r in fixed))==1846,"cohort")
    return sorted(fixed,key=lambda x:x["key"])


def freeze():
    from project import sealed
    sealed()
    write(OUT,"manifest",manifest())
    rows=cohort()
    write(LOCAL,"labels",rows)
    write(OUT,"scope",[dict(sha=sha(LOCAL/"labels.csv"),**TARGET)])
    print(TARGET)


def validate():
    check(read(OUT/"manifest.csv")==manifest(),"manifest drift")
    check(sha(LOCAL/"labels.csv")==read(OUT/"scope.csv")[0]["sha"],"labels drift")


if __name__=="__main__":
    freeze()
