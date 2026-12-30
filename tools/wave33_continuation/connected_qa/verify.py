"""Reproduce aggregate files byte-for-byte (normalized LF) without replacing any output."""
import argparse
import csv
from io import StringIO
import subprocess
import sys

import protocol
from protocol import HERE,OUT,check,read,sha


def compare_or_create_local(folder,name,rows,fields=None):
    path=folder/(name+".csv")
    if folder==OUT/"local" and not path.exists():
        # Newly checked-out research branch: only local, ignored artifacts may be created.
        from controls import output
        output(folder,name,rows,fields)
        return
    buf=StringIO()
    writer=csv.DictWriter(buf,fieldnames=fields or list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    check(path.read_text(encoding="utf8")==buf.getvalue(),"aggregate drift "+name)


def run(stage):
    # Only the output adapter is replaced. Import the frozen modules afterwards.
    protocol.write=compare_or_create_local
    if stage=="freeze":
        from freeze import freeze
        freeze()
    elif stage=="predict":
        from predict import predict
        path=OUT/"local/prediction.jsonl"
        if not path.exists():
            predict()
        check(sha(path)==read(OUT/"seal.csv")[0]["sha"],"seal")
    elif stage in ("dev","check"):
        from grade import grade
        grade(stage)
    elif stage=="audit":
        from audit import audit
        from contrast import describe
        audit()
        describe()
    elif stage=="prefix":
        # Also replays every segment against the sealed individual predictions.
        from prefix import main
        main()
    else:
        raise ValueError(stage)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--stage")
    args=parser.parse_args()
    if args.stage:
        run(args.stage)
    else:
        subprocess.run([sys.executable,"-B",str(HERE/"test_slots.py")],check=True)
        for name in ("freeze","predict","dev","check","audit","prefix"):
            subprocess.run([sys.executable,"-B",__file__,"--stage",name],check=True)
            print(name,"verified",flush=True)
