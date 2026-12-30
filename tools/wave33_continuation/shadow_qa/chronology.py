"""Independent post-seal timing checks on the recorded projection."""
from collections import defaultdict,Counter
from statistics import median
import json
from contract import OUT,LOCAL,check,read,write
from observe import predictions
from tabulate import NAMES


def audit():
    delays=defaultdict(list)
    issue=Counter()
    observed={x["key"]:x for x in read(LOCAL/"observed.csv")}
    sweep=[]
    for k,line in predictions().items():
        r=json.loads(line)
        begin=tuple(r["stamps"][0])
        end=tuple(r["last"])
        sweep.extend(((begin,0,k),(end,1,k)))
        prev=begin
        first=set()
        for stamp,(at,name,rev,facts) in zip(r["stamps"],r["events"],strict=True):
            order=tuple(stamp)
            if not (prev<=order<=end and order[1]<=order[0]==at):
                issue["stamp"]+=1
            if name in NAMES and name not in first:
                delays[name].append(at-begin[0])
                first.add(name)
            if name in ("WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED","WAVE2_EXTREME"):
                if not facts[0]<facts[2]==at:
                    issue["known"]+=1
            if name=="LOWER_STRUCTURE_CONFIRMED" and not (0<facts[1]<=at):
                issue["line"]+=1
            if name=="SIGNAL" and not (facts[5]<=facts[0]<facts[1]==order[1]<=facts[2]==at):
                issue["signal"]+=1
            prev=order
        if not r["done"] or end!=prev:
            issue["unfinished"]+=1
    live=set()
    overlap=set()
    for t,phase,k in sorted(sweep):
        if phase==0:
            live.add(k)
            if len(live)>1:
                overlap.update(live)
        else:
            live.remove(k)
    check(not live and overlap=={k for k,r in observed.items() if int(r["overlap"])},"interval mismatch")
    write(OUT,"chronology",[dict(stage=k,n=len(delays[k]),median_s=median(delays[k]) if delays[k] else "")
                            for k in NAMES])
    print("Chronology",len(observed),"overlap",len(overlap),"issues",issue)
    check(not issue and len(observed)==175,"time audit")


if __name__=="__main__":
    audit()
