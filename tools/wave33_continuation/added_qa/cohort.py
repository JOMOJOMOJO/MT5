"""Cohort selection and hash validation. No outcome or peer supplied to the emulator."""
import csv
from collections import Counter
from decimal import Decimal
import os
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
PRE=HERE.parent/"confirmed_qa"
sys.path[:0]=[str(PRE),str(HERE.parent/"lane_qa")]
from scope import (check, read, write, sha, digest, epoch, sealed, ROOT,
                   OUT as LAST, LOCAL as PRELOCAL, LANES, MODEL)
from inputs import TAGS, settings, FOLDERS, SAME

OUT=ROOT/"reports/qa/w33_wataame_added_13"
LOCAL=OUT/"local"
ARMS=tuple(TAGS)
PAIRS=(("base","A"),("A","AB"))
CM=Path(os.environ.get("W33_REPLAY_LOGS",str(Path(os.environ.get("APPDATA",""))/"MetaQuotes/Terminal/Common/Files")))


def path(a,name):
    return CM/(TAGS[a]+"_"+name+".csv")


def inputs():
    sealed()
    sources=read(LANES/"inputs.csv")
    hashes=[]
    for r in sources:
        a=r["arm"]
        check(TAGS[a]==r["tag"] and settings(a)==settings("inside"),"settings")
        for f in ("upper_bars","lower_bars","events","sizes","raw_deals","inputs.set","tester_public.ini"):
            p=FOLDERS[a]/f if "." in f else path(a,"relative_cost_risk" if f=="sizes" else f)
            check(r[f]==sha(p),"hash "+a+" "+f)
        hashes.append({k:r[k] for k in ("arm","tag","upper_bars","lower_bars","events","sizes","inputs.set","tester_public.ini")})
    check(len(hashes)==4 and len({(r["upper_bars"],r["lower_bars"]) for r in hashes})==1,"bar drift")
    return hashes


def files():
    refs=[OUT/"PLAN.md",LANES/"keys.csv",LANES/"competition.csv",MODEL/"RelativeCostRisk.mqh",
          PRE.parent/"lane_qa/inputs.py",*sorted(PRE.glob("*.py"))]
    return [dict(file=p.relative_to(ROOT).as_posix(),sha=digest(p.read_text(encoding="utf8"))) for p in refs]


def guard():
    check(read(OUT/"sources.csv")==files() and inputs()==read(OUT/"hashes.csv"),"drift")
    for r in read(OUT/"frozen.csv"):
        check(sha(LOCAL/r["name"])==r["sha"],"cohort drift")


def select():
    # Read the four eligibility bits first. Omit every common skip before decoding its key.
    flags={}
    keys={}
    common=0
    with (LANES/"keys.csv").open("rb") as f:
        check(next(f).rstrip().endswith(b"base,A,AB,inside"),"columns")
        for line in f:
            raw,*values=line.rstrip().rsplit(b",",4)
            bits=tuple(v==SAME.encode() for v in values)
            if all(bits):
                common+=1
                continue
            k,d,t,o,h,p,b,seen=raw.decode().split(",")
            key=(d,t,Decimal(o),h,Decimal(p),b)
            check(k not in flags and key not in keys,"ambiguous")
            keys[key]=(k,seen)
            flags[k]=dict(zip(ARMS,bits))
    check(len(keys)+common==4245,"break population")
    # Only position flags, no rows for common monitoring exclusions. Do not retain IDs
    # for common skips. The stage for all other skips follows 08's no-pending audit.
    positions={a:set() for a in ARMS}
    owners={}
    with (LANES/"competition.csv").open("rb") as fp:
        next(fp)
        for line in fp:
            b=line.split(b",",12)
            if b[11]!=b"position":
                continue
            a=b[0].decode()
            k=b[3].decode()
            positions[a].add(k)
            if k in flags:
                owners[a,k]=b[8].decode()
    summary=[]
    targets=[]
    strata=Counter()
    for a,b in PAIRS:
        group=a+"_"+b
        flow=Counter()
        for (side,t,o,h,p,bar),(k,at) in keys.items():
            before,after=flags[k][a],flags[k][b]
            if before==after:
                continue
            way="added" if before else "removed"
            blocked=a if before else b
            stage="position" if k in positions[blocked] else "monitor"
            yr=int(at[:4])+int(at[5:7]=="12")
            strata[group,way,yr,side,stage]+=1
            flow[way]+=1
            if before:
                targets.append(dict(pair=group,key=k,source=a,dest=b,stage=stage,owner=owners.get((a,k),"")))
        remain=common+sum(m[a] and m[b] for m in flags.values())
        def still(k):
            return k not in flags or (flags[k][a] and flags[k][b])
        pm=sum(still(k) for k in positions[a]-positions[b])
        mp=sum(still(k) for k in positions[b]-positions[a])
        summary.append(dict(pair=group,added=flow["added"],removed=flow["removed"],
                            net=flow["added"]-flow["removed"],both_skipped=remain,
                            position_to_monitor=pm,monitor_to_position=mp))
    return keys,flags,targets,summary,strata,common


def breaks(a,keys,flags):
    seeds=[]
    mapped={}
    skipped=set()
    with path(a,"events").open("rb") as f:
        fields=next(f).decode("utf-8-sig").strip().split(";")
        for line in f:
            head=line.split(b";",5)
            kind=head[1].strip(b'"')
            if kind==b"SKIP" and head[3].strip(b'"')==SAME.encode():
                sid=head[4].strip(b'"').decode()
                if sid in mapped:
                    skipped.add(mapped[sid])
            if kind!=b"WAVE1_BREAK":
                continue
            v=line.split(b";")
            def get(name):
                return v[fields.index(name)].strip(b'"').decode()
            key=(get("direction"),get("wave1_start_time"),Decimal(get("wave1_start_price")),
                 get("upper_break_level_time"),Decimal(get("upper_break_level")),get("upper_break_bar_time"))
            if key not in keys:
                continue
            k,seen=keys[key]
            sid=get("setup_id")
            check(sid not in mapped and get("event_at")==seen==get("candidate_detected_at")
                  and "2023.12.01"<=seen<"2026.12.01","clock")
            mapped[sid]=k
            if flags[k][a]:
                continue
            known=epoch(get("wave1_start_known_at"))
            check(epoch(key[1])<=known<=epoch(seen) and epoch(key[5])+300<=epoch(seen),"known")
            seeds.append(dict(key=k,sid=sid,d=1 if key[0]=="LONG" else -1,origin=epoch(key[1]),
                              price=str(key[2]),bar=epoch(key[5]),seen=epoch(seen),known=known))
    check(len(mapped)==len(keys) and set(mapped.values())==set(flags),"nonunique "+a)
    check(skipped=={k for k,r in flags.items() if r[a]},"acceptance "+a)
    return seeds


def freeze():
    hashes=inputs()
    keys,flags,targets,summary,strata,common=select()
    tables={a:breaks(a,keys,flags) for a in ARMS}
    unique=len({x["key"] for x in targets})
    for a,seeds in tables.items():
        write(LOCAL,a,seeds)
    write(LOCAL,"targets",targets)
    write(OUT,"frozen",[dict(name=n+".csv",sha=sha(LOCAL/(n+".csv"))) for n in (*ARMS,"targets")])
    write(OUT,"sources",files())
    write(OUT,"hashes",hashes)
    write(OUT,"cohorts",summary)
    write(OUT,"population",[dict(common_skips=common,matched=len(keys),unique=unique,
                                 repeated=len(targets)-unique,**{a:len(t) for a,t in tables.items()})])
    write(OUT,"strata",[dict(pair=g,way=w,year=y,side=d,stage=t,n=n)
                        for (g,w,y,d,t),n in sorted(strata.items())])
    print(summary,unique,common,strata)


if __name__=="__main__":
    freeze()
