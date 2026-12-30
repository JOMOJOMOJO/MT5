"""Check a synthetic packet against the frozen example. Never issue authority."""
from datetime import datetime

from scope18 import digest


def utc(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")


def inspect_packet(rows, ref):
    problems, missing = set(), set()
    seen = set()
    expected = ref["materials"]
    for row in rows:
        key = row.get("slot")
        if key not in expected:
            problems.add("unexpected")
            continue
        if key in seen:
            problems.add("duplicate")
        seen.add(key)
        # No scope approval is represented. Only a dummy experiment reference may be compared.
        if key == "scope_ref":
            if row.get("status") != "BLOCKED":
                problems.add("scope")
        elif row.get("status") != "REVIEWED":
            missing.add("unknown")
        basis = row.get("basis")
        if not isinstance(basis, str) or not basis.strip():
            missing.add("blank")
        elif basis != "ref-" + key:
            problems.add("reference")
        for field in ("experiment", "environment"):
            if field not in row:
                missing.add(field)
            elif row[field] != ref[field]:
                problems.add(field)
        try:
            a, b = map(utc, row["window"])
            now = utc(ref["as_of"])
            if a > now:
                problems.add("future")
            if b <= now:
                problems.add("expired")
            if a <= now < b and row["window"] != ref["review_window"]:
                problems.add("window")
        except (KeyError, TypeError, ValueError):
            missing.add("invalid_time")

        data = row.get("data")
        if not isinstance(data, dict) or not data:
            missing.add("no_material")
            continue
        actual = digest(data)
        if not row.get("sha"):
            missing.add("no_hash")
        elif row["sha"] != actual:
            problems.add("hash")
        if actual != ref["digest"][key]:
            problems.add("content")
        if key == "history_closed" and data.get("period") != ref["interval"]:
            problems.add("period")
        if key == "input_identity" and data.get("source") != "toy-ticks" and data.get("claim") == "toy-tick-match":
            problems.add("provenance")
        if key == "symbol_costs" and data != expected[key]:
            problems.add("costs")
        if key == "build_verified" and data != expected[key]:
            problems.add("build")
        if key == "scope_ref" and (data.get("binding") != ref["experiment"] or data.get("marker") != "NO_AUTHORITY"):
            problems.add("scope")
    if seen != set(expected):
        missing.add("missing")
    outcome = "CONFLICT" if problems else "UNKNOWN" if missing else "MANUAL_ONLY"
    return outcome, sorted(problems | missing), 3 if outcome == "MANUAL_ONLY" else 2
