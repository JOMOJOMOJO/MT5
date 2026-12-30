"""After sealing, join the first strict observations to R15 and check the first differences."""
from collections import Counter
from itertools import zip_longest
import json
from scope16 import BASE,OUT,LOCAL,old,cohort,validate,read,write,sha,check
from forecast16 import DATA,sealed


def verify_one(r,a,z):
    f=r["first"]
    check(r["end"]==z["end"] and r["end"][0]==int(a["end"]),"end")
    check(r["terminal"]==z["events"][-1][1],"terminal")
    check(bool(r["signal"])==(a["kind"]!="expired"),"signal")
    check(bool(r["signal"] and r["signal"]["why"]=="not_selected")==bool(int(a["late_choice"])),"late")
    check(len(r["receipts"])>0,"tape")
    active=[u for u in z["steps"] if u.get("cur",{}).get("why")=="usable"]
    check(len(active)==int(a["active_n"]) and bool(f)==bool(active),"coverage")
    if not f:
        return
    first=active[0]
    check(f["usable"]==first["t"]==int(a["first_at"]) and f["open"]==first["b"],"first clock")
    check(f["initial"]==a["initial"] and f["mode"]==a["initial_mode"] and
          f["level"]==int(a["initial_line"]),"initial line")
    q=r["episodes"][f["j"]]
    rev,pt,p,wt,w=q["mark"]
    check([rev,p,wt,w]==[first[k] for k in ("rev","peak","wt","w")],"membership")
    check(q["H"]==(p-w)*r["d"] and q["A"]==first["pk"],"height")
    check(any(t==q["B"] and kind=="WAVE2_EXTREME" and j==rev and facts[0]==wt
              for t,kind,j,facts in z["events"]),"W2")
    check(any(t==q["C"] and kind=="FIB_TOUCH" and j==rev for t,kind,j,_ in z["events"]),"fib")
    if q["S"]:
        check(q["S"]==max(q[k] for k in "ABCD") and min(q[k] for k in "ABCD")>0,"start")
        check(f["G"]==max(q["S"],first["cur"]["known"],first["cur"]["chosen"]),"availability")
        check(q["pivot"]>=pt+300 and q["D"]>=q["pivot"]+180 and f["F"]>=f["E"]+180,"right")
    d=r["d"]
    prices={(t,b):c for b,t,c in r["receipts"]}
    for pad in (30,0):
        v=r[str(pad)]
        observed=[]
        for t,b,x in q["bars"]:
            c=prices[t,b]
            check(d*(c-w)==x,"distance")
            gain=d*(p-c)
            risk=d*(c-(w-d*pad))
            status="risk" if risk<=0 else "reward" if gain<=0 else "ge" if gain>=risk else "lt"
            if q["S"]<=t<=f["G"]:
                observed.append((t,status))
        starts=[value for t,value in observed if t==q["S"]]
        begin=starts[0] if len(starts)==1 else "multiple" if starts else "missing"
        check(begin==v["start"],"S close")
        hits=[t for t,value in observed if q["S"]<t<f["G"] and value=="lt"]
        check(v["loss"]==(hits[0] if hits else 0),"loss")
        certain=bool(q["S"] and begin=="ge" and hits and not f["ambiguous"])
        check((v["status"]=="hit")==certain,"event")


def main():
    sealed()
    validate()
    check(read(LOCAL/"labels.csv")==cohort(),"cohort")
    ref={r["key"]:r for r in read(BASE/"diagnosis.csv")}
    rows=[]
    with DATA.open() as x,(BASE/"projection.jsonl").open() as y:
        for left,right in zip_longest(x,y):
            check(left and right,"length")
            r,z=json.loads(left),json.loads(right)
            k=r["key"]
            failed=""
            try:
                check(k==z["key"],"order")
                verify_one(r,ref[k],z)
            except (ValueError,KeyError,TypeError,IndexError) as e:
                failed=str(e) or type(e).__name__
            rows.append(dict(key=k,failed=failed,late=int(ref[k]["late_choice"]),
                             strict=int(bool(r["first"])),events=len(z["events"])))
    write(LOCAL,"comparison",rows)
    issues=Counter(x["failed"] for x in rows if x["failed"])
    current=read(OUT/"seal.csv")[0]
    previous=read(old.OUT/"seal.csv")[0]
    s=dict(n=len(rows),unique=len({x["key"] for x in rows}),failed=sum(issues.values()),
           r15_same=int(current["r15"]==previous["sha"]==sha(BASE/"projection.jsonl")),
           **{k:sum(x[k] for x in rows) for k in ("late","strict","events")})
    write(OUT,"verification",[s])
    print(s,issues)
    check(s==dict(n=1846,unique=1846,failed=0,r15_same=1,late=2,strict=1664,events=51099),"STOP")


if __name__=="__main__":
    main()
