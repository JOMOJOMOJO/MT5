"""R17 archive allow-list. No runtime, account or fresh history access."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"replay_qa"))
from controls import ROOT,check,epoch,output,read,sha,source
QA=ROOT/"reports/qa"
OUT=QA/"w33_wataame_aggregation_17"
LOCAL=OUT/"local"
START=epoch("2023-12-01")
END=epoch("2026-12-01")
YEARS={y:(epoch(f"{y-1}-12-01"),epoch(f"{y}-12-01")) for y in (2024,2025,2026)}
N={60:1060213,300:212386}


def inventory():
    result=[]
    def pin(p,name,expected=None):
        h=sha(p)
        check(expected is None or h==expected,"archive drift "+name)
        result.append(dict(source=name,sha=h))
    for tf,k in ((60,"lower_bars"),(300,"upper_bars")):
        p=source(k)
        pin(p,p.name,next(r["sha"] for r in read(QA/"w33_wataame_readiness_16/manifest.csv")
                          if r["source"]==p.name))
    for p in (OUT/"PLAN.md",HERE/"scope17.py",HERE.parent/"replay_qa/controls.py"):
        import hashlib
        result.append(dict(source=p.name,sha=hashlib.sha256(p.read_text(encoding="utf8").encode()).hexdigest()))
    r13=QA/"w33_wataame_added_13"
    rows=read(r13/"seal.csv")
    check(sum(int(r["n"]) for r in rows)==16142,"13")
    for r in rows:
        for k in ("dual","solo","context"):
            name=r["arm"]+"_"+k+".jsonl"
            pin(r13/"local"/name,"13/"+name,r[k+"_sha"])
        if r["arm"]=="inside":
            check(int(r["n"])==4035,"inside")
            pin(QA/"w33_wataame_confirmed_12/local/sealed.jsonl","12/sealed",r["dual_sha"])
    for folder,name,n in (("shadow_14","shadow",175),("reaction_15","projection",1846),
                          ("readiness_16","observation",1846)):
        p=QA/("w33_wataame_"+folder)
        row,=read(p/"seal.csv")
        check(int(row["n"])==n,folder)
        pin(p/"local"/(name+".jsonl"),folder,row["sha"])
    return result


if __name__=="__main__":
    output(OUT,"manifest",inventory())
    print("Archive and regression hashes passed")
