"""One pass over the full stream. No assignments, outcomes, labels or partner hints."""
import json
from collections import Counter
from protocol import OUT, write, check, sha
from stream import stream, admissions
from slots import Book


def record(k,o):
    return dict(key=k,peer=o.peer,shared=o.shared,decision=o.decision,
                signal=o.signal,end=o.at,reason=o.why,issue=o.issue,
                external=o.ext,actions=o.journal,events=o.events)


def predict():
    counts=Counter()
    s,masks=admissions()
    book=Book()
    for a in stream(s,masks,counts):
        if a[0]=="external":
            k,at,kind,args=a[1]
            check(k in book.results,"execution precedes seed")
        book.step(a)
    check(book.results.keys()==s.keys(),"lost seeds")
    path=OUT/"local/prediction.jsonl"
    with path.open("x",encoding="utf8",newline="") as f:
        for k,o in book.results.items():
            f.write(json.dumps(record(k,o),separators=(",",":"))+"\n")
    write(OUT,"seal",[dict(candidates=len(s),sha=sha(path),**counts)])
    print("sealed",len(s),counts,sha(path))


if __name__=="__main__":
    predict()
