"""Audit recorded clocks and event versions, never classify by trade outcomes."""
import argparse
from collections import Counter, defaultdict
import csv
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from wataame_structure import ROOT, OUT as OLD, TAG, RUN, Bars, epoch, pts, stamp

OUT=ROOT/'reports/qa/w33_wataame_entry_06'
H1=RUN.parent
T=lru_cache(None)(epoch)
END=T("2026.12.01 00:00:00")

def events(path):
    keep=set("""WAVE1_BREAK WAVE1_PEAK_CONFIRMED WAVE1_EXTENSION_PREVIOUS_ANCHORS
        WAVE1_EXTENSION_STARTED WAVE1_EXTENDED_CONFIRMED WAVE2_EXTREME FIB_TOUCH
        LOWER_STRUCTURE_CONFIRMED LOWER_STRUCTURE_LOST PIVOT_TRIGGER SIGNAL INVALIDATE
        OPPOSITE_W1_CONFLICT RISK_CHECK MATURITY_CHECK H1_PREORDER SKIP ORDER FILL""".split())
    fields="""event_at event_type reason setup_id direction upper_break_level upper_break_level_time
        upper_break_level_known_at upper_break_bar_time upper_break_confirmed_at wave1_start_time
        wave1_start_price wave1_start_known_at wave1_peak_time wave1_peak_known_at wave1_peak_price
        wave1_previous_peak_time wave1_revision wave1_extension_locked wave1_provisional_time
        wave1_provisional_price wave2_start_time wave2_extreme_time wave2_extreme_known_at wave2_extreme_price
        lower_pivot_times lower_pivot_prices lower_wave2_time lower_wave2_price lower_recognition
        lower_structure_known_at trigger_known_at trigger_bar_time trigger_line_price fib_touch_at
        fib_touch_known_at first_progress_bar_time signal_at signal_known_at entry_price sl_price
        spread_points pivot_trigger_price connected_opposite_setup_id""".split()
    with path.open("rb") as f:
        h=next(f).decode("utf-8-sig").strip().split(";")
        cols={k:h.index(k) for k in fields}
        for i,line in enumerate(f,2):
            if line.split(b";",2)[1].strip(b'"').decode() in keep:
                values=next(csv.reader([line.decode()],delimiter=";"))
                assert len(h)==len(values)
                yield SimpleNamespace(row=i,**{k:values[j] for k,j in cols.items()})


def selected(path,columns,sep=","):
    return pd.read_csv(path,sep=sep,usecols=columns.split(),dtype=str,keep_default_na=False)


def get_inputs(local):
    files=[local/(TAG+"_"+name+".csv") for name in ("lower_bars","upper_bars","events")]
    hashes={name:expected for expected,name in (x.split() for x in (OLD/"inputs.sha256").read_text().splitlines())}
    for path in files:
        with path.open("rb") as fp:
            assert hashlib.file_digest(fp,"sha256").hexdigest()==hashes[path.name]
    m,u=Bars(files[0],60),Bars(files[1],300)
    assert max(m.k[-1],u.k[-1])<END
    before=selected(OLD/"cases.csv","setup kind decision signal_close revision method").set_index("setup")
    pre=selected(H1/"preorders.csv","setup_id event_at side pre_order level last_known B skip").set_index("setup_id")
    deals=selected(RUN/(TAG+"_raw_deals.csv"),"setup_id entry price time_msc",";")
    deals=deals[deals.entry=="DEAL_ENTRY_IN"].set_index("setup_id")
    assert before.index.is_unique and pre.index.is_unique and deals.index.is_unique
    return files[-1],m,u,before,pre,deals


def hours(m):
    # Only a closed-hour prefix is eligible. Test the 171 not in the saved pre-order comparison.
    hourly=pd.DataFrame(dict(h=m.h,l=m.l,c=m.c,k=m.k)).groupby(m.t//3600).agg(
        dict(h="max",l="min",c="last",k="max"))
    return np.maximum((hourly.index.to_numpy()+1)*3600,hourly.k),hourly.to_numpy()


def audit(local):
    source,m,u,before,pre,deals=get_inputs(local)
    known,hour=hours(m)
    known=np.asarray(known)
    assert (np.diff(known)>=0).all()
    by=defaultdict(list)
    total=Counter()
    conflicts=defaultdict(list)
    for e in events(source):
        assert T(e.event_at)<END
        by[e.setup_id].append(e)
        total[e.event_type]+=1
        if e.event_type=="OPPOSITE_W1_CONFLICT":
            conflicts[e.reason].append(e)
    counts=Counter()
    result=[]
    errors=[]
    switches=[]
    pending=Counter()
    # Compare accepted streams at shared scheduled closes, including no matching M1.
    match=np.intersect1d(m.t+60,u.t+300,assume_unique=True,return_indices=True)
    clocks=Counter()
    a,b=m.k[match[1]],u.k[match[2]]
    clocks["all","same_second"]=int(sum(a==b))
    clocks["all","upper_later"]=int(sum(a<b))
    clocks["all","lower_later"]=int(sum(a>b))
    clocks["all","upper_only"]=len(u.t)-len(b)
    clocks["all","lower_boundary_only"]=int(((m.t+60)%300==0).sum())-len(a)
    def test(ok,rule):
        counts[rule]+=1
        if not ok:
            errors.append((s,e.row,e.event_at,rule))
    for reason,pair in conflicts.items():
        assert len(pair)==2 and pair[0].direction!=pair[1].direction
        assert all(e.setup_id in reason for e in pair)
        for e in pair:
            assert any(x.row>e.row and x.event_at==e.event_at and x.reason=="OPPOSITE_CONFIRMED_W1_CONFLICT"
                       and x.event_type=="INVALIDATE" for x in by[e.setup_id])
    for s,seq in by.items():
        d=1 if seq[0].direction=="LONG" else -1
        dead=signalled=False
        rev=0
        peak=old=live=last2=waiting=None
        previous=trigger=None
        kinds=[e.event_type for e in seq]
        start=len(errors)
        for e in seq:
            typ=e.event_type
            t=T(e.event_at)
            if typ=="WAVE1_BREAK":
                i=u.idx(T(e.upper_break_bar_time))
                test(i>0 and u.k[i]==t and u.t[i]+300==T(e.upper_break_confirmed_at),"break_time")
                for side,time,at,price in ((-d,e.wave1_start_time,e.wave1_start_known_at,e.wave1_start_price),
                                         (d,e.upper_break_level_time,e.upper_break_level_known_at,e.upper_break_level)):
                    j=u.idx(T(time))
                    test(u.confirmed(j,side,u.t[i])==T(at)>0 and u.price(j,side)==pts(price),"upper_preknown")
                test(d*(u.c[i]-pts(e.upper_break_level))>0>=d*(u.c[i-1]-pts(e.upper_break_level)),"break_cross")
            if typ=="WAVE1_EXTENSION_PREVIOUS_ANCHORS":
                old=e
            if typ=="WAVE1_EXTENSION_STARTED":
                rev+=1
                test(old and old.event_at==e.event_at and old.wave1_peak_time==e.wave1_previous_peak_time and
                     old.wave1_extension_locked=="0" and not old.fib_touch_at and not signalled,"extension_prior")
                test(int(e.wave1_revision)==rev and not e.wave2_extreme_time and not e.lower_pivot_times
                     and not e.wave1_peak_known_at and not e.fib_touch_at,"extension_reset")
                j=u.idx(T(e.wave1_provisional_time))
                test(u.k[j]==t and u.price(j,d)==pts(e.wave1_provisional_price)
                     and d*(u.price(j,d)-pts(old.wave1_peak_price))>0,"extension_move")
                old=peak=last2=live=None
            if typ in ("WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED"):
                peak=e
                j=u.idx(T(e.wave1_peak_time))
                test(int(e.wave1_revision)==rev and u.confirmed(j,d,t)==t==T(e.wave1_peak_known_at)
                     and u.price(j,d)==pts(e.wave1_peak_price),"peak_confirm")
            if typ=="WAVE2_EXTREME":
                j=m.idx(T(e.wave2_extreme_time))
                test(peak and t==T(e.wave2_extreme_known_at)==max(m.k[j],T(peak.event_at)) and
                     T(peak.wave1_peak_time)+300<=m.t[j] and m.price(j,-d)==pts(e.wave2_extreme_price),"w2_known")
                test(not last2 or d*(pts(e.wave2_extreme_price)-pts(last2.wave2_extreme_price))<0,"w2_moves")
                last2=e
                if live and not signalled:
                    waiting=e
            if typ=="LOWER_STRUCTURE_LOST":
                if waiting:
                    test(waiting.event_at==e.event_at,"line_cancel_same_time")
                    waiting=None
                previous=live=None
            if typ=="LOWER_STRUCTURE_CONFIRMED":
                test(not waiting and last2 and pts(last2.wave2_extreme_price)==pts(e.lower_wave2_price)
                     and T(e.lower_wave2_time)>=T(e.wave2_start_time),"line_current_w2")
                previous,live=live,e
                simple=live.lower_recognition=="SIMPLE_REACTION_BREAK"
                times=list(map(int,live.lower_pivot_times.split("|")))
                prices=list(map(pts,live.lower_pivot_prices.split("|")))
                seen=[T(peak.event_at)]
                for tm,val,side in zip(times,prices,[-d,d] if simple else [1,1,-1,-1],strict=True):
                    a=m.idx(tm)
                    seen.append(m.confirmed(a,side,T(live.event_at)))
                    test(seen[-1]>0 and m.price(a,side)==val,"lower_confirm")
                test(max(seen)==T(live.trigger_known_at)<=T(live.event_at),"line_known")
                line=prices[1 if simple or d>0 else 3]
                test(pts(e.trigger_line_price)==line and e.trigger_known_at==e.lower_structure_known_at,"line_price_clock")
            if typ=="PIVOT_TRIGGER":
                trigger=e
            if typ=="INVALIDATE":
                if waiting:
                    test(waiting.event_at==e.event_at,"cancel_by_expiry")
                    waiting=None
                dead=True
                if e.reason.startswith("CONNECTED_OPPOSITE_W1_BOTH"):
                    test(bool(e.connected_opposite_setup_id) and e.connected_opposite_setup_id in by,"opposite_id")
            if typ in ("PIVOT_TRIGGER","SIGNAL","ORDER","FILL"):
                test(not dead and not waiting,"active_only")
            expired=typ=="INVALIDATE" and e.reason=="INITIAL_MOVE_MISSED"
            if typ!="SIGNAL" and not expired:
                continue
            if not expired:
                signalled=True
            bar=T(e.first_progress_bar_time if expired else e.trigger_bar_time)
            idx=m.idx(bar)
            j=m.idx(T(e.wave2_extreme_time))
            test(m.k[idx]==t and T(e.wave1_peak_known_at)<=t and last2
                 and last2.wave2_extreme_time==e.wave2_extreme_time,"decision_clock")
            lo=m.t.searchsorted(T(e.wave2_start_time))
            test(j==lo+np.argmin(d*m.price(slice(lo,idx+1),-d)),"w2_first_extreme")
            method="none"
            if live:
                simple=live.lower_recognition=="SIMPLE_REACTION_BREAK"
                method="simple" if simple else "four"
                hit=d*(m.c[idx]-line)>0>=d*(m.c[idx-1]-line)
                if expired:
                    test(not (T(live.event_at)<=bar and hit),"expiry_no_valid_cross")
                else:
                    if T(live.event_at)>bar:
                        switches.append(dict(setup=s,prior_row=previous.row if previous else "",
                            prior_at=previous.event_at if previous else "",
                            prior_method=previous.lower_recognition if previous else "",
                            prior_price=previous.trigger_line_price if previous else "",
                            inputs_known=live.trigger_known_at,selected_row=live.row,selected=live.event_at,
                            method=live.lower_recognition,price=live.trigger_line_price,
                            bar=stamp(bar),previous_close=m.c[idx-1]/100,close=m.c[idx]/100,signal=e.event_at))
                    test(live.lower_pivot_times==e.lower_pivot_times and pts(e.trigger_line_price)==line and
                         T(live.event_at)<=bar and T(e.wave1_peak_known_at)<=bar and hit,"fresh_preknown_cross")
            if not expired:
                test(trigger.row<e.row and trigger.event_at==e.event_at and
                     trigger.trigger_line_price==e.trigger_line_price and trigger.lower_pivot_times==e.lower_pivot_times and
                     trigger.pivot_trigger_price==e.pivot_trigger_price,"pivot_before_signal")
                test(live is not None and T(e.signal_at)==bar+60 and T(e.signal_known_at)==t
                     and m.c[idx]==pts(e.pivot_trigger_price) and T(e.fib_touch_known_at)<=t
                     and m.k[m.idx(T(e.fib_touch_at))]<=T(e.fib_touch_known_at),"trigger")
            else:
                test(not signalled and "ORDER" not in kinds and "SIGNAL" not in kinds,"expired_no_revival")
        test(not waiting,"no_stale_line")
        if "WAVE1_EXTENSION_STARTED" in kinds and not peak:
            pending[next((x.reason for x in reversed(seq) if x.event_type=="INVALIDATE"),"unresolved")]+=1
        if "SIGNAL" not in kinds and not any(x.reason=="INITIAL_MOVE_MISSED" for x in seq):
            continue
        phases={x.event_type:x for x in seq}
        e=phases.get("SIGNAL",phases.get("INVALIDATE"))
        t=T(e.event_at)
        if "SIGNAL" not in kinds:
            kind="expired"
        elif "ORDER" in phases:
            kind="filled"
        else:
            reason=phases["SKIP"].reason.split()[0]
            kind={"WAVE1_ROOM_TOO_SMALL":"room","W2_LATE_WEAK":"A","W1_BEYOND_H1_INSIDE":"H1"}[reason]
        flow=["SIGNAL","RISK_CHECK","MATURITY_CHECK","H1_PREORDER","ORDER","FILL","SKIP"]
        order=[x.event_type for x in seq if x.event_type in flow]
        expected={"expired":[],"filled":flow[:-1],"room":flow[:2]+["SKIP"],
                  "A":flow[:3]+["SKIP"],"H1":flow[:4]+["SKIP"]}[kind]
        test(order==expected,"decision_order")
        test(all(T(phases[k].event_at)==t for k in order),"same_decision_second")
        if kind!="expired":
            bar=T(e.trigger_bar_time)
            margin=d*(pts(e.wave1_peak_price)+pts(e.sl_price)-2*pts(e.entry_price))
            test((margin>=0)==(kind!="room"),"room")
        else:
            bar=T(e.first_progress_bar_time)
        if "MATURITY_CHECK" in phases:
            info=dict(item.split("=") for item in phases["MATURITY_CHECK"].reason.split())
            origin=T(e.wave1_start_time)
            lag=t-T(e.wave2_extreme_time)
            prog=(pts(e.entry_price)-pts(e.wave2_extreme_price))/(pts(e.wave1_peak_price)-pts(e.wave2_extreme_price))
            test(int(info["last_known"])<=origin and int(info["elapsed_sec"])==lag and
                 abs(float(info["progress"])-prog)<1e-9 and (lag>480 and prog<=1/3+1e-10)==(kind=="A"),"signal_A")
            if kind=="A":
                h=known.searchsorted(origin,side="right")
                assert h>=24
                level=max(hour[h-24:h,0]) if d==1 else min(hour[h-24:h,1])
                atr=np.mean(np.maximum(hour[h-14:h,0],hour[h-15:h-1,2])-np.minimum(hour[h-14:h,1],hour[h-15:h-1,2]))
                test(known[h-1]==int(info["last_known"]) and level==pts(info["h1_level"]) and
                     abs(float(info["atr14"])*100-atr)<1e-7 and
                     int(info["B"])==(d*(pts(e.wave1_peak_price)-level)/atr>.25+1e-10),"extra_A_H1")
            else:
                row=pre.loc[s]
                quote=pts(row.pre_order)
                test(row.event_at==e.event_at and row.side==("ASK" if d==1 else "BID")
                     and info["last_known"]==row.last_known and info["B"]==row.B
                     and pts(info["h1_level"])==pts(row.level) and quote==pts(phases["H1_PREORDER"].entry_price)
                     and (row.B=="1" and d*(quote-pts(row.level))<0)==(kind=="H1"),"preorder_link")
                if kind=="filled":
                    fill=deals.loc[s]
                    test(quote==pts(phases["ORDER"].entry_price)==pts(fill.price)
                         and int(fill.time_msc)//1000==t,"order_fill")
        if s in before.index:
            prior=before.loc[s]
            test((kind,e.event_at,method,e.wave1_revision)==(prior.kind,prior.decision,prior.method,prior.revision),"prior")
        else:
            test(kind in ("A","H1"),"extra")
        if (bar+60)%300==0:
            a=u.t.searchsorted(bar-240)
            state=("missing" if a==len(u.t) or u.t[a]!=bar-240 else
                   "same_second" if u.k[a]==t else "upper_later" if u.k[a]>t else "lower_later")
            clocks[kind,state]+=1
        result.append(dict(setup=s,kind=kind,method=method,revision=rev,origin=e.wave1_start_time,
                           peak_seen=e.wave1_peak_known_at,w2_seen=e.wave2_extreme_known_at,
                           line_seen=e.lower_structure_known_at,bar=stamp(bar),scheduled=stamp(bar+60),
                           accepted=e.event_at,lag_s=t-bar-60,decision_row=e.row,
                           order_row=phases["ORDER"].row if "ORDER" in phases else "",
                           checks_failed=len(errors)-start))
    cases=pd.DataFrame(result)
    print(total)
    print("violations",Counter(x[-1] for x in errors),errors[:2])
    print(pd.crosstab(cases.kind,cases.method),cases[cases.lag_s>0].kind.value_counts())
    assert cases.setup.is_unique and len(cases)==1846
    assert set(before.index)==set(cases[cases.kind.isin(["filled","room","expired"])].setup)
    assert len(conflicts)==17
    assert Counter(cases.kind)==dict(filled=524,room=878,A=171,H1=47,expired=226)
    report=pd.DataFrame([dict(rule=k,checks=v,flags=sum(x[-1]==k for x in errors)) for k,v in sorted(counts.items())])
    return dict(switches=pd.DataFrame(switches),
                clocks=pd.DataFrame([(a,b,v) for (a,b),v in sorted(clocks.items())],columns=["scope","clock","n"]),
                unconfirmed=pd.DataFrame(sorted(pending.items()),columns=["extension_end","n"]),
                cases=cases,rules=report,exceptions=pd.DataFrame(errors,columns=["setup","row","at","rule"]),
                events=pd.DataFrame(sorted(total.items()),columns=["event","count"]))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--logs",type=Path,default=Path(os.environ.get("APPDATA",""))/"MetaQuotes/Terminal/Common/Files")
    p.add_argument("--out",type=Path)
    args=p.parse_args()
    for name,df in audit(args.logs).items():
        blob=df.to_csv(index=False,lineterminator="\n").encode()
        if args.out:
            args.out.mkdir(exist_ok=True,parents=True)
            with (args.out/(name+".csv")).open("xb") as fp:
                fp.write(blob)
        else:
            assert (OUT/(name+".csv")).read_bytes().replace(b"\r\n",b"\n")==blob,name
