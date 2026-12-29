"""Offline equivalence check. Inputs must be exported, period-limited QA artifacts."""
from collections import Counter
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from source import ROOT, require

TAG="w33both_935a8e01"
BASE=ROOT/"reports/backtest/runs/wave33_wataame_h1_01"/TAG
OLD=ROOT/"reports/backtest/analysis/wave33_wataame_structure_01"
QA=ROOT/"reports/qa/w33_wataame_observer_07"
HASHES={name:sha for sha,name in (x.split() for x in (OLD/"inputs.sha256").read_text().splitlines())}
EXPECT={"SIGNAL":1620,"RISK_CHECK":1620,"MATURITY_CHECK":742,"H1_PREORDER":571,
        "inside":47,"ORDER":524,"FILL":524,"expired":226,"room":878,"A":171}
TRACK=set(("SIGNAL INVALIDATE SKIP RISK_CHECK MATURITY_CHECK H1_PREORDER ORDER FILL ORDER_REJECTED "
           "SIGNAL_CONFLICT_BLOCKED OPPOSITE_W1_CONFLICT LOWER_STRUCTURE_LOST "
           "WAVE1_EXTENSION_STARTED LOWER_STRUCTURE_CONFIRMED").split())
OMIT={"realized_r","execution_net_cash","opposite_exit_net_estimate","profit"}
START=1701388800
STOP=1796083200


def epoch(text):
    return int(datetime.strptime(text,"%Y.%m.%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def feed(h,fields):
    # Canonical field boundaries include empty values, order and original decimal text.
    h.update(("\x1f".join(fields)+"\n").encode())


def table(path,kind):
    h=hashlib.sha256()
    counts=Counter()
    keys={}
    first={}
    n=0
    with path.open(encoding="utf-8-sig",newline="") as f:
        rows=csv.reader(f,delimiter=";",strict=True)
        head=next(rows)
        require(len(set(head))==len(head),"duplicate columns")
        keep=[i for i,k in enumerate(head) if k not in OMIT]
        feed(h,[head[i] for i in keep])
        for n,row in enumerate(rows,1):
            require(len(row)==len(head),f"{kind} fields {n}")
            feed(h,[row[i] for i in keep])
            if kind=="events":
                at,k,_,why,sid=row[:5]
                if k not in TRACK:
                    continue
                counts[k]+=1
                t=epoch(at)
                require(START<=t<STOP,"event outside scope")
                rev=row[head.index("wave1_revision")]
                keys[n]=(t,k,sid,rev)
                if k=="INVALIDATE" and why=="INITIAL_MOVE_MISSED":
                    counts["expired"]+=1
                if k=="SKIP":
                    reason=why.split()[0]
                    counts[{"WAVE1_ROOM_TOO_SMALL":"room","W2_LATE_WEAK":"A",
                            "W1_BEYOND_H1_INSIDE":"inside"}.get(reason,"other")]+=1
            else:
                k=row[head.index("entry")]
                t=int(row[head.index("time_msc")])//1000
                require(START<=t<STOP,"deal outside scope")
                counts[k]+=1
                first.setdefault(row[head.index("position_id")],[]).append(k)
    if kind=="events":
        for k,v in EXPECT.items():
            require(counts[k]==v,f"{k}: {counts[k]} != {v}")
    else:
        require(n==1048 and len(first)==524 and all(x==["DEAL_ENTRY_IN","DEAL_ENTRY_OUT"]
                for x in first.values()),"deal population")
    return {"rows":n,"fields":len(keep),"sha256":h.hexdigest(),"counts":dict(counts)},keys


def match(expected,actual):
    for k in expected:
        require(actual.get(k)==expected[k],"different "+k)
    require(set(actual)==set(expected),"extra artifact")


def signature(folder,tag,baseline=False):
    result={}
    for kind in ("lower_bars","upper_bars","events"):
        file=folder/f"{tag}_{kind}.csv"
        if baseline or kind!="events":
            digest=sha(file)
            require(digest==HASHES[f"{TAG}_{kind}.csv"],kind+" input mismatch")
            if kind!="events":
                result[kind]=digest
    result["events"],keys=table(file,"events")
    raw=(BASE if baseline else folder)/f"{tag}_raw_deals.csv"
    result["raw_deals"],_=table(raw,"raw_deals")
    return result,keys


def inspect(path,tag,keys,ledger_count,months=36):
    require(path.stat().st_size<=16777216,"byte cap")
    lines=path.read_text(encoding="utf-8-sig").splitlines()
    require(0<len(lines)<=120001,"observer row cap")
    end=lines.pop().split(";")
    require(len(end)==7 and end[:3]==["END",str(len(lines)),"0"] and
            end[4:]==[str(ledger_count),"COMPLETE",tag],"missing/incomplete footer")
    polls=int(end[3])
    windows={}
    totals={}
    samples=Counter()
    seen={}
    alerts=Counter()
    last_event=0
    sampled=set()
    detailed=set()
    for seq,s in enumerate(lines,1):
        a=s.split(";")
        require(a[0]==str(seq),"observer sequence")
        k=a[1]
        require(len(a)=={"W":15,"M":16,"E":16,"S":7,"B":9}.get(k,-1),"observer schema "+k)
        if k=="M":
            m,tf,*values=map(int,a[2:])
            require((m,tf) not in totals and min(values)>=0,"summary duplicate")
            totals[m,tf]=values
            continue
        poll=int(a[2])
        require(0<=poll<=polls and (poll or k=="E"),"poll")
        if k=="W":
            tick,now,tf,before,current,after,rc,err,first,last,count,gap=map(int,a[3:])
            require(tf in (2,3) and (poll,tf) not in windows and START<=now<STOP,"window")
            require(after==(before if rc<0 else current) and 0<=count<=max(rc,0),"watermark")
            windows[poll,tf]=(tick,now)
            if rc in (-1,0) or current==0 or gap:
                alerts[f"tf{tf}_window"]+=1
        elif k=="S":
            m,close,up,low=map(int,a[3:])
            require(0<up<low and close%300==0 and (poll,3) in windows,"sample")
            require(0<=m<months and (poll,low) not in sampled,"repeat sample")
            sampled.add((poll,low))
            samples[m]+=1
        elif k=="B":
            step,tf,close,ok,m5=map(int,a[3:8])
            require((poll,tf) in windows and ok in (0,1) and step>0,"bar")
            if ok and tf==3:
                detailed.add((poll,step))
                require((a[8]=="PROCESSED")==(m5==close-close%300),"bar status")
        else:
            tick,t,row,step,bar,m5=map(int,a[3:9])
            state,event,sid,rev=a[9:13]
            require(row>last_event and keys.get(row)==(t,event,sid,rev),"event binding "+str(row))
            last_event=row
            seen[row]=True
            if event in ("SIGNAL","H1_PREORDER","ORDER"):
                require((tick,t)==windows.get((poll,3)) and step>0 and 0<bar<=t,"decision linkage")
                require(state in ("PROCESSED","UNPROCESSED","UNKNOWN") and
                        (state=="PROCESSED")==(m5==bar-bar%300),"decision state")
                m5poll,m5step=map(int,a[14:])
                if state=="PROCESSED":
                    require(0<m5poll<=poll and m5step>0 and (m5poll<poll or m5step<step),"M5 order")
                if state!="PROCESSED":
                    alerts[event+"_"+state]+=1
    require(sampled<=detailed,"sample lacks accepted M1")
    require(keys.keys()==seen.keys(),"event coverage")
    require(set(totals)=={(m,f) for m in range(months) for f in range(4)},"monthly coverage")
    for f in range(4):
        require(sum(totals[m,f][0] for m in range(months))==polls,"poll totals")
    for m in range(months):
        require(totals[m,3][-1]==samples[m]==10,"sample coverage")
    require(all(windows.get((poll,5-f))==pair for (poll,f),pair in windows.items()),"unpaired windows")
    return dict(alerts)


def verify_candidate(folder,tag):
    require(re.fullmatch("w33obs7_[0-9a-f]{8}",tag),"invalid run tag")
    ref=json.loads((QA/"reference.json").read_text())
    config=(BASE/f"{TAG}_config.csv").read_text(encoding="utf-8-sig").replace(TAG,tag)
    require((folder/f"{tag}_config.csv").read_text(encoding="utf-8-sig")==config,"different EA config")
    for name in ("inputs.set","tester_public.ini"):
        expected=(BASE/name).read_text(encoding="utf-8-sig").replace(TAG,tag).replace("Wave33MaturityOneR","Wave33EntryObserver")
        require((folder/name).read_text(encoding="utf-8-sig")==expected,"different "+name)
    actual,keys=signature(folder,tag)
    match(ref,actual)
    alerts=inspect(folder/f"{tag}_observer.csv",tag,keys,actual["events"]["rows"])
    print("RECORDS_EQUAL",json.dumps(alerts,sort_keys=True))
    require(not any(k.startswith(("SIGNAL","H1_PREORDER","ORDER")) for k in alerts),
            "inspect decision with incomplete M5")
    if alerts:
        raise ValueError("STOP: inspect windows, including session gaps")
    print("No trading promotion or launch permission.")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--reference",type=Path)
    cli.add_argument("--tag")
    cli.add_argument("--candidate",type=Path)
    args=cli.parse_args()
    if args.reference and not args.candidate and not args.tag:
        actual,_=signature(args.reference,TAG,True)
        match(json.loads((QA/"reference.json").read_text()),actual)
        print("REFERENCE_OK")
    elif args.candidate and args.tag and not args.reference:
        verify_candidate(args.candidate,args.tag)
    else:
        cli.error("provide --reference DIR or --candidate DIR --tag TAG")
