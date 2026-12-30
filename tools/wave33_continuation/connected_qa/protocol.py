"""Frozen scope. The simulator receives neither grade labels nor true partners."""
import csv
import hashlib
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"replay_qa"))
from controls import ROOT, LANES, REPORT, TAG, check, read, source, epoch, output, sha
from tape import fmt

OUT=ROOT/"reports/qa/w33_wataame_connected_11"
PREV=ROOT/"reports/qa/w33_wataame_replay_10"
PAIR="CONNECTED_OPPOSITE_W1_BOTH"
SEED="331111"
POINT=0.01
END="2026.12.01"
MODEL=ROOT/"mql/Include/Wave33Visual"


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def manifest():
    files=[OUT/"PLAN.md",PREV/"ids.csv",LANES/"keys.csv",LANES/"inputs.csv"]
    files.extend(HERE.parent/"replay_qa"/name for name in
                 ("controls.py","tape.py","compare.py","engine.py"))
    files.extend(MODEL/name for name in
                 ("ConnectedWave.mqh","ConnectedPair.mqh","OppositeConflictEngine.mqh","BarOrder.mqh"))
    files.append(ROOT/"mql/Experts/Wave33Current.mq5")
    rows=[dict(file=f.relative_to(ROOT).as_posix(),mode="utf8_lf",sha=digest(f.read_text(encoding="utf8"))) for f in files]
    h,=[r for r in read(LANES/"inputs.csv") if r["tag"]==TAG]
    rows.extend(dict(file=TAG+"_"+name+".csv",mode="raw",sha=h[name]) for name in
                ("upper_bars","lower_bars","events"))
    return rows


def membership():
    """Routing only. Never decode excluded same-side records or load outside terminals."""
    ordinary={r["key"] for r in read(PREV/"ids.csv")}
    labels={}
    barriers=[]
    with (LANES/"keys.csv").open("rb") as f:
        next(f)
        for b in f:
            if b.rstrip().endswith(b",ACTIVE_SETUP_SAME_DIRECTION"):
                continue
            key=b.split(b",",1)[0].decode()
            if key in ordinary:
                labels[key]="negative"
            elif b.rstrip().endswith(b","+PAIR.encode()):
                labels[key]="positive"
            else:
                # Only a direction and admission bar. No identity, anchors or pair data.
                x=b.split(b",",7)
                barriers.append((epoch(x[6].decode()),1 if x[1]==b"LONG" else -1))
    check(len(ordinary)==3109 and len(labels)==4001 and len(barriers)==34,"scope")
    return labels,barriers


def project(allowed,types):
    """Read only requested rows from the fixed tag. Filter ID before decoding fields."""
    accepted={x.encode() for x in types}
    with source("events").open("rb") as f:
        head=next(f).decode("utf-8-sig").strip().split(";")
        for n,line in enumerate(f,2):
            if line.split(b";",2)[1].strip(b'"') not in accepted:
                continue
            sid=line.split(b";",5)[4].strip(b'"')
            if not sid.startswith(b"W33_XAUUSD+_5_1_"):
                continue
            key="K"+sid.rsplit(b"_",1)[1].decode().zfill(4)
            if key not in allowed:
                continue
            values=next(csv.reader([line.decode()],delimiter=";",strict=True))
            check(len(values)==len(head) and values[4].encode()==sid and
                  "2023.12.01"<=values[0]<END,(n,"projection"))
            yield key,n,dict(zip(head,values))


def write(folder,name,rows,fields=None):
    output(folder,name,rows,fields)


def verify():
    check(manifest()==read(OUT/"manifest.csv"),"inputs changed")


def splitfile():
    verify()
    path=OUT/"local"/"assignment.csv"
    check(sha(path)==read(OUT/"assignment_digest.csv")[0]["sha"],"assignment")
    return {r["key"]:r for r in read(path)}
