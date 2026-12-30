"""Seal full-stream results before either arm is adjudicated."""
from collections import Counter
import json
from scope import OUT, LOCAL, check, write, sha, read, frozen, code
from phases import Dual
from slots import Seed
from tape import Start
from stream import stream
from predict import record


def admissions():
    frozen(["seeds.csv"])
    s={}
    for r in read(LOCAL/"seeds.csv"):
        k=r["key"]
        s[k]=Seed(k,Start(int(r["d"]),int(r["origin"]),float(r["price"]),int(r["bar"]),
                          int(r["seen"])),int(r["known"]))
    check(len(s)==4035,"population")
    return s


def line(book,k,o):
    r=record(k,o)
    r.update(rival=book.rivals.get(k,""),gate=book.gates.get(k,()))
    return json.dumps(r,separators=(",",":"))


def predict():
    counts=Counter()
    s=admissions()
    book=Dual()
    for a in stream(s,[],counts):
        if a[0]=="bar" and a[1].tf==60 and not book.slots and not book.exit_seen:
            continue
        book.consume(a)
    check(book.results.keys()==s.keys() and not book.frame,"missing seed")
    path=LOCAL/"sealed.jsonl"
    with path.open("x",encoding="utf8",newline="") as f:
        for k,o in book.results.items():
            f.write(line(book,k,o)+"\n")
    with (LOCAL/"cases.jsonl").open("x",encoding="utf8",newline="") as f:
        for a in book.cases:
            f.write(json.dumps(a)+"\n")
    write(OUT,"code",code())
    write(OUT,"seal",[dict(candidates=len(s),sha=sha(path),cases=sha(LOCAL/"cases.jsonl"),**counts)])
    print("sealed",len(s),sha(path),counts)


if __name__=="__main__":
    predict()
