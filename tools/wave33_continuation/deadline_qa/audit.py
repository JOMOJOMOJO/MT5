"""Offline deadline regression. No terminal API. No outcomes used for selection."""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

if not __debug__:
    raise RuntimeError("Use python without -O")
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/"reports/qa/w33_wataame_deadline_05"
BASE = ROOT/"reports/backtest/runs"
OLD = BASE/"wave33_maturity_20261229"
RUNS = {"A": (OLD/"w33both_70363541",571), "AB": (OLD/"w33both_70363542",459),
        "inside": (BASE/"wave33_wataame_h1_01/w33both_935a8e01",524)}
FMT = "%Y.%m.%d %H:%M:%S"
PFX = "DAYTRADE_CLOSE_"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def stamp(ms):
    # Render recorded wall-clock fields without a host timezone conversion.
    return datetime.fromtimestamp(ms//1000, timezone.utc).strftime(FMT)


def rows(path, columns, sep=";"):
    with path.open(encoding="utf-8-sig",newline="") as fp:
        r = csv.reader(fp,delimiter=sep)
        h = next(r)
        ix = [h.index(k) for k in columns.split()]
        for x in r:
            if "daytrade" in path.name and x[3]=="DAYTRADE_RISK_FROZEN":
                assert x[4:7]==["actual weighted fill"," first fill deadline"," original SL and monetary R immutable"]
                x[4:7]=["frozen"]
            assert len(h)==len(x), (path.name,r.line_num)
            yield [x[i] for i in ix]


def audit(arm,folder,n):
    def path(k):
        return folder/(folder.name+"_"+k+".csv")
    def take(k,columns):
        return list(rows(path(k),columns))
    job=json.loads((folder/"job.json").read_text(encoding="utf-8-sig"))
    rev="a35c992f" if arm=="inside" else "3c654290"
    for name,field in [("Wave33Current","core"),("Wave33MaturityOneR","source")]:
        src=subprocess.check_output(["git","show",rev+":mql/Experts/"+name+".mq5"],cwd=ROOT)
        lf=src.replace(b"\r\n",b"\n")
        assert job[field+"_sha256"] in (sha(lf),sha(lf.replace(b"\n",b"\r\n")))
    for name in ("DayTradePartialStops.mqh","DayTradePartialExecution.mqh"):
        fn="mql/Include/Wave33Visual/"+name
        assert subprocess.check_output(["git","show",rev+":"+fn],cwd=ROOT).replace(b"\r\n",b"\n")==(
            ROOT/fn).read_bytes().replace(b"\r\n",b"\n")
    config=(folder/"inputs.set").read_text(encoding="utf-8-sig").splitlines()
    assert {"InpMaxHoldHours=24.0","InpCloseBeforeWeekend=false","InpScaleOut=false","InpStepSL=false","InpExitOnOppositeWave1=false"}.issubset(config)
    ids={s:(side,origin,signal) for s,side,origin,signal in rows(folder/"entry_changes.csv",
         "setup_after side origin signal",",") if s}
    day=take("daytrade","at time_msc setup_id event reason position_id first_fill_msc deadline_msc close_pending close_order")
    marks=defaultdict(list)
    for t,ms,s,e,why,pid,first,d,pending,order in day:
        assert t==stamp(int(ms)) and int(d)==int(first)+86400000
        marks[s].append((int(ms),e,why,pid,int(first),int(d),pending,order))
    raw=take("raw_deals","setup_id position_id deal_ticket order_ticket time_msc entry volume reason")
    trades=defaultdict(list)
    for s,pid,deal,order,ms,kind,v,reason in raw:
        trades[s].append((pid,deal,order,int(ms),kind,v,reason))
    assert len(trades)==len(ids)==n and set(trades)==set(marks)==set(ids)
    assert all(int(r[4])<1796083200000 for r in raw)  # 2026-12-01 exclusive
    assert len(set(r[1] for r in raw))==n and len(set(r[2] for r in raw))==len(raw)==2*n
    phases=take("relative_cost_risk","setup_id phase reason")
    phase=defaultdict(list)
    for s,e,reason in phases:
        phase[s].append(e)
        if e=="ORDER_SEND_RESULT":
            assert reason=="10009"
    assert set(phase)==set(ids)
    assert all(x==["SIZE_READY","ORDER_SEND","ORDER_SEND_RESULT","FILL","EXIT"] for x in phase.values())
    caps=take("wave1_cap","setup_id phase")
    assert Counter(s for s,k in caps if k=="FILL_OFF")==Counter(ids.keys())
    assert set(k for s,k in caps)=={"ORDER_OFF","FILL_OFF"}
    pre={s for s,k in caps if k=="ORDER_OFF"}
    assert pre>=set(ids)
    durations={}
    for s,pair in trades.items():
        a,b=pair
        assert a[0]==b[0] and a[4]=="DEAL_ENTRY_IN" and b[4]=="DEAL_ENTRY_OUT"
        assert a[5]==b[5] and a[3]<=b[3]
        t=datetime.strptime(stamp(a[3]),FMT)
        durations[s]=(a[3]+86400000,b[3],(t.weekday(),t.hour))
    controls={slot for d,end,slot in durations.values() if end>=d}
    records,requests=[],[]
    for s,(d,end,slot) in durations.items():
        a,b=trades[s]
        pid=a[0]
        tag=sha("|".join((*ids[s],str(a[3]))).encode())[:16]
        status="before" if end<d else "equal" if end==d else "after"
        events=marks[s]
        assert all(e[3:6]==(pid,a[3],d) for e in events)
        assert events[0][1]=="DAYTRADE_RISK_FROZEN" and events[-1][1]=="DAYTRADE_POSITION_CLOSED"
        assert events[0][0]==a[3] and events[-1][0]==end
        mid=events[1:-1]
        assert len(mid)%2==0 and (not mid if end<d else bool(mid))
        attempts=[]
        for q,ans in zip(mid[::2],mid[1::2]):
            ms=q[0]
            assert q[1:3]==(PFX+"REQUEST","TIME_LIMIT_24H") and q[6]=="true" and d<=ms<=end
            assert ans[0]==ms
            if ans[1]==PFX+"REJECTED":
                assert ans[2]=="Market closed" and ans[6]=="false"
                outcome="MARKET_CLOSED"
            else:
                assert ans[1]==PFX+"ACCEPTED" and ans[2]=="Request executed" and ans[7]==b[2]
                outcome="ACCEPTED"
            gap=ms-attempts[-1] if attempts else ""
            wait=ms//1000-attempts[-1]//1000 if attempts else ""
            assert not attempts or wait>=2
            attempts.append(ms)
            requests.append([arm,tag,pid,len(attempts),ms,stamp(ms),ms-d,gap,wait,outcome])
        route="NA"
        if attempts:
            route={"DEAL_REASON_SL":"STOP","DEAL_REASON_TP":"TARGET","DEAL_REASON_EXPERT":"EA"}[b[6]]
            assert (mid[-1][1]==PFX+"ACCEPTED")==(route=="EA")
        records.append([arm,tag,pid,a[3],d,end,status,int(end<d and slot in controls),len(attempts),
                        attempts[0] if attempts else "",route,
                        "NORMAL_BEFORE" if end<d else "UNKNOWN_FIRST_OPPORTUNITY"])
    census=Counter(("day",e[3]) for e in day)
    census.update(("risk",e) for _,e,_ in phases)
    census.update(("cap",e) for _,e in caps)
    census.update({("flow","pre_without_order"):len(pre-set(ids)),("flow","unfilled"):0,
                   ("flow","retry"):sum(r[3]>1 for r in requests),
                   ("flow","cancel_entry"):0,("flow","settled"):0})
    return records,requests,census,raw,ids,job


def local(arm,folder,n,requests,raw,ids,job):
    """Project the three completed reports and agent journal segments onto event data only."""
    c=Counter()
    cm=Path(os.environ["APPDATA"])/"MetaQuotes/Terminal/Common/Files"
    tag=folder.name
    for key in ["daytrade","raw_deals","wave1_cap","relative_cost_risk"]:
        fn=tag+"_"+key+".csv"
        assert (folder/fn).read_bytes().replace(b"\r\n",b"\n")== (cm/fn).read_bytes().replace(b"\r\n",b"\n")
    order=defaultdict(list)
    with (cm/(tag+"_events.csv")).open("rb") as fp:
        next(fp)
        for line in fp:
            kind=line.split(b";",2)[1].strip(b'"').decode()
            assert re.fullmatch("[A-Z0-9_]+",kind)
            c["event",kind]+=1
            if kind in ("ORDER","FILL","EXIT","SKIP","INVALIDATE"):
                data=next(csv.reader([line.decode("utf-8")],delimiter=";"))
                if kind in ("ORDER","FILL","EXIT"):
                    order[data[4]].append(kind)
                else:
                    why=re.match("[A-Z0-9_]+",data[3])
                    c[kind,why[0] if why else "OTHER"]+=1
    assert set(order)==set(ids) and all(v==["ORDER","FILL","EXIT"] for v in order.values())
    for name,field in [("partial","event"),("cost_contract","phase")]:
        vals=list(rows(cm/(tag+"_"+name+".csv"),field))
        c[name,"total"]=len(vals)
        c.update((name,k) for k, in vals)
    rt=Path(job["runtime"])
    native=json.loads((folder/"native.json").read_text(encoding="utf-8-sig"))
    assert job["report"]==tag+".htm"
    blob=(rt/job["report"]).read_bytes()
    assert sha(blob)==native["html_sha256"].lower()
    html=blob.decode("utf-16")
    orders=[]
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>",html,re.S|re.I):
        cells=re.findall("<td[^>]*>(.*?)</td>",tr,re.S|re.I)
        if len(cells)==11 and cells[2]=="XAUUSD+":
            orders.append(cells[1])
            c["html_order",cells[9]]+=1
    assert Counter(orders)==Counter(x[3] for x in raw)
    assert c["html_order","filled"]==2*n
    logs=list(rt.glob("Tester/Agent-*/logs/20261229.log"))
    assert len(logs)==1
    active=finished=False
    tape=[]
    with logs[0].open(encoding="utf-16") as fp:
        for ix,l in enumerate(fp,1):
            if not active:
                active=l.rstrip().endswith("InpRunTag="+tag)
                continue
            if "final balance" in l:
                finished=True
                break
            assert "InpRunTag=" not in l
            msg=l.rstrip().split("\t")[-1]
            if not re.match(r"^20\d\d\.\d\d\.\d\d \d\d:\d\d:\d\d   ",msg):
                continue
            sec,body=msg[:19],msg[22:]
            assert sec<"2026.12.01 00:00:00"
            if body.startswith("W33 "):
                continue
            event=body.split(" ")[0]
            c["journal","protective_trigger" if event in ("stop","take") else event]+=1
            if event=="failed":
                match=re.search(r"close #(\d+) .*\[Market closed\]",body,re.I)
                assert match,ix
                tape.append((sec,match[1],"MARKET_CLOSED",ix))
            elif event=="market" and "close #" in body:
                tape.append((sec,re.search(r"close #(\d+)",body)[1],"ACCEPTED",ix))
            elif event in ("stop","take"):
                tape.append((sec,re.search(r"triggered #(\d+)",body)[1],"STOP" if event=="stop" else "TARGET",ix))
    assert finished
    attempts=[x[:3] for x in tape if x[2] in ("MARKET_CLOSED","ACCEPTED")]
    assert attempts==[(q[5],q[2],q[-1]) for q in sorted(requests,key=lambda x:x[4])]
    ending={x[1]:(stamp(int(x[4])),x[7]) for x in raw if x[5]=="DEAL_ENTRY_OUT"}
    for sec,pid,kind,ix in tape:
        if kind!="MARKET_CLOSED":
            assert ending[pid]==(sec,{"STOP":"DEAL_REASON_SL","TARGET":"DEAL_REASON_TP",
                                      "ACCEPTED":"DEAL_REASON_EXPERT"}[kind])
    assert len(ending)==sum(x[2]!="MARKET_CLOSED" for x in tape)
    due={x[2] for x in requests}
    return c,[[arm,ix,sec,pid,k] for sec,pid,k,ix in tape if pid in due]


def encode(header,values):
    fp=io.StringIO()
    w=csv.writer(fp,lineterminator="\n")
    w.writerow(header.split())
    w.writerows(values)
    return fp.getvalue().encode()


def build(refresh):
    allr,allq,census,external,timeline=[],[],[],[],[]
    for a,(folder,n) in RUNS.items():
        r,q,c,raw,ids,job=audit(a,folder,n)
        if refresh:
            counts,log=local(a,folder,n,q,raw,ids,job)
            external.extend([[a,k,v,num] for (k,v),num in sorted(counts.items())])
            timeline.extend(log)
        allr.extend(r)
        allq.extend(q)
        census.extend([[a,k,v,num] for (k,v),num in sorted(c.items())])
    head="arm source event count"
    if refresh:
        yield "local_counts.csv",encode(head,external)
        yield "agent_sequence.csv",encode("arm line second pid event",timeline)
    else:
        external=list(rows(OUT/"local_counts.csv",head,","))
        timeline=list(rows(OUT/"agent_sequence.csv","arm line second pid event",","))
    events={(a,k,v):int(num) for a,k,v,num in external}
    for a,k,v,num in census:
        if k=="day":
            assert events[a,"event",v]==num
    for a,(_,n) in RUNS.items():
        assert events[a,"html_order","filled"]==n*2
        assert events[a,"partial","total"]==0
        assert all(events[a,"event",k]==n for k in ("FILL","ORDER","EXIT"))
    for a,_,pid,_,d,end,status,_,count,_,route,_ in allr:
        if not count:
            continue
        t=[(int(ix),sec,kind) for arm,ix,sec,p,kind in timeline if arm==a and p==pid]
        assert t==sorted(t)
        expected=[(q[5],q[-1]) for q in allq if q[0]==a and q[2]==pid]
        if route!="EA":
            expected.append((stamp(end),route))
        assert [(sec,k) for ix,sec,k in t]==expected
    unique=defaultdict(list)
    for r in allr:
        unique[r[1]].append(r)
    for group in unique.values():
        assert len({x[0] for x in group})==len(group)
        assert len({(x[3],x[4],x[5],x[10]) for x in group})==1
    print("opportunities",len(unique),"multiplicity",Counter(map(len,unique.values())))
    assert len(unique)==573
    assert len({g[0][1] for g in unique.values() if g[0][6]=="after"})==4
    for a in RUNS:
        assert len({r[2] for r in allr if r[0]==a and r[6]=="after"})==4
        assert sum(r[0]==a and r[6]=="equal" for r in allr)==0
        assert sum(r[0]==a and r[-1]=="MARKET_CLOSED" for r in allq)==113
        assert sum(r[0]==a and r[-1]=="ACCEPTED" for r in allq)==1
        assert sum(r[0]==a and r[7]!="" and r[7]<2000 for r in allq)==47
    print("unique late",sum(g[0][6]!="before" for g in unique.values()),
          "controls",sum(any(x[7] for x in g) for g in unique.values()))
    print("min retry msec",min(q[7] for q in allq if q[7]!=""))
    yield "positions.csv",encode("arm opportunity pid first_ms deadline_ms end_ms status control requests first_request_ms route finding",allr)
    yield "requests.csv",encode("arm opportunity pid attempt ms second overdue_ms gap_ms gap_clock_s response",allq)
    yield "census.csv",encode(head,census)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--local",action="store_true",help="Also re-check archived original logs on this host")
    cli.add_argument("--out",type=Path,help="New output directory instead of comparison")
    opt=cli.parse_args()
    data=dict(build(opt.local))
    for name,b in data.items():
        if opt.out:
            opt.out.mkdir(exist_ok=True,parents=True)
            with (opt.out/name).open("xb") as target:
                target.write(b)
        else:
            assert (OUT/name).read_bytes()==b,name
    print("PASS",len(data),"tables")
