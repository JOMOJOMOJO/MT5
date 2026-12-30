"""Read-only consistency checks of the public tables. No terminal or logs required."""
import argparse
from collections import Counter
import json
from pathlib import Path

from fixed import OUT,REPORT,STATUSES,roster,read,check,digest,sha
from first import summarize
from locked import records
from prefix import TYPES


def inspect(folder,local):
    ids=roster()
    def table(name):
        return read(folder/(name+".csv"))
    for kind in ("prediction","comparison","prefix"):
        for r in read(OUT/(kind+"_seal.csv")):
            if local or not r["file"].startswith("local/"):
                check(sha(folder/r["file"])==r["sha256"],r["file"])
    pred=table("predicted")
    cases=table("cases")
    cuts=table("prefix")
    for rows in (pred,cases,cuts):
        check([r["key"] for r in rows]==list(ids),"key order")
    check(Counter(r["cohort"] for r in cases)=={"prior":158,"new":2951},"cohorts")
    check(table("groups")==[{k:str(v) for k,v in r.items()} for r in summarize(cases)],"group totals")
    check(all(r["status"] in STATUSES for r in cases),"invalid status")
    diffs={r["key"] for r in cases if r["status"]!="EXACT"}
    check(diffs=={r["key"] for r in table("first_difference")},"first differences")
    counts=Counter()
    single=table("single_exposure")
    only={r["close"]:r["upper_seen"] for r in read(REPORT/"upper_only.csv")}
    for row in single:
        check(only[row["close"]]==row["seen"],"unpaired clock")
        counts[row["stream"],row["key"]]+=1
    for r,p,c in zip(cases,pred,cuts,strict=True):
        k=r["key"]
        check(r["cohort"]==ids[k]["cohort"],k)
        for stream in ("model","ref"):
            check(counts[stream,k]==int(r[stream+"_upper_only"]),k)
        if k not in diffs:
            check(r["ref_sha"]==p["trace"] and r["ref_n"]==r["model_n"]==p["n"] and
                  r["ref_end"]==r["model_end"] and p["stage"]=="OK",k)
            for field in ("upper_only","through","gap5","gap1","delay","censored"):
                check(r["ref_"+field]==r["model_"+field],(k,field))
            check(r["ref_censored"]=="0",k)
        check(int(c["n"])==int(c["basic"])+int(c["extra_unique"])==
              int(c["changed"])+int(c["cut_only"]) and int(c["live_changed"])<=int(c["changed"]),k)
    detail=table("boundaries")
    partitions={(x["kind"],int(x["year"]),x["side"]) for x in detail}
    check(partitions=={(t,y,s) for t in TYPES for y in (2024,2025,2026) for s in ("LONG","SHORT")},"edge grid")
    for x in detail:
        if x["role"]=="no_boundary":
            check(x["available"]=="0","empty")
        elif x["role"]=="before_start":
            check(x["boundary"]=="0","start")
        else:
            check(x["key"] in ids and x["match"]=="1" and x["normal"]==x["stop"]
                  and (x["normal"]==x["shock"] if int(x["future"]) else not x["shock"]),"boundary")
    check(sum(int(r["prior"]) for r in cuts)==725,"prior prefix coverage")
    check(not diffs and not table("prefix_errors") and
          all(r["trace_match"]=="1" and not int(r["failed"]) for r in cuts),"STOP: see first evidence")
    if local:
        check(sum(1 for _ in records(folder))==3109,"predictions")
        with (folder/"local/prefix.jsonl").open(encoding="utf8") as f:
            for r,line in zip(cuts,f,strict=True):
                check(r["proof"]==digest(line.rstrip("\n")),"proof")
                obj=json.loads(line)
                check(obj["key"]==r["key"] and len(obj["cuts"])==int(r["n"]),"cuts")
                for c in obj["cuts"]:
                    check(c["normal"]==c["stop"] and c["match"] and
                          (c["normal"]==c["shock"] if c["future"] else not c["shock"]),"cut")
    print("verified",len(ids),"candidates",sum(int(c["ref_n"]) for c in cases),"events")
    print("prefix",{k:sum(int(c[k]) for c in cuts) for k in
          ("basic","extra_unique","n","changed","cut_only","live_changed","prior")})
    print("single",Counter(r["phase"] for r in single if r["stream"]=="ref"))
    print("scope", "tables and private digests" if local else "published tables only")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=OUT)
    parser.add_argument("--local",action="store_true")
    args=parser.parse_args()
    inspect(args.out,args.local)
