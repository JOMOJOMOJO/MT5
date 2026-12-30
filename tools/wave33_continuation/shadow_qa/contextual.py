"""Post-seal observer. Main legs consume their original actions only."""
import json
from collections import Counter,defaultdict
from itertools import groupby
from hashlib import sha256
from contract import LOCAL,OUT,LANES,read,write,check,ARMS,c,sha
from observe import starts,predictions,sealed
from measures import linked,ownership,stage,stable
from phases import PHASES,qualifies
from adapter import Arm,timeline,seeds
from trial import clock,packed
from slots import Seed,eligible


def prior(keys):
    info=defaultdict(dict)
    with (LANES/"competition.csv").open("rb") as f:
        next(f)
        for line in f:
            fields=line.split(b",",13)
            k=fields[3].decode()
            if k in keys:
                info[k][fields[0].decode()]=tuple(fields[j].decode() for j in (8,11,12))
    check(info.keys()==keys.keys() and all(set(i)==set(ARMS) for i in info.values()),"owners")
    return info


def key_stage(o):
    if not o or not o.lane or o.signal:
        return "unknown"
    l=o.lane
    if not l.known:
        return "extending" if l.rev else "pre_peak"
    return "line_known" if l.line else "waiting"


def main_digest(x):
    h=sha256()
    for k in x.results:
        h.update((packed(x,k)+"\n").encode())
    return h.hexdigest()


def observe():
    sealed()
    check(int(read(OUT/"seal.csv")[0]["warm_diff"])==0,"warm-up")
    s=starts()
    owners=prior(s)
    known={r["key"]:int(r["known"]) for r in read(LOCAL/"starts.csv")}
    frozen={k:json.loads(t) for k,t in predictions().items()}
    admissions={u.bar:k for k,u in s.items()}
    notes=defaultdict(list)
    for k,r in frozen.items():
        for t,e in zip(r["stamps"],r["events"],strict=True):
            check(t[0]==e[0],"event clock")
            notes[k,tuple(t)].append(e)
    live={}
    samples=defaultdict(dict)
    flags=defaultdict(dict)
    problems=defaultdict(set)
    main,ids=seeds("inside")
    x,y=Arm("inside"),Arm("inside")
    tie=0

    def flag(k,label,b):
        flags[k].setdefault(label,b.order())

    def probe(k,b,book):
        side=s[k].d
        f=book.slots.get(side)
        o=book.slots.get(-side)
        owner=owners[k]["inside"][0]
        return dict(prior=ownership(f,owner),other=stage(f) if f and f.s.key!=owner else "none",
                    reverse=stage(o),both=bool(b.tf==60 and live[k] and qualifies(o,b.at)))

    for at,batch in groupby(timeline("inside",main,ids),clock):
        batch=list(batch)
        exits=[a for a in batch if a[0]=="external" and a[1][2]=="EXIT"]
        if exits and any(a[0]=="bar" for a in batch):
            tie+=1
        for action in exits:
            y.consume(action)
        for action in batch:
            kind,b=action
            if kind=="external":
                x.consume(action)
                if b[2]!="EXIT":
                    y.consume(action)
                continue
            if kind=="seed":
                u,first,warm=b
                for k,peak in live.items():
                    if peak and s[k].d!=u.start.d and s[k].seen<at and linked(
                            peak[0],peak[1],peak[2],u.start.origin_time,u.start.origin,at):
                        flag(k,"shadow_older",first)
                x.consume(action)
                y.consume(action)
                continue

            upper=b.tf==300
            if upper:
                x.consume(action)
                y.consume(action)
            else:
                for book in (x,y):
                    if not book.slots and not book.exit_seen and not live:
                        continue
                    for name in PHASES[:-2]:
                        book.apply((name,b))
            fresh=admissions.get(b.t) if upper else None
            if fresh:
                k=fresh
                live[k]=None
                u=s[k]
                owner,seen_stage,rev=owners[k]["inside"]
                check(at==u.seen,"admission time")
                for book in (x,y):
                    o=book.slots.get(u.d)
                    if not o or o.s.key!=owner or o.signal or o.blocked():
                        problems[k].add("owner")
                    elif (key_stage(o),o.lane.rev)!=(seen_stage,int(rev)):
                        problems[k].add("stage")
                links=[eligible(book.slots.get(-u.d),Seed(k,u,known[k]),at) for book in (x,y)]
                if links[0]!=links[1]:
                    problems[k].add("order")
                if links[0]:
                    flag(k,"main_older",b)
                if len({v[0] for v in owners[k].values()})!=1:
                    problems[k].add("owner_changed")
            closing=[]
            for k in list(live):
                marks=[]
                if k==fresh:
                    marks.append("start")
                for t,name,rev,f in notes.pop((k,b.order()),[]):
                    if name=="WAVE1_EXTENSION_STARTED":
                        live[k]=None
                    if name in ("WAVE1_PEAK_CONFIRMED","WAVE1_EXTENDED_CONFIRMED"):
                        live[k]=f
                        marks.append("peak")
                    if name=="WAVE2_EXTREME":
                        marks.append("wave2")
                    if name=="LOWER_STRUCTURE_CONFIRMED":
                        marks.append("line")
                finish=tuple(frozen[k]["last"])==b.order()
                if finish:
                    closing.append(k)
                    marks.append("end")
                a=probe(k,b,x)
                other=probe(k,b,y)
                if stable(a,other)=="ORDER_AMBIGUOUS":
                    problems[k].add("order")
                if a["reverse"]=="held":
                    flag(k,"reverse_held",b)
                if a["other"]!="none":
                    flag(k,"replacement",b)
                if a["both"] and not (finish and frozen[k]["events"][-1][1]=="INVALIDATE"):
                    flag(k,"both_fixed",b)
                for label in marks:
                    samples[k].setdefault(label,dict(**a,stamp=b.order(),overlap=len(live)>1,
                        opposite_shadow=any(s[j].d!=s[k].d for j in live)))
            for k in closing:
                del live[k]
            if not upper:
                for book in (x,y):
                    if book.frame is not None:
                        for name in PHASES[-2:]:
                            book.apply((name,b))
    check(not notes and not live and set(samples)==set(s),"event coverage")
    reference=sha(c.LOCAL/"inside_dual.jsonl")
    rows=[]
    for k in s:
        check("start" in samples[k] and "end" in samples[k],"missing stamp")
        rows.append(dict(key=k,owner=owners[k]["inside"][0],initial=owners[k]["inside"][1],
                         snapshots=json.dumps(samples[k]),flags=json.dumps(flags[k]),issue="|".join(sorted(problems[k]))))
    write(LOCAL,"context",rows)
    summary=dict(n=len(s),owner_changes=sum(len({v[0] for v in t.values()})>1 for t in owners.values()),
                 stage_changes=sum(len({v[1:] for v in t.values()})>1 for t in owners.values()),
                 ties=tie,primary=main_digest(x),exit_first=main_digest(y),reference=reference,
                 main_n=len(x.results),issues=sum(bool(r["issue"]) for r in rows))
    write(OUT,"context",[summary])
    print(summary,Counter(v for p in problems.values() for v in p))
    check(summary["primary"]==summary["exit_first"]==reference and len(x.results)==4035 and
          not summary["issues"] and not summary["stage_changes"],"STOP: context")


if __name__=="__main__":
    observe()
