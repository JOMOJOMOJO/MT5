"""First-result seal and deterministic verification, restricted to generated cases."""
import argparse
from collections import Counter
from copy import deepcopy
import json

from fixtures import cases
from observe import inspect, legacy, outcome
from scope24 import HERE, QA, digest, manifest


def run():
    if (QA/"inputs.sha256").read_text(encoding="utf-8").splitlines() != list(manifest()):
        raise ValueError("STOP: frozen inputs changed")
    rows, projections, failures = [], [], []
    for name, expected, t in cases():
        original = deepcopy(t)
        bound, status = inspect(t)
        after = outcome(t)
        early = deepcopy(t)
        for key in ("result", "fill"):
            del early["stages"][key]
        if t != original or inspect(early) != (bound, status):
            failures.append(name + ": mutation or downstream dependency")
        if status != expected or (status in ("PRICE_DIFF", "NEW_EQUAL", "CONSISTENT")
                                  and bound != "BOUND"):
            failures.append(name + ": classification")
        if after != ("FILL_DIFF" if name == "different_fill" else "SAME_PRICE"):
            failures.append(name + ": outcome")
        rows.append([name, bound, status, after])
        if len(rows) <= 6:
            projections.append(legacy(t))
    unique = len({json.dumps(r, sort_keys=True) for r in projections})
    old_unknown = sum(inspect(r) == ("UNKNOWN", "UNKNOWN") for r in projections)
    new = Counter(r[2] for r in rows[:6])
    if len(rows) != 29 or unique != 1 or old_unknown != 6:
        failures.append("coverage or legacy projection")
    verdict = "FAIL" if failures else "PASS" if len(new) > 1 else "STOP"
    return dict(verdict=verdict, native="BLOCK", failures=failures,
                common_projections=unique, projected_unknown=old_unknown,
                enriched_first_six=new, counts=Counter(r[2] for r in rows),
                columns=["fixture", "request_binding", "classification", "downstream"],
                synthetic=rows, code={f: digest((HERE/f).read_text(encoding="utf-8"))
                                      for f in ("check24.py", "observe.py")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal", action="store_true")
    args = parser.parse_args()
    result = run()
    text = json.dumps(result, sort_keys=True, indent=2) + "\n"
    path = QA/"first.json"
    if args.seal:
        with path.open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
    elif path.read_text(encoding="utf-8") != text:
        raise ValueError("FAIL: sealed result difference")
    print(digest(text), result["verdict"], result["counts"], result["enriched_first_six"],
          result["failures"])
    if result["verdict"] != "PASS":
        raise SystemExit(2)
