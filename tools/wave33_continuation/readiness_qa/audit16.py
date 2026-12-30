"""Descriptive denominators for the predeclared clocks. Keep the first bounds unchanged."""
import json
from collections import Counter
from scope16 import OUT,LOCAL,read,write,check,sha
from forecast16 import DATA,sealed
from summary16 import groups


def detail(r,label,pad):
    f=r["first"]
    q=r["episodes"][f["j"]] if f else None
    result=r.get(str(pad),{})
    status=result.get("status","censored")
    count=Counter()
    if q:
        g=f["G"]
        s=q["S"]
        check(s and g>=s,"clock unknown")
        count["same"]=int(s==g)
        count["left_same"]=int(s==g and status=="left")
        count["later_ge"]=int(g>s and result["start"]=="ge")
        count["interior_ge"]=int(count["later_ge"] and result["n"]>0)
        count["late_D"]=int(q["D"]>max(q["A"],q["B"],q["C"]))
        count["D_before_A"]=int(q["D"]<q["A"])
        count["C_before_B"]=int(q["C"]<q["B"])
        count["A_at_S"]=int(q["A"]==s)
        count["F_at_S_or_before"]=int(f["F"]<=s)
        count["E_known_only_later"]=int(f["E"]+60<=s<f["F"])
        count["different_H_wave"]=int(bool(r["signal"]) and r["signal"]["j"]!=f["j"])
        count["positive_window"]=int(g>s)
        count["no_close_between"]=int(g>s and not result["n"])
        count["negative_margin_at_G"]=int(result["tie"])
        count["left_G_ge"]=int(status=="left" and any(t==g and x+pad>0 and 2*x+pad<=q["H"]
                                                    for t,_,x in q["bars"]))
        if status=="hit":
            count["L"]=1
            count["L_gap"]=result["gap"]
            count["L_invalid"]=int(result["risk"] or result["reward"])
            count["L_ge_by_G"]=int(not result["tie"] and any(
                t==g and x+pad>0 and 2*x+pad<=q["H"] for t,_,x in q["bars"]))
            count["L_lt_at_G"]=result["tie"]
            count["L_recovered_pre_G"]=int(bool(result["recovery"]))
            count["L_again_pre_G"]=int(bool(result["again"]))
            count["L_no_recovery_lt_G"]=int(not result["recovery"] and result["tie"])
            receipt=next(at for t,at,_ in r["receipts"] if t==f["E"])
            count["L_before_E"]=int(result["loss"]<receipt)
            count["L_with_E"]=int(result["loss"]==receipt)
            count["L_between_E_F"]=int(receipt<result["loss"]<f["F"])
            count["L_F_or_after"]=int(result["loss"]>=f["F"])
    return dict(label,counts=count)


def main():
    sealed()
    labels={r["key"]:r for r in read(LOCAL/"labels.csv")}
    check(sha(LOCAL/"labels.csv")==read(OUT/"scope.csv")[0]["sha"],"labels")
    series={30:[],0:[]}
    with DATA.open() as fp:
        for rec in fp:
            r=json.loads(rec)
            for b,rows in series.items():
                rows.append(detail(r,labels[r["key"]],b))
    table=[]
    keys=sorted({k for rows in series.values() for r in rows for k in r["counts"]})
    for b,rows in series.items():
        for label,sub in groups(rows):
            fields=Counter()
            for r in sub:
                fields.update(r["counts"])
            check(sum(fields[k] for k in ("L_before_E","L_with_E","L_between_E_F","L_F_or_after"))
                  ==fields["L"],"phase")
            table.append(dict(pad=b,group=label,n=len(sub),**{k:fields[k] for k in keys}))
    write(OUT,"intervals",table)


if __name__=="__main__":
    main()
