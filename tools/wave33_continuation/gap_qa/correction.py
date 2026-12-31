"""One artificial window endpoint adjustment. The first fixture stays frozen."""
import json
from hashlib import sha256

from fixtures import suite, digest
from scope21 import HERE, QA, manifest

CASE="later_same_second"


def revision():
    if manifest()!=(QA/"inputs.sha256").read_text():
        raise ValueError("baseline drift")
    data=suite()
    q=data[CASE][0]["queries"][1]
    if (q["request"],q["receipt"],q["stop"])!=(300,300,302):
        raise ValueError("unexpected source")
    q["stop"]=300
    return data


def pin():
    paths=[HERE/name for name in ("correction.py","verify21.py","passive.py","projection.py")]
    paths.append(QA/"first.json")
    return {"base":"44497770","case":CASE,"change":"second query stop 302 -> 300 only",
            "expected":"same 74 outcomes as registered, all other outputs unchanged",
            "expanded":digest(revision()),
            "sha256_lf":{p.name:sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest() for p in paths}}


if __name__=="__main__":
    print(json.dumps(pin(),indent=2,sort_keys=True))
