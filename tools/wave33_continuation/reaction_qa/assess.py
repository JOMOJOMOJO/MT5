"""Post-seal validation of immutable events and the original five rungs. No P&L."""
from collections import Counter
from itertools import zip_longest
import csv
import json
from scope15 import LOCAL,OUT,OLD,SIX,RUN,c,epoch,read,write,sha,check
from project import sealed,inputs
from trace15 import pt
from compare import reference,canon
from adapter import events

LADDER={"floor":674,"sl_pad":14,"ask":25,"close":160,"plan":5}


def references():
    for row in read(OUT/"frozen.csv"):
        p=(SIX if row["name"] in ("switches.csv","exceptions.csv") else LOCAL)/row["name"]
        check(sha(p)==row["sha"],"reference drift")
    return {r["key"]:r for r in read(LOCAL/"reference.csv")}


def legacy(d,p,w,l,c,e,sl,s):
    ask=s if d>0 else 0
    def diff(x):
        return d*(p+sl-2*x)
    tick=l+d
    risk=d*(tick-w)+30
    return dict(margin_tick=diff(tick),margin_quote=diff(tick+ask),margin_close=diff(c+ask),
                margin_plan=diff(e),stage="floor" if risk>0 and d*(p-tick)<risk else
                "sl_pad" if diff(tick)<0 else "ask" if diff(tick+ask)<0 else
                "close" if diff(c+ask)<0 else "plan")


def quotes(ref):
    ids={r["sid"]:k for k,r in ref.items()}
    observed={}
    for k,n,r in events("inside",ids,{"SIGNAL","ORDER"}):
        key=k,r["event_type"]
        check(key not in observed,"duplicate event")
        observed[key]=(epoch(r["event_at"]),pt(r["entry_price"]),pt(r["sl_price"]),round(float(r["spread_points"])))
    with (RUN/(c.TAGS["inside"]+"_raw_deals.csv")).open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f,delimiter=";"):
            if r["entry"]=="DEAL_ENTRY_IN":
                key=ids[r["setup_id"]],"deal"
                check(key not in observed,"duplicate deal")
                observed[key]=(int(r["time_msc"])//1000,pt(r["price"]))
    return observed


def verify():
    seeds=inputs()
    sealed()
    ref=references()
    expected=reference(list(ref.values()))
    market=quotes(ref)
    keep="kind period stage line_pt close_pt sl_pt spread plan_pt margin_tick margin_quote margin_close margin_plan".split()
    with (OLD/"cases.csv").open(encoding="utf-8-sig",newline="") as f:
        orig={r["setup"]:{k:r[k] for k in keep} for r in csv.DictReader(f)}
    check(len(orig)==1628 and ref.keys()==seeds.keys(),"population")
    results=[]
    for t in (LOCAL/"projection.jsonl").open():
        r=json.loads(t)
        k=r["key"]
        d=seeds[k].d
        a=ref[k]
        old=orig.get(a["sid"])
        room=a["kind"]=="room"
        filled=a["kind"]=="filled"
        expired=a["kind"]=="expired"
        failures=[]
        def test(ok,why):
            if not ok:
                failures.append(why)
        trace=r["events"]
        mismatches=[i for i,(x,y) in enumerate(zip_longest([canon(v) for _,v in expected[k]],
                              [canon(e) for e in trace]),1) if x!=y]
        test(not mismatches,"event")
        test(r["end"][0]==int(a["end"]) and
             trace[-1][1]==("INVALIDATE" if expired else "SIGNAL"),"time")
        last=r["steps"][-1]
        cur=last.get("cur",{})
        method=cur.get("m","none") if cur.get("why")!="cancelled" else "none"
        test(method==a["method"],"method")
        test(bool(old)==(room or filled or expired),"stratum")
        if old:
            test(old["kind"]==a["kind"] and int(old["period"])+1==int(a["year"]),"year")
        late=int(not expired and cur.get("why")=="not_selected")
        test(late==int(a["late_choice"]),"choice")
        stage=a["kind"]
        entry=sl=spread=fill=""
        if not expired:
            when,entry,sl,spread=market[k,"SIGNAL"]
            test(when==int(a["end"]) and sl==last["w"]-d*(30+spread),"recorded_pad")
            m=legacy(d,last["peak"],last["w"],cur["l"],last["c"],entry,sl,spread)
            test((m["margin_plan"]<0)==room,"margin")
            if room:
                stage=m["stage"]
                test(stage==old["stage"],"rung")
            if old:
                for f,v in dict(line_pt=cur["l"],close_pt=last["c"],plan_pt=entry,spread=spread,sl_pt=sl,
                                **{f:v for f,v in m.items() if f!="stage"}).items():
                    test(int(float(old[f]))==v,f)
            if filled:
                tm,fill=market[k,"deal"]
                test((tm,fill)==(when,entry)==market[k,"ORDER"][:2],"fill")
        else:
            group="inactive" if method=="none" else "already_beyond" if d*(last["c"]-cur["l"])>0 else "not_beyond"
            test(group==old["stage"],"expired")
        results.append(dict(key=k,stage=stage,events=len(trace),first_event=mismatches[0] if mismatches else 0,
                            late=late,plan=entry,sl=sl,spread=spread,fill=fill,fail="|".join(failures)))
    check(len(results)==len({x["key"] for x in results})==1846,"missing row")
    write(LOCAL,"first",results)
    counts=Counter(r["stage"] for r in results if ref[r["key"]]["kind"]=="room")
    flags=Counter(f for r in results for f in r["fail"].split("|") if f)
    row=dict(n=len(results),events=sum(x["events"] for x in results),late=sum(x["late"] for x in results),
             failed=sum(bool(x["fail"]) for x in results),**{k:counts[k] for k in LADDER})
    write(OUT,"verification",[row])
    print(row,flags)
    check(not flags and counts==LADDER,"STOP: first result retained")


if __name__=="__main__":
    verify()
