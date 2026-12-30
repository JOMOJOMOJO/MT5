"""Build the evaluation side separately from the minimal seed file."""
from scope15 import LOCAL,OUT,SIX,TOTAL,HERE,c,epoch,Counter,guard,read,write,check,sha,digest


def freeze():
    guard()
    refs=read(SIX/"cases.csv")
    base={r["sid"]:r for r in read(c.LOCAL/"inside.csv")}
    check(len(base)==4035 and len(refs)==len({r["setup"] for r in refs})==1846,"cardinality")
    check(Counter(r["kind"] for r in refs)==TOTAL,"strata")
    exceptions=read(SIX/"exceptions.csv")
    flagged={x["setup"] for x in exceptions}
    check(len(flagged)==len(exceptions)==2 and all(x["rule"]=="fresh_preknown_cross" for x in exceptions)
          and flagged=={v["setup"] for v in read(SIX/"switches.csv")},"unexplained 06 exception")
    rows=[]
    subjects=[]
    for v in refs:
        s=base[v["setup"]]
        k=s["key"]
        year=int(v["accepted"][:4])+int(v["accepted"][5:7]=="12")
        check(int(v["checks_failed"])==int(v["setup"] in flagged) and int(s["known"])<=int(s["bar"]) and
              int(s["seen"])<=epoch(v["accepted"]) and 2024<=year<=2026,"seed")
        rows.append(dict(key=k,sid=v["setup"],kind=v["kind"],method=v["method"],year=year,
                         side="LONG" if s["d"]=="1" else "SHORT",start=int(s["seen"]),end=epoch(v["accepted"]),
                         quality="mixed" if int(s["origin"])>=epoch("2024.06.24") else "generated_or_transition",
                         lag=v["lag_s"],late_choice=v["checks_failed"]))
        subjects.append({f:s[f] for f in ("key","d","origin","price","bar","seen","known")})
    high=comp=0
    for r in sorted(rows,key=lambda v:(v["start"],v["key"])):
        if r["start"]>high:
            comp+=1
        r["chain"]=comp
        high=max(high,r["end"])
    write(LOCAL,"reference",rows)
    write(LOCAL,"seeds",sorted(subjects,key=lambda v:v["key"]))
    write(OUT,"population",[dict(group=g,n=sum(r["kind"]==g for r in rows),
               chains=len({r["chain"] for r in rows if r["kind"]==g})) for g in TOTAL])
    write(OUT,"frozen",[dict(name=p.name,sha=sha(p)) for p in (LOCAL/"reference.csv",LOCAL/"seeds.csv",SIX/"exceptions.csv",SIX/"switches.csv")])
    print("cases",len(rows),"components",comp)


if __name__=="__main__":
    freeze()
