"""Independent expected endpoint tables vs. paired synthetic traces."""
import argparse
from collections import Counter
import json

from adapter import source_guards
from fixtures import cases, K0, K1, T0, M5
from lane import simulate
from scope25 import HERE, QA, digest, manifest

# Fixed decision tables independent of the adapter and engine transitions.
OLD = {"room_short", "refresh_tick_false", "risk_invalid", "inside", "volume_false"}
NEW = {"plan_tick_false", "disabled", "calc_false", "check_false", "loss_nonnegative"}
UNCLEAR = {"send_unknown", "backdated", "before_last", "id_reused", "duplicate",
           "sequence_unknown", "proof_missing", "late_return"}
# ordered events, same-direction owner, opposite owner, A termination and time in bars
RETAINED = {
    "fresh": ("skip timeout consumed", "-", "-", "timeout", 2),
    "repeat": ("consumed", "A", "-", "", None),
    "connected": ("C connected", "-", "-", "connected", 1),
    "confirmed": ("confirmed", "-", "-", "confirmed", 1),
    "origin": ("origin B", "B", "-", "origin", 1),
    "timeout": ("timeout B", "B", "-", "timeout", 2),
    "prior_break": ("skip consumed", "A", "-", "", None),
}
FINISHED = {
    "fresh": ("B consumed", "B", "-"),
    "repeat": ("consumed", "-", "-"),
    "connected": ("C", "-", "C"),
    "confirmed": ("", "-", "C"),
    "origin": ("B", "B", "-"),
    "timeout": ("B", "B", "-"),
    "prior_break": ("skip consumed", "-", "-"),
}


def expected(c, altered):
    finish = c.path in OLD or (altered and c.path in NEW)
    events, same, rev, why, offset = ((*FINISHED[c.follow], "finish", 0)
                                     if finish else RETAINED[c.follow])
    return dict(events=events.split(), owner=same, reverse=rev,
                key=K0 if c.follow in ("repeat", "connected", "confirmed") else K1,
                end=why, finishes=int(finish), active_on_return=not finish,
                ended_at=None if offset is None else T0+offset*M5)


def check_guard(path):
    # Immutable facts, including the sticky historical flag after mark(false).
    sent = path in {"send_false", "send_rejected", "send_unknown",
                    "done", "partial", "placed", "filled"}
    pending = path in {"send_unknown", "placed", "done"}
    return {
        "ever": sent or path == "ever_only",
        "submitted": pending,
        "position": path in {"partial", "filled"},
        "finishes": int(path == "already_done"),
        "active_on_return": path not in {"already_done", "inactive"},
        "record": dict(sends=int(sent), pending=pending or path == "pending_self",
                       attempted=sent, accepted=path in {"placed", "done", "partial", "filled"},
                       fill=path if path in {"partial", "filled"} else ""),
    }


def differences(expected_values, actual, prefix=""):
    for k, v in expected_values.items():
        if isinstance(v, dict):
            yield from differences(v, actual[k], prefix+k+".")
        elif v != actual[k]:
            yield [prefix+k, v, actual[k]]


def evaluate():
    if list(manifest()) != (QA/"inputs.sha256").read_text(encoding="utf-8").splitlines():
        raise ValueError("STOP: input mismatch")
    source_guards()
    counts, failures, rows = Counter(), [], []
    details = {}
    for i, c in enumerate(cases(), 1):
        old, _, errors = simulate(c, False)
        new, verdict, errors2 = simulate(c, True)
        errors += errors2
        wanted = ("RELEASED" if c.path in NEW else
                  "UNKNOWN" if c.path in UNCLEAR else "PROTECTED")
        if verdict != wanted:
            errors.append(["disposition", wanted, verdict])
        if c.group == "guard":
            errors += list(differences(check_guard(c.path), old))
        else:
            for variant, seen in ((False, old), (True, new)):
                errors += list(differences(expected(c, variant), seen, str(variant)+"."))
                if seen["record"]["sends"] or seen["record"]["pending"] or seen["position"]:
                    errors.append("unexpected execution")
        if c.path not in NEW and old != new:
            errors.append("control changed")
        if old["record"] != new["record"]:
            errors.append("order state changed")
        if errors:
            failures.append([i, c.path, c.follow, c.direction, errors])
        counts[c.group] += 1
        counts[verdict] += 1
        if c.group == "guard":
            counts["guard_"+verdict] += 1
        if c.path in OLD:
            counts["existing_controls"] += 1
        if old["owner"] != "B" and new["owner"] == "B":
            counts[c.group+"_new_B"] += 1
        if old["reverse"] != new["reverse"]:
            counts["reverse_"+c.follow] += 1
        key = c.group+"/"+c.path+"/"+c.follow
        pair = [old, new, verdict]
        if c.direction == 1:
            details[key] = pair
        elif details.get(key) != pair:
            failures.append([i, "direction mismatch", key])
        rows.append([c.direction, key, pair])
    if len(rows) != 116 or len(details) != 58:
        failures.append(["coverage"])
    verdict = "FAIL" if failures else "PASS" if counts["matrix_new_B"] else "STOP"
    return dict(status=verdict, adoption="BLOCK", total=len(rows), counts=counts,
                failures=failures, trace_sha256=digest(json.dumps(rows, sort_keys=True)),
                scripts={f: digest((HERE/f).read_text(encoding="utf-8"))
                         for f in ("adapter.py", "lane.py", "check25.py")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal", action="store_true")
    args = parser.parse_args()
    result = evaluate()
    body = json.dumps(result, sort_keys=True, indent=2)+"\n"
    out = QA/"first.json"
    if args.seal:
        with out.open("x", encoding="utf-8", newline="\n") as f:
            f.write(body)
    elif out.read_text(encoding="utf-8") != body:
        raise ValueError("FAIL: output differs from first seal")
    print(digest(body), result["status"], result["counts"], result["failures"][:2])
    if result["status"] != "PASS":
        raise SystemExit(2)
