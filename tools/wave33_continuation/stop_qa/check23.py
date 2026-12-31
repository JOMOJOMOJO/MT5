"""R23-A offline only. No history reads, no terminal or broker interfaces."""
import argparse
import json
import math
import sys
from collections import Counter
from decimal import Decimal
from fractions import Fraction as Q

from fixtures import cases
from proof23 import proof
from scope23 import HERE, QA, digest, manifest

CENT = Q(1, 100)


def eligible(c):
    if (c.origin != "synthetic-exact" or c.d not in (1, -1) or c.digits != 2
            or c.point != "0.01" or c.tick != "0.01"):
        return None
    values = [Decimal(s) for s in (c.bid, c.ask, c.wave, c.extra)]
    if any(not x.is_finite() or x <= 0 or x > 8192 for x in values):
        return None
    b, a, w, extra = (Q(x) for x in values)
    if any((x * 100).denominator != 1 for x in (b, a, w)):
        return None
    if not (0 <= a-b <= 10 and (w <= b if c.d == 1 else w >= a)):
        return None
    if (c.stop, c.freeze, extra) == (20, 0, 10):
        group = "saved"
    elif ((c.stop, c.freeze) in ((20, 0), (0, 20), (20, 20), (0, 0))
          and extra in {Q(s) for s in ("9.99", "10.01", "9.5", "10.5")}):
        group = "control"
    else:
        return None
    raw = w - c.d * (a - b + (extra + max(c.stop, c.freeze))*CENT)
    if not CENT <= raw <= 8192:
        return None
    return group, raw


def oracle(raw, d):
    # floor in oriented coordinates also gives -ceil for negative coordinates.
    n = d * ((d * raw) // CENT)
    if not 0 <= d*(raw - n*CENT) < CENT:
        raise ArithmeticError("not the minimal outward tick")
    return n


def extracted(c):
    point, tick = float(c.point), float(c.tick)
    spread = (float(c.ask) - float(c.bid)) / point
    minimum = max(c.stop, c.freeze) * point
    pad = (spread + float(c.extra))*point + minimum
    raw = float(c.wave) - c.d*pad
    v = raw / tick
    direction = -c.d
    n = math.ceil(v-1e-9) if direction > 0 else math.floor(v+1e-9)
    # Only the final NormalizeDouble is modeled as nearest decimal digits.
    return n, round(n*tick, c.digits)


def classify(delta):
    return "short" if delta > 0 else "excess" if delta < 0 else "exact"


def evaluate():
    if (QA / "inputs.sha256").read_text(encoding="utf-8").splitlines() != list(manifest()):
        raise ValueError("STOP: frozen input difference")
    if (sys.float_info.radix, sys.float_info.mant_dig, sys.float_info.rounds) != (2, 53, 1):
        raise ValueError("STOP: binary64 RN required")
    counts, rejected = Counter(), Counter()
    differences = []
    for i, (group, c) in enumerate(cases(), 1):
        accepted = eligible(c)
        if accepted is None or accepted[0] != group:
            rejected[group] += 1
            if group != "invalid" or accepted is not None:
                differences.append([i, group, "eligibility"])
            continue
        expected = oracle(accepted[1], c.d)
        directed, price = extracted(c)
        final = Q(str(price)) / CENT
        a = c.d*(directed-expected)
        b = c.d*(final-expected)
        counts[(group, c.d, classify(a), classify(b))] += 1
        if a or b or price != float(expected*CENT):
            differences.append([i, group, "geometry", a, str(b)])
    if sum(counts.values()) + sum(rejected.values()) != 164 or rejected != {"invalid": 16}:
        differences.append([0, "all", "coverage"])
    try:
        bounds = proof()
    except ArithmeticError as err:
        bounds = {"status": "BLOCK", "stage": str(err)}
    geometric = any(r[1:3] == ["saved", "geometry"] for r in differences)
    primary = ("FAIL" if geometric else "BLOCK" if rejected["saved"]
               or sum(v for k, v in counts.items() if k[0] == "saved") != 116
               else bounds["status"])
    return dict(primary=primary, qa="FAIL" if differences else primary, native="BLOCK",
                counts=[dict(group=g, d=d, directed=a, normalized=b, n=v)
                        for (g, d, a, b), v in sorted(counts.items())],
                unknown=dict(rejected), differences=differences, proof=bounds,
                scripts={name: digest((HERE / name).read_text(encoding="utf-8"))
                         for name in ("proof23.py", "check23.py")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal", action="store_true", help="create first result once")
    args = parser.parse_args()
    out = QA / "first.json"
    result = evaluate()
    body = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.seal:
        with out.open("x", encoding="utf-8", newline="\n") as f:
            f.write(body)
    elif out.read_text(encoding="utf-8") != body:
        raise ValueError("FAIL: sealed output changed")
    print(digest(body), result["primary"], result["qa"], result["counts"],
          result["unknown"], result["differences"][:1])
    if result["qa"] != "PASS":
        sys.exit(2)
