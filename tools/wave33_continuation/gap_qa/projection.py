"""W-window equivalence only. No claim that a real cursor would re-request this range."""
from fixtures import suite


def window(q):
    # R07 EntryObserver.mqh ObsOpen/ObsResult/ObsSave, loss-free artificial W records.
    start,current,rc = q["start"],q["current"],q["rc"]
    opens = [t for t,_ in q["rows"]]
    f = q["key"][2]
    eligible = sum(t>=start and t+f<=q["request"] for t in opens)
    gap = (opens[0]!=start or opens[-1]!=current or current<start or not eligible
           or any(b-a!=f for a,b in zip(opens,opens[1:])))
    return (q["id"],q["id"],q["request"],3,start,current,current if rc>=0 else start,
            rc,q["error"] or 0,opens[0],opens[-1],eligible,int(gap))


TRIO = ("w_late","w_still_missing","w_version")


def distinct():
    cases=suite()
    observations=[cases[k][0]["queries"] for k in TRIO]
    if len({tuple(map(window,qs)) for qs in observations})!=1:
        raise ValueError("W projections differ")
    if len({str(qs) for qs in observations})!=3:
        raise ValueError("no additional information")
    return len(cases)


if __name__=="__main__":
    print("cases", distinct(), "same W, distinct inputs",len(TRIO))
