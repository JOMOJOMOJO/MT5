"""Locate the already sealed pre-comparison difference. No corrections to any input."""
from math import ceil,ulp
from pathlib import Path
import json
import sys

QA=Path(__file__).resolve().parent
sys.path.insert(0,str(QA.parents[2]/"tools/wave33_continuation/ratio_qa"))
from check22 import run,oracle
from current22 import refresh,inputs

files,outcome=run()
for name,contents in files.items():
    if contents!=(QA/name).read_text(encoding="utf8"):
        raise ValueError("first run differs: "+name)
if outcome["status"]!="FAIL" or len(outcome["errors"])!=1:
    raise ValueError("different first gate")
name,reason,observed,_=outcome["errors"][0]
if (name,reason)!=("sell_8_100000000_x1_0","stop/eligibility"):
    raise ValueError("different witness")
x=next(row for key,_,row in inputs() if key==name)
p,tick,ask,bid,w2=map(float,(x[k] for k in ("point","tick","ask0","bid0","w2")))
spread=(ask-bid)/p
pad=(spread+x["extra"])*p+x["min_distance"]*p
pre=w2-x["side"]*pad
v=pre/tick
fixed,result=refresh(x)
if not (observed==fixed==round(ceil(v-1e-9)*tick,x["digits"]) and v==v-1e-9):
    raise ValueError("rounding not reproduced")
print(json.dumps(dict(fixture=name,first=outcome["status"],first_files_identical=True,
                      ask=x["ask"],bid=x["bid"],wave2=x["w2"],spread_points=spread,
                      pad=pad,before_round=pre,tick_count=v,spacing=ulp(v),
                      after_subtraction=v-1e-9,rounded_count=ceil(v-1e-9),
                      binary_stop=fixed,declared_stop=x["sl"],binary_ratio=result.ratio,
                      declared_ratio=str(oracle(x)[0]),binary_budget=result.budget,
                      eligible_for_same_stop_comparison=False),sort_keys=True,indent=2))
