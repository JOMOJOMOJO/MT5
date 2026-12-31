"""Separate two-series check. The original six and first verdict stay sealed."""
import argparse
import json

from check26 import facts, possibilities
from path26 import run, stream
from scope26 import HERE, QA, digest
from series import minutes
from witness_input import witness, lock


def inspect(d):
    bars = list(witness(d))
    errors = []
    if sum(x != y for x, y in zip(bars, minutes("B_only", d))) != 1:
        errors.append("not a single wick")
    seen = {}
    for early in (False, True):
        data = run(iter(bars), early)
        errors += facts("B_only", d, early, data)
        seen["release" if early else "current"] = data
        if data["signal"] != [7440, "SIMPLE_REACTION_BREAK", *[
                p if d > 0 else 400-p for p in (129, 145.01, 146.4)]]:
            errors.append("A signal")
    base, changed = seen["current"], seen["release"]
    a, b, c = changed["breaks"]
    # Check the fixed constraints directly in integer points over all bars,
    # including the M1 contemporaneous with the C break.
    orient = lambda v: round(100*(v if d == 1 else 400-v))
    upper = [x for x in stream(iter(bars)) if x.tf == 300]
    if any(orient(x.edge(-d)) <= 5900 for x in bars if x.at > a["received"]):
        errors.append("A origin")
    if any(orient(x.edge(-d)) <= 8900 for x in bars if x.at > b["received"]):
        errors.append("B origin")
    if any(orient(x.edge(d)) > 26100 or
           1000*(26100-orient(x.c)) > 618*(26100-8900) for x in upper[41:]):
        errors.append("B extension/deep close")
    if not (len(upper) == 44 and 43-15 < 96 and 43-31 < 96 and
            b["peak"][2] <= upper[43].t < c["received"] and "peak" not in c
            and orient(upper[42].c) >= 17900 > orient(upper[43].c)):
        errors.append("phase")
    link = (b["peak"][:2] == c["origin"] and
            all(x != y for x, y in zip(a["peak"][:2], c["origin"])))
    solutions = possibilities(base["breaks"][-1]["outcome"] == "active", link)
    if solutions or not link:
        errors.append("constraint")
    return dict(errors=errors, solutions=solutions, traces=seen)


def main(seal):
    if list(lock()) != (QA/"witness.sha256").read_text(encoding="utf-8").splitlines():
        raise ValueError("input change")
    rows = {}
    for d in (1, -1):
        try:
            rows[d] = inspect(d)
        except Exception as e:
            rows[d] = {"errors": [type(e).__name__ + ": " + str(e)]}
    ok = all(not row["errors"] for row in rows.values())
    result = dict(original="BLOCK", supplemental_check="PASS" if ok else "BLOCK",
                  conditional_conjunction="FAIL" if ok else "BLOCK", adoption="BLOCK",
                  synthetic=rows, code=digest((HERE/"witness.py").read_text(encoding="utf-8")))
    text = json.dumps(result, sort_keys=True, indent=2)+"\n"
    out = QA/"witness.json"
    if seal:
        with out.open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
    elif out.read_text(encoding="utf-8") != text:
        raise ValueError("sealed output changed")
    print(digest(text), result["supplemental_check"], result["conditional_conjunction"],
          [row["errors"] for row in rows.values()])
    if not ok:
        raise SystemExit(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal", action="store_true")
    main(parser.parse_args().seal)
