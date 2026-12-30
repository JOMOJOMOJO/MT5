"""Compare against the first run. Only new ignored local files may be created."""
import argparse
import csv
import subprocess
import sys
from io import StringIO
import contract
from contract import HERE,OUT,LOCAL,read,sha,check,OLD


def confirm(folder,name,rows,fields=None):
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


def gate():
    r=read(OUT/"context.csv")[0]
    check(r["primary"]==r["exit_first"]==r["reference"] and int(r["main_n"])==4035
          and not any(int(r[x]) for x in ("owner_changes","stage_changes","issues")),"context")
    p=read(OUT/"prefix.csv")[0]
    check(int(p["n"])==175 and int(p["diff"])==0 and int(p["cuts"])==int(p["mutated"])+int(p["cut_only"]),"cuts")
    for r in read(OUT/"initial.csv"):
        check(all(v==r["n"] for f,v in r.items() if f not in ("arm","group")),"seed projection")
    for e in read(OUT/"exposure.csv"):
        label=e["group"]
        n=int(e["n"])
        check(not int(e["issues"]),"unresolved")
        if e["scope"]=="all":
            for file in ("endings","room"):
                check(sum(int(r["n"]) for r in read(OUT/(file+".csv")) if r["group"]==label)==n,file)
        else:
            times=[r for r in read(OUT/"timing.csv") if r["group"]==label]
            check(sum(int(r["n"]) for r in times)==n,"signal times")
            check(sum(int(r["n"]) for r in read(OUT/"stages.csv") if
                  r["stage"]=="SIGNAL" and r["group"]==label)==n,"terminals")
            if label=="all":
                check(sum(int(r["n"]) for r in read(OUT/"concurrence.csv"))==n,"ties")
    for r in read(OUT/"samples.csv"):
        check(sum(int(r[f]) for f in ("watch","held","pending","released"))==int(r["n"]),"samples")
    for name in ("whole","additional","prefix"):
        check((contract.c.OUT/(name+".csv")).is_file(),"prior 13")
    print("Aggregate gates passed")


def stage(name):
    sys.path.insert(0,str(HERE))
    contract.write=confirm
    if name=="freeze":
        contract.freeze()
    elif name=="initial":
        import initial
        initial.run()
    elif name=="predict":
        import observe
        if not (LOCAL/"shadow.jsonl").exists():
            observe.predict()
        observe.sealed()
        check(int(read(OUT/"seal.csv")[0]["warm_diff"])==0,"warmup")
    elif name=="cuts":
        import observe
        observe.cuts()
    elif name=="context":
        import contextual
        contextual.observe()
    elif name=="results":
        import tabulate
        import concurrence
        tabulate.summary()
        concurrence.cross()
        import chronology
        chronology.audit()
        gate()
    else:
        raise ValueError(name)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--stage")
    args=parser.parse_args()
    if args.stage:
        stage(args.stage)
    else:
        for script in ([HERE/"test_shadow.py"],[HERE/"test_overlap.py"],[OLD/"reproduce.py","--reuse-cuts"]):
            subprocess.run([sys.executable,"-B",*script],check=True)
        for name in ("freeze","initial","predict","cuts","context","results"):
            subprocess.run([sys.executable,"-B",__file__,"--stage",name],check=True)
            print(name,"verified",flush=True)
