"""Compare frozen current extraction with candidate on fixed synthetic replies."""
import csv
from dataclasses import asdict
from hashlib import sha256
import json
import sys

from barrier import Accepted, State, advance, classify
from current import current, first, decision_text, sequence
from synthetic import T, TF, BASE, QA, decisions, fixtures, require

# Independent oracle from the prescribed fault windows, not the model's status flag.
RECOVER = {
    "upper_retry":3, "lower_retry":2, "lower_partial":2, "upper_forming_only":2,
    "alternating":3, "multi_minute":120, "h1_not_ready":2, "m15_not_ready":2,
    "duplicates_backfill":1, "explicit_resync":2, "restart_backlog":2,
    "fresh_after_retry":2, "recovery_then_pair":2, "stale_open":2,
}
UNRESOLVED = {"contradictory":"REVISION", "revision":"REVISION", "unknown_gap":"",
              "restart_missing":"CHECKPOINT_REQUIRED"}
NORMAL = {"clean_batch","clean_each","clean_earlier","clean_fresh"}


def restart(s):
    # Explicit checkpoint is a lossless round trip of the complete prefix.
    def tuplify(x):
        return tuple(map(tuplify,x)) if isinstance(x,list) else x
    payload = json.loads(json.dumps(asdict(s)))
    payload["trace"] = tuple(Accepted(*r) for r in payload["trace"])
    return State(**{k:tuplify(v) for k,v in payload.items()})


def run_one(case, baseline):
    name,d,age,expected,ticks = case
    pair = expected=="pair"
    before,clocks = baseline
    s = State()
    release = RECOVER.get(name)
    cursors, stages, first_seen = [],[],{}
    fresh = []
    observed = None
    for i,tick in enumerate(ticks):
        now = tick.at
        if tick.restart=="restart":
            restored = restart(s)
            require(restored==s,"checkpoint drift")
            s = restored
        prev = s
        s = advance(s,tick)
        require(s.exit_checks==tuple(t.at for t in ticks[:i+1]),"exit clock skipped")
        require(s.trace[:len(prev.trace)]==prev.trace,"changed prefix")
        require(all(a<=b for a,b in zip(prev.committed,s.committed)),"cursor rewind")
        for f,r in zip(TF,tick.replies):
            if not r.negative and r.current==now//f*f:
                for t,*_ in r.rows:
                    if t+f<=now:
                        first_seen.setdefault((f,t),now)
        wait = name in UNRESOLVED or (release is not None and now<T+release)
        require(s.waiting==wait,"block or recovery deadline")
        if wait:
            require(s.committed==BASE and not s.trace and bool(s.notices),"unresolved advance")
        else:
            require(s.committed==tuple(now//f*f for f in TF) and not s.pending, "incomplete catch-up")
            want = sorted((t+f,-f) for f,b in zip(TF,BASE) for t in range(b,now//f*f,f)
                          if not (name in ("explicit_resync","attested_gap") and f==60 and t==T-120))
            require(want==[(b.start+b.tf,-b.tf) for b in s.trace],"order/duplicate/skip")
            require(len(s.gaps)==int(name in ("attested_gap","explicit_resync")),"gap proof")
        for b in s.trace[len(prev.trace):]:
            require(b.start+b.tf<=b.fetched==first_seen[b.tf,b.start]<=b.processed==now,"known clock")
            require(b.recovery==(release is not None and now==T+release),"recovery mark")
        # Reconstruct from the immutable prefix only. Do not feed post-signal externals.
        trace = [b.projection() for b in s.trace]
        event,state = decisions(d,age,pair,trace)
        status = classify(s,event)
        if observed:
            require(observed==(event,status),"retroactive decision")
        elif event[0]!="none":
            observed = event,status
            if status=="live":
                require(event[1]==event[2]==now and not prev.waiting,"late forwarding")
                fresh.append(now)
        if name in NORMAL:
            ref = [b for b in before if b[0]<=now]
            require(ref==trace and decisions(d,age,pair,ref)==(event,state), "normal state divergence")
            require(tuple(clocks[i][2:6])==s.committed,"normal cursor divergence")
        stages.append(status)
        cursors.append("/".join(str(x-T) if x else "?" for x in s.attempted)+">"+
                       "/".join(str(x-T) for x in s.committed))
    require(status==expected and len(fresh)==int(expected=="live"),"unexpected final classification")
    require(s.halt==UNRESOLVED.get(name,""),"resync requirement")
    if release is not None:
        require(any(b.processed==T+release for b in s.trace),"no finite recovery")
    old,_ = decisions(d,age,pair,before)
    if name=="upper_retry":
        require(old[0]=="signal" and event[0].startswith("TIMEOUT"),"upper witness")
    if name=="lower_retry":
        require(old[0].startswith("TIMEOUT") and event==("signal",T-60,T+2),"lower witness")
    if name=="fresh_after_retry":
        require(fresh==[T+60],"no fresh signal after retry")
    if name=="restart_committed":
        require(len(prev.trace)>0,"empty checkpoint")
    if name=="multi_minute":
        require(event==("signal",T,T+120),"catch-up timestamp")
    receipts = " ".join(str(b.fetched-T) for b in s.trace)
    notes = " ".join(f"{a-T}:{r}" for a,r in s.notices)
    return [name,d,"PASS",decision_text(old),decision_text(event),status,
            sequence(trace),receipts," ".join(cursors)," ".join(stages),
            notes,len(s.exit_checks),len(fresh),sha256(repr(state).encode()).hexdigest()]


def main():
    cases = list(fixtures())
    runs = list(current(cases))
    with (QA/"current.csv").open(encoding="utf8") as fp:
        require(list(csv.reader(fp))==[list(map(str,r)) for r in first(cases,runs)],"baseline drift")
    out = csv.writer(sys.stdout,lineterminator="\n")
    out.writerow(["case","d","test","before","after","class","trace","receipt","attempted>confirmed",
                  "prefix_class","notices","exit_clock","latest_only","state_sha256"])
    failed = 0
    for case,run in zip(cases,runs,strict=True):
        try:
            out.writerow(run_one(case,run))
        except Exception as exc:
            failed += 1
            out.writerow([*case[:2],"FAIL",str(exc)])
    require(not failed, f"{failed} failed")


if __name__=="__main__":
    main()
