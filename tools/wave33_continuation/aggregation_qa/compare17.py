"""Post-seal comparison, full calendar denominator. Never infer M15 terminal timestamps."""
from collections import Counter
import json
from aggregate import data,code,ROUTES
from scope17 import OUT,LOCAL,START,END,YEARS,N,read,check,inventory,sha,output

FIELDS="""expected observed both_complete partial_both left_only right_only empty cutoff
left_full right_full left_partial right_partial left_bars right_bars mismatch
same earlier later max_earlier max_later left_delay right_delay
boundary_both receipt_same boundary_right_only boundary_left_only middle_missing
orphan0 orphan1 orphan2 orphan3 orphan4""".split()


def sealed():
    check(inventory()==read(OUT/"manifest.csv") and code()==read(OUT/"model.csv"),"source drift")
    seals=read(OUT/"seal.csv")
    check(sorted((int(r["tf"]),int(r["width"])) for r in seals)==sorted(ROUTES),"routes")
    for r in seals:
        check(sha(data(r["tf"],r["width"]))==r["sha"] and r["cuts"]==r["altered"]=="72","seal")


def load_rows(tf,w):
    previous=None
    records={}
    n=0
    with data(tf,w).open() as fp:
        for line in fp:
            t,end,mask,last,at,p=json.loads(line)
            check(t%w==0 and t+w==end and t<END and (previous is None or previous<t),"order")
            previous=t
            n+=mask.bit_count()
            check(0<mask<1<<(w//tf) and t+tf*mask.bit_length()<=last<END,"receipt")
            if mask==(1<<(w//tf))-1:
                check(at==max(end,last) and len(p)==4 and all(type(v)==int for v in p),"known")
            else:
                check(at is None and p is None,"partial leak")
            records[t]=(mask,last,at,p)
    check(n==N[tf],"source count")
    return records


def compare(w,left,right,times,errors):
    stat=Counter()
    for t in times:
        a=left.get(t)
        b=right.get(t)
        full=bool(a and b and a[2] and b[2])
        stat["expected"]+=1
        stat["observed"]+=int(bool(a or b))
        for prefix,r in (("left",a),("right",b)):
            if r:
                stat[prefix+"_bars"]+=r[0].bit_count()
                stat[prefix+("_full" if r[2] else "_partial")]+=1
                stat[prefix+"_delay"]+=int(bool(r[2] and r[2]>t+w))
        if t+w==END:
            stat["cutoff"]+=1
            check(not full,"boundary")
        elif not (a and b):
            stat["left_only" if a else "right_only" if b else "empty"]+=1
        elif not full:
            stat["partial_both"]+=1
        else:
            stat["both_complete"]+=1
            if a[3]!=b[3]:
                if not errors:
                    errors.append(dict(width=w,t=t,left=a[3],right=b[3]))
                stat["mismatch"]+=1
            delta=a[2]-b[2]
            label="earlier" if delta<0 else "later" if delta>0 else "same"
            stat[label]+=1
            if delta:
                stat["max_"+label]=max(stat["max_"+label],abs(delta))
        if w==300:
            has_last=bool(a and a[0]&16)
            if b and has_last:
                stat["boundary_both"]+=1
                stat["receipt_same"]+=int(a[1]==b[1])
                stat["middle_missing"]+=int(not full)
            elif b:
                stat["boundary_right_only"]+=1
                count=a[0].bit_count() if a else 0
                stat["orphan"+str(count)]+=1
            elif has_last:
                stat["boundary_left_only"]+=1
    check(sum(stat[k] for k in FIELDS[2:8])==stat["expected"],"calendar")
    check(stat["both_complete"]==sum(stat[k] for k in ("same","earlier","later")),"timing")
    return stat


def result():
    sealed()
    summaries=[]
    errors=[]
    for w in (300,900):
        a=load_rows(60,w)
        b=load_rows(300,w)
        outside=sorted(t for t in set(a)|set(b) if t<START)
        total=Counter()
        def record(y,c):
            summaries.append(dict(width=w,period=y,**{k:c[k] for k in FIELDS}))
        prior=compare(w,a,b,outside,errors)
        record("before",prior)
        for y,(s,e) in YEARS.items():
            stat=compare(w,a,b,range(s,e,w),errors)
            record(y,stat)
            for k,v in stat.items():
                if k.startswith("max_"):
                    total[k]=max(total[k],v)
                else:
                    total[k]+=v
        record("all",total)
        check(total["expected"]==(END-START)//w,"calendar size")
        combined=prior+total
        check((combined["left_bars"],combined["right_bars"])==(N[60],N[300]),"input partition")
        if w==300:
            check([combined[k] for k in ("boundary_both","receipt_same","boundary_right_only",
                  "boundary_left_only")]==[211626,211626,760,0],"06 clock")
            check(sum(combined["orphan"+str(i)] for i in range(5))==760,"isolated")
    return summaries,errors


if __name__=="__main__":
    rows,errors=result()
    output(OUT,"coverage",rows)
    if errors:
        output(LOCAL,"first_diff",errors)
    print("first comparison",[(r["width"],r["both_complete"],r["mismatch"]) for r in rows if r["period"]=="all"])
    check(not errors,"STOP: price mismatch")
