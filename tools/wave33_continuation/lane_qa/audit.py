"""Frozen cohort, no orders, MT5 API, outcome-based selection or terminal settings."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from decimal import Decimal
import io
import os
from pathlib import Path

from inputs import (read,require,TAGS,OUT,SAME,FILTER,OPP,BUSY,OLD,CURRENT,FOLDERS)

ARMS=list(TAGS)
PAIRS=[("base","A"),("A","AB"),("AB","inside")]
SIZE="RISK_SIZE_BELOW_MIN_LOT"
FILTERS=FILTER|{SIZE,"WAVE1_ROOM_TOO_SMALL"}


def stamp(ms):
    return datetime.fromtimestamp(ms//1000,timezone.utc).strftime("%Y.%m.%d %H:%M:%S")


def year(t):
    return int(t[:4])+(t[5:7]=="12")


def record(arm,waves,stream,issues):
    live={}
    held=set()
    stage={}
    dead=set()
    revisions={}
    last={}
    used=defaultdict(list)
    pairs=defaultdict(list)

    def check(ok,flag):
        if not ok:
            issues.append(dict(arm=arm,sid=e.sid,row=e.row,time=e.t,issue=flag))

    prev=""
    for e in stream:
        w=waves[e.sid]
        side=w.key[0]
        k=e.kind
        check(e.t>=prev,"time_order")
        prev=e.t
        check(e.sid not in dead,"after_end")
        if k=="WAVE1_BREAK":
            w.held="|".join(sorted(held))
            check(last.get(side)!=w.key[3],"last_level_reused")
            used[side,w.key[3]].append(e.sid)
            last[side]=w.key[3]
            if side in live:
                w.owner=live[side]
                w.stage=stage[w.owner]
                w.rev=revisions[w.owner]
            else:
                live[side]=e.sid
                stage[e.sid]="pre_peak"
                revisions[e.sid]=e.rev
            continue
        if w.owner:
            check(k=="SKIP" and e.why==SAME and w.seen==e.t and live.get(side)==w.owner,
                  "competing_break_transition")
            if k=="SKIP":
                dead.add(e.sid)
            continue
        check(live.get(side)==e.sid,"owner_missing")
        revisions[e.sid]=e.rev
        if k=="WAVE1_EXTENSION_STARTED":
            stage[e.sid]="extending"
        elif k in ("WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED","LOWER_STRUCTURE_LOST"):
            stage[e.sid]="waiting"
        elif k=="LOWER_STRUCTURE_CONFIRMED":
            stage[e.sid]="line_known"
        elif k=="SIGNAL":
            stage[e.sid]="signal"
        elif k=="SKIP":
            check(e.why!=SAME,"skip_without_owner")
        elif k=="ORDER":
            check(not held,"order_while_held")
            stage[e.sid]="order"
        elif k=="FILL":
            check(not held and stamp(w.start_ms)==e.t,"fill_clock_overlap")
            held.add(e.sid)
            stage[e.sid]="position"
        elif k=="EXIT":
            check(e.sid in held and stamp(w.end_ms)==e.t,"exit_clock")
            held.discard(e.sid)
            stage[e.sid]="after_exit"
        elif k=="OPPOSITE_W1_CONFLICT":
            pairs[e.t].append(e.sid)
        if k in ("INVALIDATE","COMPLETED"):
            check(e.sid not in held,"released_during_hold")
            if e.why in OPP and e.peer:
                w.peer=e.peer
            dead.add(e.sid)
            live.pop(side,None)

    for t,ids in pairs.items():
        if len(ids)==2 and waves[ids[0]].key[0]!=waves[ids[1]].key[0]:
            waves[ids[0]].peer=ids[1]
            waves[ids[1]].peer=ids[0]
        else:
            for sid in ids:
                e=waves[sid].at("OPPOSITE_W1_CONFLICT")
                check(False,"ambiguous_pair")
    for w in waves.values():
        e=w.seq[0]
        check(w.end is not None and w.seq[-1] is w.end,"unknown_end")
        check(bool(w.owner)==(w.outcome==SAME),"skip_vs_active")
        if w.owner:
            a=waves[w.owner]
            check(a.end and a.seq[0].row<e.row<w.end.row<a.end.row,"owner_interval")
            if a.start_ms:
                check((w.stage=="position")==(stamp(a.start_ms)<=w.seen<stamp(a.end_ms))
                      or w.seen in (stamp(a.start_ms),stamp(a.end_ms)),"hold_clock")
            check((w.stage=="position")== (w.owner in w.held.split("|")),"position_vs_stage")
        if w.outcome in OPP:
            p=waves.get(w.peer)
            if p and w.outcome=="CONNECTED_OPPOSITE_W1_BOTH" and w.seen<=p.seen:
                check(w.seen<p.seen==w.end.t and w.end.peak_at==p.key[1] and
                      Decimal(w.end.peak_value)==Decimal(p.key[2]) and
                      w.end.peak_known and w.end.peak_known<=p.seen and not w.at("ORDER"),"connected_anchor")
            check(p and p.peer==w.sid and p.key[0]!=w.key[0] and p.outcome==w.outcome
                  and p.end.t==w.end.t and not w.start_ms,"unpaired_opposite")
        if w.outcome in FILTERS:
            check(w.end and w.end.kind=="COMPLETED" and w.end.why==w.outcome and
                  w.at("SKIP").t==w.end.t and not w.at("ORDER"),"unreleased_skip")
        check(bool(w.start_ms)==bool(w.at("FILL"))==bool(w.end_ms)==bool(w.at("ORDER")),"deal_link")
    return sum(len(v)-1 for v in used.values())


def write(where,name,rows,fields=None):
    buf=io.StringIO()
    out=csv.DictWriter(buf,fieldnames=fields or list(rows[0]),lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    if where:
        where.mkdir(exist_ok=True,parents=True)
        with (where/(name+".csv")).open("x",encoding="utf-8",newline="") as f:
            f.write(buf.getvalue())
    else:
        require((OUT/(name+".csv")).read_text(encoding="utf-8")==buf.getvalue(),name)


def load_runs(cm):
    inputs=[]
    runs={}
    issues=[]
    counts=[]
    for arm in ARMS:
        waves,stream=read(cm,arm,inputs)
        repeated=record(arm,waves,stream,issues)
        fills=sum(bool(w.start_ms) for w in waves.values())
        require(fills==dict(base=740,A=571,AB=459,inside=524)[arm],"wrong population")
        counts.append(dict(arm=arm,breaks=len(waves),same=sum(bool(x.owner) for x in waves.values()),
             connected=sum(x.outcome=="CONNECTED_OPPOSITE_W1_BOTH" for x in waves.values()),
             confirmed=sum(x.outcome=="OPPOSITE_CONFIRMED_W1_CONFLICT" for x in waves.values()),
             signals=sum(bool(x.at("SIGNAL")) for x in waves.values()),busy=sum(x.outcome==BUSY for x in waves.values()),
             order=fills,released=sum(x.outcome in FILTERS for x in waves.values()),
             levels_repeated=repeated,issues=sum(x["arm"]==arm for x in issues)))
        runs[arm]=waves
    for k in ("upper_bars","lower_bars"):
        require(len({r[k] for r in inputs})==1,k+" differs, stop")
    require(len({r["events"] for r in inputs})==len(ARMS),"check duplicate ledger")
    return runs,inputs,counts,issues


def index_runs(runs):
    grouped=defaultdict(lambda:defaultdict(list))
    for arm,waves in runs.items():
        for w in waves.values():
            grouped[w.key][arm].append(w)
    bykey={}
    bad=[]
    for key,arms in grouped.items():
        if any(len(arms[a])!=1 for a in ARMS):
            bad.append(dict(key=str(key),ids=str({a:[x.sid for x in arms[a]] for a in ARMS})))
        else:
            bykey[key]={a:arms[a][0] for a in ARMS}
    return bykey,bad


def time_of(w,k):
    item=w.at(k)
    return item.t if item else ""


def sizes(cm,runs):
    output=[]
    subjects={w.key for ww in runs.values() for w in ww.values() if w.outcome==SIZE}
    for arm,waves in runs.items():
        with (cm/(TAGS[arm]+"_relative_cost_risk.csv")).open(encoding="utf-8-sig") as f:
            for n,r in enumerate(csv.DictReader(f,delimiter=";"),2):
                if r["phase"] not in ("SIZE_READY","SIZE_REJECT"):
                    continue
                w=waves[r["setup_id"]]
                if w.key not in subjects:
                    continue
                budget=Decimal(r["effective_budget"])
                loss=Decimal(r["one_lot_loss"])
                minimum=Decimal(r["volume_min"])
                step=Decimal(r["volume_step"])
                lots=min(budget/loss,Decimal(r["volume_max"]))
                volume=int(lots/step+Decimal("1e-9"))*step
                require(volume==Decimal(r["volume"]) and (volume<minimum)==(w.outcome==SIZE),"volume")
                output.append(dict(arm=arm,row=n,sid=w.sid,time=r["observed_at"],phase=r["phase"],
                    entry=r["entry_now"],sl=r["original_sl"],budget=budget,loss_per_lot=loss,
                    min_lot=minimum,step=step,min_budget=minimum*loss,raw=r["raw_lots"],actual=volume))
    expected={(a,w.sid) for a,ww in runs.items() for w in ww.values()
              if w.key in subjects and w.outcome in ("TRADE",SIZE)}
    require(len(output)==len(expected) and {(r["arm"],r["sid"]) for r in output}==expected,
            "minimum lot evidence")
    return output


def previous(a,b):
    path,left,right={
        ("base","A"):(FOLDERS["A"]/"entry_changes.csv","setup_before","setup_after"),
        ("A","AB"):(OLD/"a_to_ab.csv","setup_a","setup_ab"),
        ("AB","inside"):(CURRENT/"AB_to_inside.csv","setup_old","setup_new")
    }[a,b]
    with path.open(encoding="utf-8-sig") as fp:
        return Counter((r[left],r[right]) for r in csv.DictReader(fp))


def summarize(runs,ids):
    skips=[]
    summary=[]
    for arm,waves in runs.items():
        groups=defaultdict(list)
        for w in waves.values():
            for label,side in [(year(w.seen),w.key[0]),("all","both")]:
                groups[label,side].append(w)
            if not w.owner:
                continue
            o=waves[w.owner]
            end=o.end
            skips.append(dict(arm=arm,year=year(w.seen),side=w.key[0],key=ids[w.key],sid=w.sid,
                start=w.seen,break_row=w.seq[0].row,skip_row=w.at("SKIP").row,
                owner=ids[o.key],owner_sid=o.sid,owner_start=o.seen,stage=w.stage,revision=w.rev,
                held_at_break=w.held,owner_fill_ms=o.start_ms or "",owner_exit_ms=o.end_ms or "",
                owner_signal=time_of(o,"SIGNAL"),owner_result=o.outcome,
                release_at=end.t if end else "",release_row=end.row if end else "",
                release_event=end.kind if end else "unknown"))
        for (yr,side),ww in groups.items():
            blocked=[w for w in ww if w.owner]
            stages=Counter(w.stage for w in blocked)
            times=Counter(w.owner for w in blocked)
            summary.append(dict(arm=arm,year=yr,side=side,breaks=len(ww),same=len(blocked),
                rate_pct=f"{100*len(blocked)/len(ww):.3f}",owners=len(times),
                repeated_owners=sum(n>1 for n in times.values()),extra_blocks=len(blocked)-len(times),
                max_blocks=max(times.values(),default=0),
                **{k:stages[k] for k in ("pre_peak","extending","waiting","line_known","position")},
                opposite_held=sum(bool(w.held) and w.held!=w.owner for w in blocked),
                owner_eventually_traded=sum(bool(waves[s].start_ms) for s in times),
                connected=sum(w.outcome=="CONNECTED_OPPOSITE_W1_BOTH" for w in ww),
                confirmed=sum(w.outcome=="OPPOSITE_CONFIRMED_W1_CONFLICT" for w in ww),
                busy=sum(w.outcome==BUSY for w in ww),
                orders=sum(bool(w.start_ms) for w in ww)))
    return skips,summary


def trace(a,b,key,bykey,runs,ids):
    # Follow only logged peer and owner edges. Never choose an arbitrary nearby trade.
    steps=[]
    visited=set()
    previous_time=None
    while key not in visited:
        visited.add(key)
        pair=bykey[key]
        x,y=pair[a],pair[b]
        require(x.seen==y.seen,"clock")
        steps.append(key)
        kinds={x.outcome,y.outcome}
        if kinds & FILTER or SIZE in kinds:
            action="size" if SIZE in kinds else "policy"
            if x.outcome in FILTER and y.outcome in FILTER:
                action="policy_stage"
            if action!="policy_stage":
                accepted=x if x.start_ms else y
                skipped=y if x.start_ms else x
                if (not accepted.start_ms or not skipped.at("SKIP") or
                    time_of(accepted,"SIGNAL")!=time_of(skipped,"SIGNAL") or
                    time_of(accepted,"ORDER")!=time_of(skipped,"SKIP")):
                    break
                if previous_time is not None and not (skipped.end.t<previous_time and
                        stamp(accepted.start_ms)<previous_time<stamp(accepted.end_ms)):
                    break
            return steps,action
        if SAME in kinds:
            arm,w=(a,x) if x.outcome==SAME else (b,y)
            if not w.owner or w.stage!="position" or w.held!=w.owner:
                break
            previous_time=w.seen
            key=runs[arm][w.owner].key
        elif kinds & OPP:
            arm,w=(a,x) if x.outcome in OPP else (b,y)
            if not w.peer:
                break
            key=runs[arm][w.peer].key
        else:
            break
    return steps,"unknown"


def same_second(runs,ids):
    """Preserve actual event order for a new skip coincident with owner release."""
    rows=[]
    for arm,waves in runs.items():
        for w in waves.values():
            if not w.owner:
                continue
            prior=waves[w.owner]
            if prior.end and prior.end.t==w.seen:
                events=sorted(prior.seq+w.seq,key=lambda e:e.row)
                for e in events:
                    if e.t==w.seen:
                        rows.append(dict(arm=arm,subject=ids[w.key],at=e.t,row=e.row,
                            key=ids[waves[e.sid].key],event=e.kind,reason=e.why,trigger=e.trigger))
    return rows


def report(cm):
    runs,inputs,counts,issues=load_runs(cm)
    bykey,bad=index_runs(runs)
    if bad:
        # No ordering, proximity or numeric ID fallback.
        raise ValueError("unmatched, stop: "+str(bad))
    ids={key:f"K{i:04d}" for i,key in enumerate(sorted(bykey,key=lambda k:(k[-1],k)),1)}
    matrix=[]
    for key,idx in ids.items():
        r=bykey[key]
        require(len({w.seen for w in r.values()})==1,"different break acceptance")
        row=dict(key=idx,side=key[0],origin=key[1],price=key[2],level_time=key[3],
                 level=key[4],bar=key[5],seen=r["base"].seen)
        for arm,w in r.items():
            row[arm]=w.outcome
        matrix.append(row)
    skips,summary=summarize(runs,ids)
    changes=[]
    paths=[]
    diffs=[]
    audit=[]
    for a,b in PAIRS:
        label=a+"_"+b
        old=previous(a,b)
        linked=Counter()
        for key,idx in ids.items():
            r=bykey[key]
            x,y=r[a],r[b]
            if x.start_ms or y.start_ms:
                linked[x.sid if x.start_ms else "",y.sid if y.start_ms else ""]+=1
            if x.outcome==y.outcome:
                if x.start_ms:
                    require(x.start_ms==y.start_ms and x.end_ms==y.end_ms,(idx,"deal clocks"))
                continue
            delta=int(bool(y.start_ms))-int(bool(x.start_ms))
            steps,cause=trace(a,b,key,bykey,runs,ids)
            root=bykey[steps[-1]]
            u,v=root[a],root[b]
            start=u if u.at("SKIP") else v
            at=time_of(start,"SKIP")
            chain=">".join(ids[k] for k in reversed(steps))
            if cause=="unknown":
                issues.append(dict(arm=label,sid=x.sid,row=x.seq[0].row,time=x.seen,issue="unresolved_chain"))
            group=cause if len(steps)==1 else "same" if len(steps)==2 else "same_then_opposite"
            row=dict(pair=label,key=idx,side=key[0],seen=x.seen,old=x.outcome,new=y.outcome,
                     delta=delta,path=group,first_branch=at,chain=chain,root_from=u.outcome,root_to=v.outcome,
                     old_sid=x.sid,new_sid=y.sid,old_terminal_row=x.end.row,new_terminal_row=y.end.row)
            changes.append(row)
            if delta and (cause!="policy" or len(steps)>1):
                diffs.append(row)
                for k in reversed(steps):
                    for arm in (a,b):
                        w=bykey[k][arm]
                        for e in w.seq:
                            if e.kind not in ("WAVE1_BREAK","WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED",
                                    "SIGNAL","MATURITY_CHECK","H1_PREORDER","ORDER","FILL","EXIT",
                                    "SKIP","INVALIDATE","COMPLETED"):
                                continue
                            paths.append(dict(pair=label,subject=idx,chain=chain,key=ids[k],
                                arm=arm,sid=w.sid,row=e.row,at=e.t,event=e.kind,reason=e.why,peer=e.peer,
                                peak_time=e.peak_at,peak=e.peak_value,revision=e.rev))
        require(linked==old,(label,"old archive mismatch",list((linked-old).items())[:2]))
        audit.append(dict(pair=label,keys=len(bykey),common=sum(n for (i,j),n in linked.items() if i and j),
                     removed=sum(n for (i,j),n in linked.items() if i and not j),
                     added=sum(n for (i,j),n in linked.items() if j and not i),
                     changed=sum(t["pair"]==label for t in changes),
                     indirect=sum(t["pair"]==label for t in diffs)))
    return dict(inputs=inputs,population=counts,keys=matrix,competition=skips,frequency=summary,
                comparisons=audit,changes=changes,indirect=diffs,evidence=paths,minimum=sizes(cm,runs),boundary=same_second(runs,ids),issues=issues)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--logs",type=Path,default=Path(os.environ.get("APPDATA",""))/"MetaQuotes/Terminal/Common/Files")
    cli.add_argument("--out",type=Path)
    args=cli.parse_args()
    results=report(args.logs)
    for name,rows in results.items():
        print(name,len(rows))
        fields={"issues":["arm","sid","row","time","issue"],
                "boundary":["arm","subject","at","row","key","event","reason","trigger"]}
        write(args.out,name,rows,fields.get(name))
    require(not results["issues"],"STOP: inspect issues")
