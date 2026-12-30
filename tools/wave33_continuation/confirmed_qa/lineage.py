"""Recover the *old* masking dependencies, independently of the new predictor."""
from collections import Counter
import json
from scope import (OUT, LOCAL, PRIOR, WHY, check, write, read, sha, sealed, frozen)
from slots import Book
from stream import stream,admissions
from predict import record
from forecast import admissions as all_seeds
from judge import GOOD,passed


class Trace(Book):
    def __init__(self,keys):
        super().__init__()
        self.keys=keys
        self.edges={}
        self.parent={}
        self.linked={}

    def release(self,o,at,reason):
        super().release(o,at,reason)
        if o.signal or o.issue:
            self.parent[o.d]=o.s.key

    def barrier(self,d,b):
        prior=self.slots.get(-d)
        before=prior.issue if prior else ""
        super().barrier(d,b)
        if prior and not before and prior.issue:
            check(prior.issue.endswith(":masked_new_origin"),"unexpected mask")
            self.edges[prior.s.key]=(b.at,self.keys[d,b.t],"new")

    def admit(self,s,b,warm,adopted=True):
        d=s.start.d
        prior=self.slots.get(-d)
        parents=[self.parent[q] for q,row in self.recent.items() if row[2]]
        mask=self.opaque.get(-d)
        super().admit(s,b,warm,adopted)
        o=self.results[s.key]
        if not o.issue:
            return
        reason=o.issue.split(":")[-1]
        if reason=="prior_release":
            parent=parents[0]
            check(self.results[parent].at<=b.at,"future release")
        elif reason=="masked_prior":
            parent=self.keys[-d,mask[0]]
        elif reason=="affected_prior":
            parent=prior.s.key
        else:
            raise ValueError(reason)
        self.edges[s.key]=(b.at,parent,reason)


def recover():
    sealed()
    frozen(["old/prediction.jsonl","assignment.csv","old/dev_individual.csv","old/check_individual.csv"])
    for arm in ("dev","check"):
        check(passed(read(OUT/(arm+".csv"))),"unresolved arm")
        check(sha(LOCAL/(arm+".csv"))==read(OUT/(arm+"_digest.csv"))[0]["sha"],"grade drift")
    details={r["key"]:r for arm in ("dev","check") for r in read(LOCAL/(arm+".csv"))}
    old,masks=admissions()
    seeds=all_seeds()
    keys={(s.start.d,s.start.bar):k for k,s in seeds.items() if k not in old}
    check(len(keys)==34,"anonymous")
    expected={p["key"]:p for p in map(json.loads,(PRIOR/"local/prediction.jsonl").read_text().splitlines())}
    pred={p["key"]:p for p in map(json.loads,(LOCAL/"sealed.jsonl").read_text().splitlines())}
    ass={r["key"]:r for r in read(LOCAL/"assignment.csv")}
    book=Trace(keys)
    stats=Counter()
    exits={r["end"] for r in pred.values() if r["reason"]=="TRADE"}
    signals={r["signal"] for r in pred.values() if r["signal"]}
    live={(t,k) for t,members,_,_ in map(json.loads,(LOCAL/"cases.jsonl").read_text().splitlines())
          for k in members if len(members)==2}
    for a in stream(old,masks,Counter()):
        book.step(a)
        if a[0]=="bar" and a[1].at in exits:
            stats["exit_at_M"+str(a[1].tf//60)]+=1
            stats["exit_tie_with_signal"]+=int(a[1].at in signals)
            stats["exit_tie_both_live"]+=int(any(t==a[1].at for t,k in live))
    for k,o in book.results.items():
        check(json.loads(json.dumps(record(k,o)))==expected[k],"old prediction drift "+k)
    check(set(book.edges)=={k for k,v in expected.items() if v["issue"]} and len(book.edges)==61,"coverage")
    traces=[]
    counts=Counter()
    for k,(t,parent,reason) in book.edges.items():
        chain=[k]
        while chain[-1] in book.edges:
            when,q,why=book.edges[chain[-1]]
            check(q not in chain and ass[q]["component"]==ass[k]["component"],"split or cycle")
            if q in book.edges:
                check(book.edges[q][0]<=when,"future dependency")
            chain.append(q)
        root=chain[-1]
        r=pred[root]
        check(r["rival"] and r["reason"]==WHY and r["end"]==pred[r["rival"]]["end"],"root termination")
        check(all(details[x]["status"] in GOOD for x in chain+[r["rival"]]),"unverified chain")
        if why=="masked_prior":
            check(r["end"]<=when and pred[chain[-2]]["decision"][1]=="","prior not freed")
            resolved=r["end"]
        else:
            check(why=="new" and r["decision"][1]==chain[-2] and r["decision"][0]==when and
                  r["end"]>when and not r["peer"],"masked new admission")
            resolved=when
        check(resolved<=t and pred[k]["end"]==expected[k]["end"],"unexplained")
        x=details[k]
        traces.append(dict(key=k,category=x["label"],old_reason=x["old_issue"],first_uncertain=t,
                           chain=">".join(chain),root=root,other=r["rival"],root_release=r["end"],
                           resolved_from=resolved,verified_release=pred[k]["end"],status=x["status"]))
        counts[x["label"],reason,why,x["status"]]+=1
    write(LOCAL,"lineage",traces)
    write(OUT,"lineage",[dict(group=g,prior_reason=q,source=w,status=z,n=n)
                         for (g,q,w,z),n in sorted(counts.items())])
    write(OUT,"dependency",[dict(n=len(traces),roots=len({r["root"] for r in traces}),
                                 root_pairs=len({tuple(sorted((r["root"],r["other"]))) for r in traces}),
                                 max_edges=max(r["chain"].count(">") for r in traces),
                                 exit_at_M1=stats["exit_at_M1"],exit_at_M5=stats["exit_at_M5"],
                                 exit_tie_with_signal=stats["exit_tie_with_signal"],
                                 exit_tie_both_live=stats["exit_tie_both_live"])])
    print(counts,stats)


if __name__=="__main__":
    recover()
