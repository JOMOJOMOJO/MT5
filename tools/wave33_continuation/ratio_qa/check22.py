"""Verify the predeclared synthetic set, without files from any terminal."""
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
import csv
import io
import json
from math import ceil, floor
import sys

from candidate import evaluate
from current22 import guard, refresh, regression, volume
from fixtures22 import inputs, SIZES
from scope22 import HERE, QA


def oracle(x):
    # Exact price-domain arithmetic; no integer-point functions or doubles.
    d=x["side"]
    a,b,a0,b0,w2,tick,point,sl=(F(x[k]) for k in
        ("ask","bid","ask0","bid0","w2","tick","point","sl"))
    intended=w2-d*(a0-b0+point*(x["extra"]+x["min_distance"]))
    frozen=tick*(floor(intended/tick) if d==1 else ceil(intended/tick))
    e=a if d==1 else b
    if frozen!=sl or e!=F(x["entry"]):
        raise ValueError("wrong planned geometry")
    ratio=(a-b)/(d*(e-sl))
    above=ratio>F("0.0305")
    scale=F(x["scale"]) if above else F(1)
    return ratio, (above,scale<1,F(x["budget"])*scale)


def quantity(values):
    name,*args=values
    raw,cap,v,ok=volume(*map(float,args))
    budget,loss,minimum,step,maximum=map(F,args)
    exact=min(budget/loss,maximum)
    ref=(exact//step)*step
    differs=ref!=F(str(v)) or ok!=(ref>=minimum and ref>0)
    explain=(differs and F(str(v))==ref+step and 0<(ref+step-exact)/step<=F("1e-9")
             and floor(cap/float(step))==int(ref/step))
    return [name,*args,raw,cap,v,ok,str(ref),ref>=minimum and ref>0,
            "epsilon" if explain else "unexpected" if differs else "same"]


def table(rows):
    text=io.StringIO()
    csv.writer(text,lineterminator="\n").writerows(rows)
    return text.getvalue()


def run():
    guard()
    n,bad=regression()
    errors=[]
    if n!=48 or bad:
        errors.append(["regression",n,bad])
    counts=Counter()
    strata={}
    rejected=Counter()
    results=[["fixture","expected_scope","status","exact","binary64","current_above",
              "oracle_above","candidate_above","current_applied","candidate_applied",
              "current_budget","candidate_budget","delta"]]
    sizes=[["fixture","budget","one_lot_loss","min","step","max","raw","capped",
            "volume","eligible","exact_volume","exact_eligible","comparison"]]
    seen=set()
    for name,scope,x in inputs():
        if name in seen:
            raise ValueError("duplicate fixture")
        seen.add(name)
        counts[scope]+=1
        candidate=evaluate(x)
        if scope=="unknown":
            rejected[candidate.status]+=1
            if candidate.status in ("grid","off") or any(v is not None for v in candidate[1:]):
                errors.append([name,"overclassified"])
            results.append([name,scope,candidate.status]+[""]*10)
            continue
        fixed,cur=refresh(x)
        if fixed!=float(x["sl"]) or cur is None or candidate.status!=scope:
            errors.append([name,"stop/eligibility",fixed,candidate.status])
            results.append([name,scope,candidate.status]+[""]*10)
            continue
        if scope=="off":
            if cur[1:]!=candidate[1:] or cur.budget!=float(x["budget"]):
                errors.append([name,"off drift"])
            results.append([name,scope,candidate.status,"",cur.ratio,None,None,None,False,False,
                            cur.budget,candidate.budget,"same"])
            continue
        ratio,expected=oracle(x)
        old=(cur.above,cur.applied,F(str(cur.budget)))
        new=(candidate.above,candidate.applied,F(str(candidate.budget)))
        band="equal" if ratio==F("0.0305") else "above" if ratio>F("0.0305") else "below"
        arm="buy" if x["side"]==1 else "sell"
        totals=strata.setdefault(arm+"_"+band,Counter())
        totals["n"]+=1
        totals["current_wrong"]+=old!=expected
        totals["candidate_wrong"]+=new!=expected
        totals["budget_changed"]+=old[2]!=new[2]
        if new!=expected or (old==expected and old!=new):
            errors.append([name,"oracle/normal drift"])
        delta="same"
        if old!=expected:
            delta="boundary" if band=="equal" and cur.above and not candidate.above else "unexplained"
            if delta!="boundary":
                errors.append([name,delta])
        results.append([name,scope,candidate.status,str(ratio),cur.ratio,cur.above,
                        expected[0],candidate.above,cur.applied,candidate.applied,
                        cur.budget,candidate.budget,delta])
        if name in ("buy_2_300000_x1_0","sell_2_300000_x1_0"):
            for label,budget in (("current",cur.budget),("candidate",candidate.budget)):
                sizes.append(quantity((name+"_"+label,str(budget),*SIZES[0][2:])))
    sizes.extend(map(quantity,SIZES))
    errors.extend([r[0],"quantity"] for r in sizes[1:] if r[-1]=="unexpected")
    reproduced=sum(v["current_wrong"] for k,v in strata.items() if k.endswith("_equal"))
    summary=dict(status="FAIL" if errors else "PASS" if reproduced else "REJECT",
                 operational="BLOCK",counts=counts,total=len(seen),reasons=rejected,
                 regression=n,regression_failed=bad,by_direction=strata,errors=errors,
                 epsilon=[r[0] for r in sizes[1:] if r[-1]=="epsilon"],
                 models={f.name:sha256(f.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                         for f in sorted(HERE.glob("*.py"))})
    return {"classification.csv":table(results),"sizes.csv":table(sizes),
            "first.json":json.dumps(summary,sort_keys=True,indent=2)+"\n"},summary


if __name__=="__main__":
    files,summary=run()
    if sys.argv[1:]==["--seal"]:
        if any((QA/f).exists() for f in files):
            raise FileExistsError("initial run already recorded")
        for f,text in files.items():
            with (QA/f).open("x",encoding="utf8",newline="") as stream:
                stream.write(text)
    elif not sys.argv[1:]:
        for f,text in files.items():
            if (QA/f).read_text(encoding="utf8")!=text:
                raise ValueError("reproduction failed: "+f)
    else:
        raise ValueError("invalid arguments")
    print(files["first.json"])
    if summary["status"]!="PASS":
        raise SystemExit(1)
