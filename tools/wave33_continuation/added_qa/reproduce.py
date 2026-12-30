"""Replay the four archives without replacing any existing file."""
import argparse
import csv
from io import StringIO
import subprocess
import sys
import cohort
from cohort import HERE,OUT,LOCAL,ARMS,PRELOCAL,check,read,sha


def compare_or_create(folder,name,rows,fields=None):
    path=folder/(name+".csv")
    if folder==LOCAL and not path.exists():
        from controls import output
        output(folder,name,rows,fields)
        return
    buf=StringIO()
    writer=csv.DictWriter(buf,fieldnames=fields or list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    check(path.read_text(encoding="utf8")==buf.getvalue(),"drift "+name)


def stage(name):
    sys.path.insert(0,str(HERE))
    cohort.write=compare_or_create
    if name=="cohort":
        cohort.freeze()
        cohort.guard()
    elif name=="predict":
        import trial
        cohort.guard()
        if not any(LOCAL.glob("*.jsonl")):
            targets=read(LOCAL/"targets.csv")
            rows=[]
            for arm in ("inside","base","A","AB"):
                row=trial.forecast(arm,targets)
                rows.append(row)
                check(str(row["dual_sha"])==read(OUT/"seal.csv")[ARMS.index(arm)]["dual_sha"],arm)
            compare_or_create(OUT,"seal",sorted(rows,key=lambda r:ARMS.index(r["arm"])))
        trial.sealed()
        check(sha(LOCAL/"inside_dual.jsonl")==sha(PRELOCAL/"sealed.jsonl"),"old forecast")
    elif name=="evaluate":
        import evaluate
        evaluate.main()
        import coverage_qa
        coverage_qa.main()
    elif name=="boundary":
        import boundary
        boundary.main()
    elif name=="gate":
        from judge import GOOD
        pop=read(OUT/"population.csv")[0]
        whole=read(OUT/"whole.csv")
        check([r["arm"] for r in whole]==list(ARMS),"conditions")
        for r in whole:
            check(int(r["n"])==int(pop[r["arm"]])==sum(int(r[f]) for f in GOOD),"dual")
        check(all(int(r["ambiguous"])==0 for r in read(OUT/"seal.csv")),"order")
        by_pair=read(OUT/"additional.csv")
        check(sum(int(r["n"]) for r in by_pair)==int(pop["unique"]) and int(pop["repeated"])==0,"cohort")
        prefix=read(OUT/"prefix.csv")
        check(all(int(r["diff"])==0 and int(r["cuts"])>=int(r["altered"])>0 for r in prefix),"cut")
        for kind,mult in (("single",1),("dual",2)):
            check(sum(int(r["cases"]) for r in prefix if r["kind"]==kind)==mult*int(pop["unique"]),"cuts")
        for r in by_pair:
            check(int(r["owners_checked"])==int(r["n"])==int(r["solo_complete"])+int(r["censored"])
                  and not any(int(r[k]) for k in ("unexplained","solo_diff","dual_unknown_or_diff")),"grade")
    else:
        raise ValueError(name)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--stage")
    parser.add_argument("--reuse-cuts",action="store_true")
    args=parser.parse_args()
    if args.stage:
        stage(args.stage)
    else:
        for test in (HERE/"test_arms.py",cohort.PRE/"test_phases.py"):
            subprocess.run([sys.executable,"-B",str(test)],check=True)
        for name in ("cohort","predict","evaluate","boundary","gate"):
            if name=="boundary" and args.reuse_cuts:
                print("reading archived prefix.csv only",flush=True)
                continue
            subprocess.run([sys.executable,"-B",__file__,"--stage",name],check=True)
            print(name,"verified",flush=True)
