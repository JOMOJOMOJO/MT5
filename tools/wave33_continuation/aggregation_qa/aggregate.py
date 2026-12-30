"""Aggregate each route independently from accepted bars. No joining or imputation."""
import csv
import json
import hashlib
from collections import Counter,defaultdict
from decimal import Decimal
from datetime import datetime,timezone
from scope17 import HERE,START,END,YEARS,OUT,LOCAL,N,check,epoch,read,output,source,sha,inventory

ROUTES=((60,300),(300,300),(60,900),(300,900))


def bucket(t,width):
    return t//width*width


def period(t):
    return next((y for y,(a,b) in YEARS.items() if a<=t<b),0)


def code():
    return [dict(name=p.name,sha=hashlib.sha256(p.read_text(encoding="utf8").encode()).hexdigest())
            for p in (HERE/"aggregate.py",HERE/"test17.py")]


def rows(tf):
    path=source("lower_bars" if tf==60 else "upper_bars")
    with path.open(encoding="utf-8-sig",newline="") as fp:
        r=csv.reader(fp,delimiter=";")
        check(next(r)==["symbol","tf","bar_time","closed_at","known_at","open","high","low","close"],"header")
        for sym,name,t,end,at,*values in r:
            check(sym=="XAUUSD+" and name=="PERIOD_M"+str(tf//60),"identity")
            check("2023.12.01"<=at<"2026.12.01" and "2023.11.30"<=t<"2026.12.01","archive range")
            p=tuple(Decimal(v)*100 for v in values)
            check(len(p)==4 and all(v.is_finite() and v==int(v) for v in p),"point")
            yield epoch(t),epoch(end),epoch(at),tuple(map(int,p))


class Fold:
    def __init__(self,tf,width):
        self.tf=tf
        self.width=width
        self.k=width//tf
        self.start=None
        self.items=[]

    def record(self):
        if not self.items:
            return None
        bars=self.items
        last=bars[-1]
        a=self.start
        end=a+self.width
        mask=sum(1<<((b[0]-a)//self.tf) for b in bars)
        full=mask==(1<<self.k)-1
        known=max(end,max(b[2] for b in bars)) if full else None
        price=(bars[0][3][0],max(b[3][1] for b in bars),min(b[3][2] for b in bars),last[3][3]) if full else None
        return a,end,mask,last[2],known,price

    def feed(self,b):
        t,end,at,(o,h,l,c)=b
        check(t%self.tf==0 and end==t+self.tf and at>=end,"clock")
        check(0<l<=min(o,c)<=max(o,c)<=h,"ohlc")
        if self.items:
            prev=self.items[-1]
            if t==prev[0]:
                raise ValueError("duplicate" if b[3]==prev[3] else "correction")
            check(t>prev[0],"late")
            check(at>=prev[2],"receipt")
        a=bucket(t,self.width)
        if self.start!=a:
            self.start=a
            self.items=[]
        self.items.append(b)
        if len(self.items)==self.k:
            return self.record()


def prefix(tf,width,items):
    def replay(seq,n):
        f=Fold(tf,width)
        published=[]
        for i in range(n):
            result=f.feed(seq[i])
            if result:
                published.append(result)
        return published,f.record()
    seq=list(items)
    end=items[-1][1]
    seq.append((end,end+tf,max(end+tf,items[-1][2]),(12,13,10,11)))
    for n in (len(items)-1,len(items)):
        original=replay(seq,n)
        changed=seq[:n]+[(t,e,a,(5,8,1,2)) for t,e,a,p in seq[n:]]
        check(original==replay(seq[:n],n)==replay(changed,n),"prefix")
        check(len(original[0])==int(n==len(items)),"premature")
    check(replay(seq,len(seq))[0][0]==original[0][0],"overwrite")


def data(tf,w):
    return LOCAL/f"r{tf}_{w}.jsonl"


def build(tf):
    streams={w:Fold(tf,w) for t,w in ROUTES if t==tf}
    files={w:data(tf,w).open("x",encoding="utf8",newline="") for w in streams}
    months=defaultdict(set)
    last_day={}
    stats=defaultdict(Counter)
    def emit(w,r):
        files[w].write(json.dumps(r,separators=(",",":"))+"\n")
    n=0
    try:
        for b in rows(tf):
            t,e,at,p=b
            n+=1
            y=period(t)
            counts=stats[y]
            counts["received"]+=1
            counts["delayed"]+=int(at>e)
            counts["max_lag"]=max(counts["max_lag"],at-e)
            check(START<=at<END,"receipt bound")
            for w,f in streams.items():
                prev=f.items[-1] if f.items else None
                if w==300 and prev:
                    counts["same_second"]+=int(at==prev[2])
                if prev and f.start!=bucket(t,w) and len(f.items)<f.k:
                    emit(w,f.record())
                r=f.feed(b)
                if r:
                    emit(w,r)
                    m=r[0]//86400
                    if y and last_day.get(w)!=m:
                        month=datetime.fromtimestamp(r[0],timezone.utc).strftime("%Y%m")
                        if month not in months[w]:
                            prefix(tf,w,f.items)
                            months[w].add(month)
                        last_day[w]=m
        for w,f in streams.items():
            if f.items and len(f.items)<f.k:
                emit(w,f.record())
        check(n==N[tf],"count")
    except Exception as error:
        output(LOCAL,"first_input_error",[dict(tf=tf,line=n+1,error=str(error))])
        raise
    finally:
        for file in files.values():
            file.close()
    summaries=[]
    for y in (0,*YEARS):
        s=stats[y]
        summaries.append(dict(tf=tf,year=y,**{k:s[k] for k in ("received","delayed","max_lag","same_second")}))
    seals=[]
    for w in streams:
        m=len(months[w])
        check(m==36,"prefix coverage")
        seals.append(dict(tf=tf,width=w,sha=sha(data(tf,w)),cuts=2*m,altered=2*m))
    return summaries,seals


def main():
    check(inventory()==read(OUT/"manifest.csv"),"archive drift")
    output(OUT,"model",code())
    summaries=[]
    seals=[]
    for tf in N:
        records,s=build(tf)
        summaries.extend(records)
        seals.extend(s)
    output(OUT,"source_clocks",summaries)
    output(OUT,"seal",seals)
    print("sealed",len(seals),"cuts",sum(s["cuts"] for s in seals))


if __name__=="__main__":
    main()
