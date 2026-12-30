"""Causal replay checks. Fresh book from an empty boundary for each cut."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from protocol import OUT, check, sha, read, write
from stream import admissions,stream
from predict import record
from slots import Book


def snapshot(book):
    owners=[]
    for k,o in book.results.items():
        attrs={name:v for name,v in vars(o).items() if name!="lane"}
        owners.append((k,attrs,vars(o.lane) if o.lane else None))
    state=(book.last,book.i,book.opaque,book.recent,
           [(d,o.s.key) for d,o in book.slots.items()],owners)
    return sha256(repr(state).encode()).digest()


def run(seq,limit):
    book=Book()
    for j in range(limit):
        book.step(seq[j])
    return book


def altered(action):
    kind,data=action
    if kind=="bar":
        return ("bar",replace(data,h=data.h+1000,l=data.l/2))
    return action


def segment(seq,totals,rolling,expected):
    book=Book()
    cuts=set()
    for j,a in enumerate(seq):
        if a[0] in ("seed","opaque","external"):
            cuts.update((j,j+1))
            totals[a[0]]+=1
        elif a[1].tf==60 and j and seq[j-1][0]=="seed" and seq[j-1][1][1].at==a[1].at:
            cuts.add(j+1)
            totals["after_tie"]+=1
        book.step(a)
    for k,o in book.results.items():
        got=json.dumps(record(k,o),separators=(",",":"))
        check(got==expected.pop(k),("partition drift",k))
    if not cuts:
        return
    totals["segments"]+=1
    totals["longest"]=max(totals["longest"],len(seq))
    shocks=[altered(a) for a in seq]
    future_bars=max((j for j,a in enumerate(seq) if a[0]=="bar"),default=-1)
    future_exec=max((j for j,a in enumerate(seq) if a[0]=="external"),default=-1)
    normal=Book()
    for pos in range(len(seq)+1):
        if pos in cuts:
            truth=snapshot(normal)
            rolling.update(truth)
            totals["cuts"]+=1
            if snapshot(run(seq[:pos],pos))!=truth:
                totals["cut_diff"]+=1
            # Supply an actual modified suffix. Stop at the same action count.
            if max(future_bars,future_exec)>=pos:
                mutated=seq[:pos]+[a for a in shocks[pos:] if a[0]!="external"]
                totals["future_bar"]+=int(future_bars>=pos)
                totals["future_execution"]+=int(future_exec>=pos)
                totals["modified"]+=1
                if snapshot(run(mutated,pos))!=truth:
                    totals["mut_diff"]+=1
            else:
                totals["cut_only"]+=1
        if pos<len(seq):
            normal.step(seq[pos])


def main():
    path=OUT/"local/prediction.jsonl"
    check(sha(path)==read(OUT/"seal.csv")[0]["sha"],"seal")
    expected={json.loads(line)["key"]:line for line in path.read_text().splitlines()}
    s,m=admissions()
    book=Book()
    totals=Counter(cut_diff=0,mut_diff=0)
    rolling=sha256()
    seq=[]
    # Retain the last M5 even if the book was flat: Search follows UpdateUpper.
    for a in stream(s,m,Counter()):
        if a[0]=="bar" and not (book.slots or book.opaque or book.recent):
            if len(seq)>1:
                segment(seq,totals,rolling,expected)
            seq=[]
            if book.results or book.i:
                book=Book()
        seq.append(a)
        book.step(a)
    segment(seq,totals,rolling,expected)
    check(not expected and totals["seed"]==4001,"coverage")
    write(OUT,"prefix",[dict(**totals,sha=rolling.hexdigest())])
    print(totals)


if __name__=="__main__":
    main()
