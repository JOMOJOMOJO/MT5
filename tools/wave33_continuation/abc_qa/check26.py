"""Check a frozen witness against the hand-specified pivot coordinates."""
import argparse
import json
from itertools import product

from path26 import run
from scope26 import HERE, QA, digest, manifest
from series import PATHS, minutes


def facts(name, d, early, observed):
    # Independent constants from the plan. No algorithmic swing search here.
    alt, main = name == "A_only", name == "B_only"
    price = lambda x: x if d == 1 else 400-x
    known = lambda n: (n+4)*300  # start=300+300*n, right=2, then close
    a_peak = [23, price(221), known(23), 1] if alt else [17, price(201), known(17), 0]
    b_peak = [40, price(261), known(40), 0]
    specifications = [(d, 15, 8, 141, 11, 59, a_peak,
                       "finished" if early else "paired" if alt else "active")]
    if main:
        specifications.append((d, 31, 24, 156, 27, 89, b_peak if early else None,
                               "paired" if early else "skipped"))
    paired = (main and early) or (alt and not early)
    c = (30, 20, 144, 23, 221) if alt else (43, 37, 179, 40, 261)
    specifications.append((-d, *c, None, "paired" if paired else "active"))
    errors = []
    expected = []
    for side, n, level, lp, origin, op, peak, status in specifications:
        row = dict(d=side, bar=n, level=[level, price(lp)], origin=[origin, price(op)],
                   received=(n+2)*300, origin_known=known(origin), outcome=status)
        if peak is not None:
            row["peak"] = peak
        expected.append(row)
    if observed["breaks"] != expected:
        errors.append("break coordinates, confirmation or disposition")
    pairs = [[int(main), int(main)+1, (c[0]+2)*300]] if paired else []
    if observed["pairs"] != pairs:
        errors.append("pair identity/time")
    s = observed["signal"]
    n = 29 if alt else 23
    if not s or not (300*(n+1) < s[0] <= 300*(n+2) and s[0] > a_peak[2]
                     and s[1] == "SIMPLE_REACTION_BREAK"):
        errors.append("A signal phase")
    return errors


def possibilities(base_keeps_c, b_only_link):
    # Boolean constraints: retain baseline C, activate B, enforce connected pair.
    # A historical veto could remove C, never turn a required removal into survival.
    return [[admit_b, keep_c] for admit_b, keep_c in product((False, True), repeat=2)
            if keep_c == base_keeps_c and admit_b and not (b_only_link and admit_b and keep_c)]


def evaluate():
    if (QA/"inputs.sha256").read_text(encoding="utf-8").splitlines() != list(manifest()):
        raise ValueError("STOP: input difference")
    traces, errors, counter = {}, [], []
    for name in PATHS:
        for d in (1, -1):
            key = name + ("_buy" if d == 1 else "_sell")
            results = traces[key] = {}
            for early in (False, True):
                arm = "release" if early else "current"
                try:
                    trace = run(minutes(name, d), early)
                    results[arm] = trace
                    for reason in facts(name, d, early, trace):
                        errors.append([key, arm, reason])
                except Exception as e:
                    errors.append([key, arm, type(e).__name__, str(e)])
            if any(row[0] == key for row in errors):
                continue
            base, changed = results["current"], results["release"]
            if base["signal"] != changed["signal"]:
                errors.append([key, "prefix changed"])
            if name != "B_only":
                continue
            a, b, c = changed["breaks"]
            link = (b["peak"][:2] == c["origin"] and a["peak"][0] != c["origin"][0]
                    and a["peak"][1] != c["origin"][1] and b["peak"][2] < c["received"])
            allowed = possibilities(base["breaks"][-1]["outcome"] == "active", link)
            results["solutions"] = allowed
            if link and not allowed:
                counter.append(key)
    return dict(technical="BLOCK" if errors else "PASS", adoption="BLOCK",
                three_requirements="FAIL" if not errors and len(counter) == 2 else "BLOCK",
                counterexamples=counter, errors=errors, synthetic=traces,
                scripts={f: digest((HERE/f).read_text(encoding="utf-8"))
                         for f in ("check26.py", "path26.py")})


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--seal", action="store_true")
    args = cli.parse_args()
    result = evaluate()
    text = json.dumps(result, sort_keys=True, indent=2)+"\n"
    out = QA/"first.json"
    if args.seal:
        with out.open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
    elif out.read_text(encoding="utf-8") != text:
        raise ValueError("sealed trace mismatch")
    print(digest(text), result["technical"], result["three_requirements"], result["errors"])
    if result["technical"] != "PASS":
        raise SystemExit(2)
