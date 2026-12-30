"""Verify released totals without private files, or compare against the original private run."""
import argparse
import csv
from io import StringIO
import sys
import subprocess
from pathlib import Path
from hashlib import sha256

HERE=Path(__file__).resolve().parent
OUT=HERE.parents[2]/"reports/qa/w33_wataame_readiness_16"


def read(name):
    with (OUT/(name+".csv")).open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def inventory():
    for folder,pattern in ((HERE,"*.py"),(OUT,"*.csv"),(OUT,"PLAN.md")):
        for p in sorted(folder.glob(pattern)):
            if p.name!="verification_manifest.csv":
                yield dict(name=p.name,sha=sha256(p.read_text(encoding="utf8").encode()).hexdigest())


def report():
    check(read("verification_manifest")==list(inventory()),"release drift")
    v,=read("verification")
    z,=read("seal")
    c,=read("cuts")
    scope,=read("scope")
    check(v["n"]==z["n"]==c["n"]==v["unique"]=="1846" and v["failed"]==z["failed"]==c["diff"]=="0",
          "coverage")
    check(v["late"]=="2" and v["r15_same"]=="1" and v["events"]=="51099" and
          int(c["cuts"])>=int(c["mutated"])>=1846,"prior")
    states="left invalid_start no_interval no_possible_loss not_lost censored".split()
    unknown="unknown_order unknown_gap unknown_start unknown_clock unknown_selection".split()
    sums={}
    for r in read("bounds"):
        n,lo,hi=map(int,(r["n"],r["L"],r["U"]))
        check(lo==int(r["hit"]) and hi==lo+sum(int(r[k]) for k in unknown) and
              n==hi+sum(int(r[k]) for k in states),"partition")
        if r["stratum"]=="total":
            check(int(scope[r["group"]])==n,"denominator")
            sums[r["pad"],r["group"]]=(lo,hi)
    for pad in ("30","0"):
        for idx in (0,1):
            check(sum(sums[pad,k][idx] for k in ("floor","other_room","filled","expired","A","H1"))
                  ==sums[pad,"all"][idx],"strata")
    for r in read("intervals"):
        lo=sums[r["pad"],r["group"]][0]
        check(lo==int(r["L"])==sum(int(r[k]) for k in
              ("L_before_E","L_with_E","L_between_E_F","L_F_or_after")),"intervals")
    for r in read("stages"):
        check(int(r["base"])==sum(int(r[k]) for k in
              "absent missing wave_unknown risk reward ge lt".split()),"stage count")
    lo,hi=sums["30","main"]
    print("Release PASS. R16-A","PASS" if lo>=319 else "FAIL" if hi<319 else "BLOCK",
          lo,hi,"of",scope["main"],"Adoption BLOCK. Private observations require separate verification.")


def stage(name):
    import scope16 as s
    sys.path.insert(0,str(HERE))

    def confirm(folder,file,rows,fields=None):
        path=folder/(file+".csv")
        if folder==s.LOCAL and not path.exists():
            from controls import output
            return output(folder,file,rows,fields)
        buf=StringIO()
        w=csv.DictWriter(buf,fieldnames=fields or list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        check(path.read_text(encoding="utf8")==buf.getvalue(),"drift "+file)

    s.write=confirm
    if name=="freeze":
        s.freeze()
    elif name=="predict":
        import forecast16
        if not forecast16.DATA.exists():
            forecast16.run()
        forecast16.sealed()
    elif name=="cuts":
        import cuts16
        cuts16.run()
    elif name=="judge":
        import judge16
        judge16.main()
    elif name=="summary":
        import summary16
        import audit16
        summary16.main()
        audit16.main()
    else:
        raise ValueError(name)


if __name__=="__main__":
    order=("freeze","predict","judge","cuts","summary")
    p=argparse.ArgumentParser()
    p.add_argument("--stage",choices=order)
    p.add_argument("--private",action="store_true")
    args=p.parse_args()
    report()
    if args.stage:
        stage(args.stage)
    elif args.private:
        (OUT/"local").mkdir(exist_ok=True)
        for n in order:
            subprocess.run([sys.executable,"-B",__file__,"--stage",n],check=True)
