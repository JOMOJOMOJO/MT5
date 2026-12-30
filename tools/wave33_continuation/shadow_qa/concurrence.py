"""Supplement after first totals. Test double counting at the same receipt, no future outcomes."""
from collections import Counter,defaultdict
from decimal import Decimal as D
import json
from contract import c,LOCAL,OUT,read,write,check,sha
from observe import predictions


def cross():
    ctx=read(OUT/"context.csv")[0]
    check(ctx["primary"]==ctx["exit_first"]==ctx["reference"]==sha(c.LOCAL/"inside_dual.jsonl")
          and not int(ctx["issues"]),"unverified primary")
    # Index only the structural signal emitted in the very same M1 phase.
    tape=predictions()
    context={x["key"]:x for x in read(LOCAL/"context.csv")}
    subjects=[r for r in read(LOCAL/"observed.csv") if int(r["signal"])]
    times={json.loads(tape[r["key"]])["events"][-1][0] for r in subjects}
    primary=defaultdict(list)
    with (c.LOCAL/"inside_dual.jsonl").open() as fp:
        for line in fp:
            record=json.loads(line)
            for t,kind,rev,facts in record["events"]:
                if kind=="SIGNAL" and t in times:
                    primary[t].append((record["key"],facts))
    rows=[]
    for r in subjects:
        k=r["key"]
        at,kind,rev,f=json.loads(tape[k])["events"][-1]
        check(kind=="SIGNAL" and at==f[2],"timestamp")
        same=[facts for peer,facts in primary[at] if peer==r["owner"] and facts[:3]==f[:3]]
        check(len(same)<=1,"multiplicity")
        match=bool(same)
        row=dict(prior=r["prior"],same=int(match),same_line=int(match and f[4]==same[0][4]),
                 same_line_time=int(match and f[4:6]==same[0][4:6]),same_w2=int(match and f[8:]==same[0][8:]),
                 same_peak=int(match and f[6:8]==same[0][6:8]),
                 same_shape=int(match and f[3:]==same[0][3:]),other=int(r["other"]!="none"),
                 opposite=int(r["conflict"]),overlap=int(r["concurrent"]),
                 line=int(r["line"]=="ge1"),close=int(r["close"]=="ge1"))
        gain,risk=map(D,json.loads(r["prices"])["close"][1:])
        check((gain>=risk>0)==bool(row["close"]),"signed margin")
        flags=json.loads(context[k]["flags"])
        check(all(tuple(v)<=tuple(json.loads(tape[k])["last"]) for v in flags.values()),"late annotation")
        rows.append(row)
    out=[]
    for g in sorted(set((r["prior"],r["same"],r["opposite"],r["other"]) for r in rows)):
        v=[x for x in rows if (x["prior"],x["same"],x["opposite"],x["other"])==g]
        out.append(dict(prior=g[0],same_signal=g[1],reverse_possible=g[2],slot_taken=g[3],n=len(v),
                   **{f:sum(x[f] for x in v) for f in list(v[0])[2:] if f not in ("other","opposite")}))
    write(OUT,"concurrence",out)
    print(out)


if __name__=="__main__":
    cross()
