"""Fixed packet suite only. Exits 3 for manual review or 2 for STOP. No launch path."""
import ast
from collections import Counter
import sys

from consistency import inspect_packet
from fixtures import seal, cases
from scope18 import HERE, OLD, OUT, file_hash, load, document, require, digest


def legacy_checks():
    # Read only the fixed source. Never invoke public_inputs, check or __main__.
    tree = ast.parse((OLD/"preflight.py").read_text(encoding="utf8"))
    branch = tree.body[-1]
    require(isinstance(branch, ast.If) and ast.unparse(branch.test) == "__name__ == '__main__'", "main guard")
    stop = branch.body[-1]
    expected = ast.parse("raise SystemExit(2 if pending else 3)").body[0]
    require(ast.dump(stop) == ast.dump(expected), "exit drift")
    sys.path.insert(0, str(OLD))
    import preflight
    require(len(preflight.GATES) == 9 and preflight.GATES[-1] == "scope_approved", "gate drift")
    return preflight.review


def legacy_view(rows):
    # The scope gate is explicitly pending in every projection. No approval fixture.
    return {("scope_approved" if item["slot"] == "scope_ref" else item["slot"]):
            {"status": item["status"], "basis": item["basis"]} for item in rows}


def run():
    frozen = load("cases.json")
    require(frozen == seal(), "fixture drift")
    ref = load("manifest.json")
    review = legacy_checks()
    blank = legacy_view(next(cases())[1])
    baseline = review(blank)
    require(baseline == ["scope_approved"], "scope must stay blocked")
    results = []
    for record, (name, packet, _, _) in zip(frozen["cases"], cases(), strict=True):
        require(name == record["name"] and digest(packet) == record["sha"], "input drift")
        view = legacy_view(packet)
        require(view["scope_approved"]["status"] == "BLOCKED", "scope changed")
        try:
            pending = review(view)
            require_pending = "scope_approved" in pending
            legacy = "same_pending" if pending == baseline else "extra_pending"
        except ValueError:
            legacy = "rejected"
            require_pending = True
        outcome, why, code = inspect_packet(packet, ref)
        match = (outcome == record["expected"] and why == record["reasons"] and
                 code == (3 if record["expected"] == "MANUAL_ONLY" else 2)
                 and require_pending and digest(packet) == record["sha"])
        results.append(dict(case=name, outcome=outcome, reasons=why, exit_code=code,
                            legacy=legacy, same_view=view == blank, match=match))

    counts = Counter(r["outcome"] for r in results)
    extra = sum(r["same_view"] and r["exit_code"] == 2 for r in results)
    passed = all(r["match"] for r in results)
    quality = ("PASS" if extra else "STOP_DUPLICATE") if passed else "FAIL"
    report = dict(quality=quality, real_environment="BLOCK", authenticity="UNKNOWN",
                  legacy_exits=[2,3], identical_projection_negative=extra, counts=dict(counts),
                  checks=results, seal=digest(frozen),
                  code={name:file_hash(HERE/name) for name in ("consistency.py","verify18.py")})
    if (OUT/"first.json").exists():
        require(report == load("first.json"), "result drift")
    else:
        document("first.json", report)
    require(seal() == frozen, "post-check drift")
    print(quality, dict(counts), "new detections", extra, "real environment BLOCK")
    for r in results:
        if not r["match"]:
            print("STOP", r["case"], r["outcome"], r["reasons"])
    return 3 if quality == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(run())
