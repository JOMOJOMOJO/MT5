"""Check published phase-one evidence only. Does not validate the original archive."""
from collections import Counter,defaultdict
from controls import REPORT,LANES,read,controls,check,epoch,sha

def table(name):
    return read(REPORT/(name+".csv"))


def verify():
    check(sha(REPORT/"selection.csv")=="dfe0105e483a8629a3cab56443dda4d16467bbad56345ae0b678168d4447ce85","sample")
    selected={v["key"]:v for v in table("selection")}
    check(len(selected)==158 and {r["sid"] for r in selected.values()}<=controls().keys(),"scope")
    groups=Counter((r["year"],r["side"],r["group"]) for r in selected.values() if r["group"]!="edge")
    check(len(groups)==12 and set(groups.values())=={10},"strata")
    check(len(table("upper_only"))==760,"M5 only")
    for row in table("coverage"):
        holes=[r for r in table("gaps") if r["tf"]==row["tf"]]
        check(len(holes)==int(row["gaps"]) and sum(int(r["empty_slots"]) for r in holes)==int(row["empty_slots"]),row)
    for name in ("dev","comparison"):
        ids={k for k,v in selected.items() if (name=="comparison")== (v["group"]=="comparison")}
        checks=table(name+"_controls")
        traces=defaultdict(list)
        for t in table(name+"_traces"):
            check(t["match"]=="1" and not t["difference"],t)
            check(epoch(t["at"])==int(t["model"].split("|")[0]),t)
            traces[t["key"]].append(t)
        check({r["key"] for r in checks}==ids==set(traces) and len(checks)==len(ids),name)
        for r in checks:
            trace=traces[r["key"]]
            check(r["diff"]=="0" and r["complete"]=="1" and r["expected"]==r["model"] and
                  len(trace)==int(r["reference_n"])==int(r["actual_n"]),r)
            check([int(t["seq"]) for t in trace]==list(range(1,len(trace)+1)),r)
            check(all(int(x["row"])<int(y["row"]) for x,y in zip(trace,trace[1:])),r)
            check(trace[0]["model"].split("|")[1]=="WAVE1_PROVISIONAL" and
                  trace[-1]["model"].split("|")[1]==r["model"],r)
        cuts=table(name+"_prefix")
        check({t["key"] for t in cuts}==ids and all(t["match"]=="1" and
              t["state"]==t["stop"]==t["shock"] for t in cuts),"prefix")
        exposure=table(name+"_exposure")
        check({r["key"] for r in exposure}==ids,"exposure")
        print(name,len(checks),sum(map(len,traces.values())),len(cuts),
              "cuts with future",sum(int(r["future"])>0 for r in cuts))
        print("terminal",Counter(r["model"] for r in checks))
        print("issues in window", {k:sum(int(r[k])>0 for r in exposure)
              for k in ("upper_only","gaps5","gaps1","delayed_bars")})
        if name=="dev":
            initial=table("first_failure")
            check(len(initial)==98 and all(int(r["diff"]) and
                  int(r["reference_n"])==int(r["actual_n"])+1 for r in initial),"missing first event")
            delayed=table("delays")
            check(Counter(v["kind"] for v in delayed)=={"SIGNAL":18,"INITIAL_MOVE_PROGRESS":3},"lags")
            for v in delayed:
                check(v["match"]=="1" and epoch(v["known_at"])-epoch(v["closed_at"])==int(v["delay"])>0,v)
            tie=[r for r in read(LANES/"boundary.csv") if r["arm"]=="inside"]
            check([r["event"] for r in tie]==["WAVE1_BREAK","SKIP","SIGNAL","SKIP","COMPLETED"]
                  and tie[2]["row"]==traces["K2638"][-1]["row"],"tie")
            for k in ("K1033","K1146"):
                switches=[r for r in traces[k] if "|LOWER_STRUCTURE_CONFIRMED|" in r["model"]]
                a,b=[r["model"].split("|") for r in switches[-2:]]
                signal=traces[k][-1]["model"].split("|")
                check(a[3]=="NORMALIZED_COUNTERTREND" and b[3]=="SIMPLE_REACTION_BREAK" and
                      a[5]==b[5] and int(b[4])<=int(signal[3])<int(b[0])<=int(signal[0]),k)
    print("PASS: published evidence only")


if __name__=="__main__":
    verify()
