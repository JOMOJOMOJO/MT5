"""Consume local predictions with the committed per-key digests."""
import json
from fixed import OUT, read, digest, encode, check, sha, roster
from compare import canon


def records(folder):
    ids=roster()
    for row in read(OUT/"prediction_seal.csv"):
        check(sha(folder/row["file"])==row["sha256"],"unsealed prediction")
    index=read(folder/"predicted.csv")
    check([r["key"] for r in index]==list(ids),"prediction roster")
    with (folder/"local/predictions.jsonl").open(encoding="utf8") as f:
        for k,r,line in zip(ids,index,f,strict=True):
            check(digest(line.rstrip("\n"))==r["payload"],k)
            obj=json.loads(line)
            events=obj["result"]["events"]
            check(obj["key"]==k and len(events)==int(r["n"]) and
                  digest(encode([canon(e) for e in events]))==r["trace"],k)
            yield k,ids[k],r,obj
