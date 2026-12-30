"""Public arithmetic checks. Optional --private uses approved local archives and sealed folds."""
import argparse
import hashlib
from scope17 import OUT,HERE,read,check
from aggregate import code


def inventory():
    for p in (HERE/"compare17.py",HERE/"verify17.py",*sorted(OUT.glob("*.csv"))):
        if p.name!="verification_manifest.csv":
            yield dict(name=p.name,sha=hashlib.sha256(p.read_text(encoding="utf8").encode()).hexdigest())


def verify():
    check(list(inventory())==read(OUT/"verification_manifest.csv"),"release")
    hashes={r["source"]:r["sha"] for r in read(OUT/"manifest.csv")}
    for p in (OUT/"PLAN.md",HERE/"scope17.py",HERE.parent/"replay_qa/controls.py"):
        check(hashlib.sha256(p.read_text(encoding="utf8").encode()).hexdigest()==hashes[p.name],"plan")
    check(code()==read(OUT/"model.csv"),"model")
    rows=read(OUT/"coverage.csv")
    for width in (300,900):
        by={r["period"]:{k:int(v) for k,v in r.items() if k not in ("period","width")}
            for r in rows if int(r["width"])==width}
        total=by["all"]
        for k,v in total.items():
            values=[by[str(y)][k] for y in (2024,2025,2026)]
            check(v==(max(values) if k.startswith("max_") else sum(values)),"year sum")
        check(total["expected"]==1096*86400//width,"expected")
        for x in by.values():
            check(x["expected"]==sum(x[k] for k in
                  ("empty","both_complete","partial_both","left_only","right_only","cutoff")),"partition")
            check(x["observed"]==x["expected"]-x["empty"],"observed")
            check(not x["mismatch"] and x["both_complete"]==x["same"],"complete")
            if width==300:
                check(x["boundary_both"]==x["receipt_same"]==x["both_complete"]+x["middle_missing"],"last M1")
                check(x["boundary_right_only"]==sum(x[f"orphan{i}"] for i in range(5)),"760")
        check(total["both_complete"]>0 and total["partial_both"]>0 and total["cutoff"]==1,"scope")
        print(width,total["both_complete"],"complete OHLC and route clocks PASS")
    print("Whole history BLOCK. Native M15 BLOCK.")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--private",action="store_true")
    args=p.parse_args()
    verify()
    if args.private:
        from compare17 import result
        data,errors=result()
        check(not errors and [{k:str(v) for k,v in row.items()} for row in data]==read(OUT/"coverage.csv"),"drift")
        print("Seals and first comparison verified")
