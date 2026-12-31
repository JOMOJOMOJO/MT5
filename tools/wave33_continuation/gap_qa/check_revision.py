"""Reproduce all first outputs and re-evaluate only the changed synthetic record."""
from collections import Counter
from dataclasses import asdict
import json

from correction import CASE, QA, pin, revision
from fixtures import suite, digest
from passive import classify
from projection import TRIO
from verify21 import test


def run():
    if pin()!=json.loads((QA/"correction.json").read_text()):
        raise ValueError("correction or code drift")
    original=suite()
    original_hash=digest(original)
    corrected=revision()
    if [k for k in original if original[k]!=corrected[k]]!=[CASE]:
        raise ValueError("other changed inputs")
    initial=json.loads(json.dumps(test()))  # tuples in failure details serialize as arrays
    if initial!=json.loads((QA/"first.json").read_text()):
        raise ValueError("first results not reproduced")
    if [x[0] for x in initial["summary"]["failures"]]!=[CASE]:
        raise ValueError("unexpected first failure")
    # The other 73 observations just ran under the identical pinned inputs.
    reports=initial["tests"].copy()
    item=corrected[CASE][0]
    item_hash=digest(item)
    reports[CASE]=asdict(classify(item))
    if reports[CASE]!=asdict(classify(item)) or digest(item)!=item_hash or digest(original)!=original_hash:
        raise ValueError("round trip drift")
    failures=[]
    for name,(_,expected) in corrected.items():
        r=reports[name]
        if (r["verdict"],r["seen"],r["accepted"])!=expected:
            failures.append(name)
    changed=[k for k,r in reports.items() if r!=initial["tests"][k]]
    if changed!=[CASE] or not reports[CASE]["complete"]:
        raise ValueError("unintended output change")
    return dict(status="FAIL" if failures else "PASS",operational="BLOCK",failures=failures,
                classes=dict(Counter(r["verdict"] for r in reports.values())),
                first_reproduced=True,unchanged=len(reports)-len(changed),corrected=reports[CASE],
                reports_sha256=digest(reports),same_W={k:reports[k]["reason"] for k in TRIO})


if __name__=="__main__":
    result=run()
    print(json.dumps(result,sort_keys=True,indent=2))
    if result["failures"]:
        raise SystemExit(1)
