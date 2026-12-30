"""Check reports without overwriting them. Only missing local files may be created."""
import argparse
import csv
from io import StringIO
import subprocess
import sys
import scope
from scope import HERE,OUT,LOCAL,check,read,sha,sealed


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
    # scope also registers legacy modules. Resolve this stage from version 12 first.
    sys.path.insert(0,str(HERE))
    scope.write=compare_or_create
    if name=="freeze":
        import freeze
        check(freeze.OUT==OUT,"wrong generation")
        freeze.freeze()
    elif name=="forecast":
        if not (LOCAL/"sealed.jsonl").exists():
            check(not (LOCAL/"cases.jsonl").exists(),"partial seal")
            from forecast import predict
            predict()
        sealed()
        check(sha(LOCAL/"cases.jsonl")==read(OUT/"seal.csv")[0]["cases"],"case drift")
    elif name in ("dev","check"):
        from judge import assess
        assess(name)
    elif name=="lineage":
        from lineage import recover
        recover()
    elif name=="ties":
        from ties import run
        run()
    elif name=="summary":
        from summary import main
        main()
    elif name=="cuts":
        from cuts import main
        main()
    elif name=="gate":
        from judge import passed
        check(passed(read(OUT/"total.csv")),"cohort")
        r=read(OUT/"prefix.csv")[0]
        check(all(int(r[f])==0 for f in ("cut_diff","mutation_diff","deletion_diff")),"prefix")
        check(int(r["seed"])==4035 and int(r["cuts"])==int(r["mutated"])+int(r["cut_only"]),"coverage")
        live=sum(int(a["bars"]) for a in read(OUT/"exposure.csv")
                 if a["flag"]=="both_live" and a["order"]=="sealed")
        from phases import PHASES
        check(all(int(r[f])==live for f in PHASES),"stage coverage")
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
        subprocess.run([sys.executable,"-B",str(HERE/"test_phases.py")],check=True)
        for name in ("freeze","forecast","dev","check","lineage","ties","summary","cuts","gate"):
            if args.reuse_cuts and name=="cuts":
                print("using existing prefix.csv",flush=True)
                continue
            subprocess.run([sys.executable,"-B",__file__,"--stage",name],check=True)
            print(name,"verified",flush=True)
