"""Phase 1: generate and seal predictions BEFORE reading the reference events."""
from pathlib import Path
import argparse
from collections import Counter
from fixed import OUT, roster, windows, digest, encode, output, check, seal
from engine import Lane
from compare import canon


def model(start,warm,bars):
    lane=Lane(start,warm,bars[0])
    idx=[0]*len(lane.events)
    last=0
    for i,b in enumerate(bars[1:],1):
        lane.feed(b)
        idx.extend([i]*(len(lane.events)-len(idx)))
        last=i
        if lane.done:
            break
    return dict(events=lane.events,indices=idx,last=last,done=lane.done)


def predict(folder):
    ids=roster()
    starts,inputs=windows(ids)
    summary=[]
    dest=folder/"local"
    dest.mkdir(exist_ok=True,parents=True)
    with (dest/"predictions.jsonl").open("x",encoding="utf8",newline="") as fp:
        for k in ids:
            sample=inputs.get(k)
            status,reason="OK",""
            result=dict(events=[],indices=[],last=None,done=False)
            if not sample:
                status,reason="MISSING_INPUT","no_window"
            else:
                warm,tape=sample
                try:
                    result=model(starts[k],warm,tape)
                    if not result["done"]:
                        status,reason="UNTERMINATED","end_of_window"
                except Exception as exc:
                    status,reason="REPLAY_ERROR",type(exc).__name__
            # Only timing, not OHLC, retained with predictions for per-side exposure checks.
            timing=[[b.tf,b.t,b.at] for b in tape] if sample else []
            prev={str(tf):q[-1].t for tf,q in warm.items()} if sample else {}
            payload=encode(dict(key=k,times=timing,previous=prev,result=result))
            fp.write(payload+"\n")
            summary.append(dict(key=k,stage=status,reason=reason,n=len(result["events"]),
                                trace=digest(encode([canon(e) for e in result["events"]])),
                                payload=digest(payload)))
    output(folder,"predicted",summary)
    seal(folder,"prediction_seal",["predicted.csv","local/predictions.jsonl"])
    print(len(summary),Counter(r["stage"] for r in summary),sum(r["n"] for r in summary))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--out",type=Path,default=OUT)
    predict(cli.parse_args().out)
