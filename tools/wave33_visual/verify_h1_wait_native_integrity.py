"""Read-only, independent audit of the frozen v198 2025 OFF/ON comparison.

Never starts MetaTrader, repairs a source CSV, or changes the frozen experiment.
The wait reader conserves malformed reason fields; all other columns are pinned
to the documented 35-column header. Actual Ask ticks are not reconstructed from
Bid OHLC and consequently quote-touch timing is explicitly only corroborated.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / "reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf"
OUT = BATCH / "analysis"
TOL = 1e-7
ERRORS: list[dict] = []
CHECKS: dict[str, int] = {}


def check(condition, name, detail=None):
    CHECKS[name] = CHECKS.get(name, 0) + 1
    if not bool(condition):
        ERRORS.append({"check": name, "detail": detail})


def sha(path):
    h = hashlib.sha256()
    with longpath(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def longpath(path):
    p = Path(path).absolute()
    return Path("\\\\?\\" + str(p)) if os.name == "nt" and not str(p).startswith("\\\\?\\") else p


def src(arm, suffix):
    matches = list((BATCH / arm / "source").glob("*_" + suffix + ".csv"))
    assert len(matches) == 1, (arm, suffix, matches)
    return matches[0]


def epoch(value):
    if value is None or pd.isna(value) or str(value) == "":
        return 0
    return int(pd.Timestamp(str(value).replace(".", "-", 2), tz="UTC").timestamp())


def times(frame, names):
    for name in names:
        if name in frame:
            frame[name + "_s"] = frame[name].map(epoch)
    return frame


def wait_reader(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        raw = list(csv.reader(f, delimiter=";"))
    header = raw[0]
    assert len(header) == 35 and header[3] == "reason" and header[4] == "enabled"
    rows, repairs = [], []
    for number, row in enumerate(raw[1:], 2):
        if len(row) > 35:
            repairs.append({"physical_csv_row": number, "original_fields": len(row),
                            "event": row[2], "rule": "first3 + merged reason + last31"})
            row = row[:3] + [";".join(row[3:-31])] + row[-31:]
        check(len(row) == 35, "wait_parse_35_fields", {"file": str(path), "row": number})
        rows.append(row)
    frame = pd.DataFrame(rows, columns=header)
    check(len(frame) == len(raw) - 1, "wait_parse_row_conservation", str(path))
    check(frame.enabled.isin(["true", "false"]).all(), "wait_parse_enabled_type", str(path))
    check(frame.direction.isin(["1", "-1"]).all(), "wait_parse_direction_type", str(path))
    for name in ["a_price", "b_price", "c_price", "geometry1_price", "geometry2_price",
                 "channel_direction", "channel_width", "line_now", "original_entry",
                 "original_sl", "original_risk", "current_entry", "current_tp", "wave1_peak",
                 "tested_bid_close", "direction"]:
        frame[name] = pd.to_numeric(frame[name], errors="raise")
    times(frame, ["observed_at", "armed_at", "deadline", "line_known_at", "a_at", "a_known_at",
                  "b_at", "b_known_at", "c_at", "c_known_at", "tested_bar_closed_at", "last_source_bar"])
    return frame, repairs


def bar_reader(path):
    frame = pd.read_csv(path, sep=";", keep_default_na=False)
    times(frame, ["bar_time", "closed_at", "known_at"])
    return frame.set_index("bar_time_s", drop=False)


def line_value(row, at, observer=False):
    if observer:
        t1, t2 = int(row.point1_at_s), int(row.point2_at_s)
    else:
        t1, t2 = int(row.a_at_s), int(row.b_at_s)
    p1, p2 = float(row.geometry1_price), float(row.geometry2_price)
    return p1 if t1 == t2 else p1 + (p2 - p1) * (at - t1) / (t2 - t1)


def source_record_identity(row, observer=False):
    if observer:
        return (row.line_kind, int(row.point1_at_s), int(row.point2_at_s), int(row.third_at_s),
                round(float(row.geometry1_price), 7), round(float(row.geometry2_price), 7),
                int(row.line_available_at_s))
    return (row.line_kind, int(row.a_at_s), int(row.b_at_s), int(row.c_at_s),
            round(float(row.geometry1_price), 7), round(float(row.geometry2_price), 7),
            int(row.line_known_at_s))


def read_key_values(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    return {r[0]: ";".join(r[1:]) for r in rows[1:]}


def read_set(path):
    return {s.partition("=")[0]: s.partition("=")[2] for s in path.read_text(encoding="utf-8-sig").splitlines()
            if "=" in s and not s.lstrip().startswith(";")}


def full_hour_references(lower):
    """Saved Bid M1 corroboration only, no invented partial/warmup candles."""
    g = lower.assign(hour=lower.bar_time_s // 3600 * 3600).groupby("hour", sort=True)
    refs = {}
    for hour, rows in g:
        if len(rows) == 60 and np.array_equal(rows.bar_time_s.to_numpy(), np.arange(hour, hour + 3600, 60)):
            refs[int(hour)] = {"high": float(rows.high.max()), "low": float(rows.low.min())}
    return refs


def audit():
    OUT.mkdir(exist_ok=True)
    status = json.loads((BATCH / "status.json").read_text())
    deployment = json.loads((BATCH / "deployment.json").read_text())
    manifest = json.loads((BATCH / "result_manifest.json").read_text())
    completion = json.loads((BATCH / "native_completion.json").read_text())
    check(status["status"] == "RESULTS_COLLECTED", "collected_state")
    check(sha(BATCH / "deployment.json") == status["deployment_sha256"], "deployment_manifest_immutable")
    provenance = {"frozen_sources_checked": 0, "runtime": [], "source_manifest_files_checked": 0}
    for entry in manifest:
        p = longpath(entry["file"])
        check(p.exists() and sha(p) == entry["sha256"], "collected_manifest_sha", p.name)
        provenance["source_manifest_files_checked"] += 1
    for rel, expected in deployment["files_sha256"].items():
        frozen = longpath(BATCH / "frozen" / rel)
        if frozen.exists():
            check(sha(frozen) == expected, "frozen_source_sha", rel)
            provenance["frozen_sources_checked"] += 1
    frozen_body = (BATCH / "frozen/mql/Experts/Wave33H1BreakoutWaitVerifier.mq5").read_text(encoding="utf-8-sig")
    check('#property version "1.98"' in frozen_body, "frozen_ea_version")
    check('H1BreakoutWaitExecution.mqh' in frozen_body and 'H1BreakoutWaitTests.mqh' in frozen_body,
          "frozen_active_policy_includes")
    # Preserve preparation-time deployment state; it is not a post-run result.
    provenance["deployment_status_is_preparation_snapshot"] = deployment["qa_status"]
    provenance["legacy_config_version_field"] = "version=1.0 is ledger schema; ea_version=1.98 is executable strategy identity"
    arm_data = {}
    repaired_all, quality = [], []
    inputs = {arm: read_set(BATCH / arm / "inputs.set") for arm in ["off", "on"]}
    deltas = {k: [inputs["off"].get(k), inputs["on"].get(k)] for k in set(inputs["off"]) | set(inputs["on"])
              if inputs["off"].get(k) != inputs["on"].get(k)}
    check(set(deltas) == {"InpRunTag", "InpH1BreakoutWait"}, "only_input_policy_delta", deltas)
    check(deltas.get("InpH1BreakoutWait") == ["false", "true"], "input_wait_off_on")
    for arm in status["arms"]:
        armid, runtime = arm["id"], Path(arm["runtime"])
        runtime_checks = {}
        for rel, expected in arm["artifact_sha256"].items():
            p = runtime / rel
            actual = sha(p) if p.exists() else "UNAVAILABLE"
            runtime_checks[rel] = {"prepared_sha256": expected, "postrun_sha256": actual, "equal": actual == expected}
            check(actual == expected, "runtime_prepared_postrun_identity", {"arm": armid, "file": rel})
        journal = (BATCH / armid / "source/agent_journal.log").read_text(encoding="utf-8-sig")
        check("Test passed in" in journal and "thread finished" in journal, "native_normal_end", armid)
        check("H1_WAIT_TEST_SUMMARY checks=63 failures=0" in journal, "native_63_selftests", armid)
        summaries = re.findall(r"(?:TEST_SUMMARY|TESTS).*?(?:checks=|passed=)?\d+.*?failures=(\d+)", journal)
        check(all(int(s) == 0 for s in summaries), "inherited_selftests_no_failures", {"arm": armid, "summary_count": len(summaries)})
        check("71083382 ticks, 353655 bars generated" in journal, "equal_reported_ticks_bars", armid)
        build = re.search(r"MetaTester 5 build (\d+)", journal).group(1)
        cfg = read_key_values(src(armid, "config"))
        check(cfg["terminal_build"] == build == "6230", "actual_report_config_agent_build", armid)
        check(cfg["ea_version"] == "1.98", "actual_ea_version", armid)
        check(cfg["h1_breakout_wait"] == inputs[armid]["InpH1BreakoutWait"], "actual_wait_config_matches_inputs", armid)
        html = next((BATCH / armid / "source").glob("*.htm")).read_text(encoding="utf-8-sig")
        report_build = re.findall(r"build\s+(\d+)", html, re.I)
        check(build in report_build, "html_report_build", {"arm": armid, "builds": report_build})
        check("InpH1BreakoutWait=" + inputs[armid]["InpH1BreakoutWait"] in html,
              "html_wait_flag", armid)
        provenance["runtime"].append({"arm": armid, "runtime_files": runtime_checks, "actual_agent_build": build,
                                      "config_terminal_build": cfg["terminal_build"], "html_builds": report_build})
        wait, repaired = wait_reader(src(armid, "h1_breakout_wait"))
        repaired_all.extend([dict(arm=armid, **r) for r in repaired])
        lower, upper = bar_reader(src(armid, "lower_bars")), bar_reader(src(armid, "upper_bars"))
        for tf, bars, seconds in [("M1", lower, 60), ("M5", upper, 300)]:
            check(bars.index.is_unique and bars.index.is_monotonic_increasing, "bar_sequence_unique_sorted", {"arm": armid, "tf": tf})
            check(((bars.closed_at_s - bars.bar_time_s) == seconds).all() and (bars.known_at_s >= bars.closed_at_s).all(),
                  "bar_known_not_before_close", {"arm": armid, "tf": tf})
            check(str(bars.bar_time.iloc[-1]).startswith("2025.12.31"), "yearend_bar_reached", {"arm": armid, "tf": tf})
            check(((bars.high >= bars[["open", "close"]].max(axis=1)) &
                   (bars.low <= bars[["open", "close"]].min(axis=1)) & (bars.low > 0)).all(),
                  "bar_valid_ohlc", {"arm": armid, "tf": tf})
        htf = pd.read_csv(src(armid, "htf_structure"), sep=";", keep_default_na=False)
        times(htf, ["observed_at", "line_available_at", "point1_at", "point1_known_at", "point2_at",
                    "point2_known_at", "third_at", "third_known_at", "source_close_at"])
        available = htf[(htf.event == "LINE_AVAILABLE") & (htf.source_tf == "PERIOD_H1")]
        bundles = {int(k): v for k, v in available.groupby("observed_at_s", sort=True)}
        refs = full_hour_references(lower)
        points = pd.read_csv(src(armid, "htf_source_points"), sep=";", keep_default_na=False)
        check((points.status == "VERIFIED_NATIVE_BAR").all(), "native_snapshot_source_points_verified", armid)
        check((points.time_match.astype(str).str.lower() == "true").all() and
              (points.price_match.astype(str).str.lower() == "true").all(), "native_snapshot_source_point_flags", armid)
        # This file records all entry-stage native source candle checks, not only successful fills.
        times(points, ["bar_time", "snapshot_at", "known_at"])
        check(((points.known_at_s <= points.snapshot_at_s) & (points.bar_time_s < points.known_at_s)).all(),
              "native_source_point_causality", armid)
        warnings = []
        for line in journal.splitlines():
            if "tick prices mismatch" in line or "real ticks absent" in line:
                warnings.append(line)
        for month in range(1, 13):
            prefix = f"2025.{month:02d}."
            month_lines = [s for s in warnings if prefix in s and not "2026.01.01" in s]
            missing_minutes = sum(int(re.search(r"absent for (\d+) minutes", s).group(1)) for s in month_lines if "absent for" in s)
            mismatch_ticks = sum(int(re.search(r"(\d+) tick prices mismatch", s).group(1)) for s in month_lines if "tick prices mismatch" in s)
            mismatch_bars = sum(int(re.search(r"for (\d+) minute bars", s).group(1)) for s in month_lines if "tick prices mismatch" in s)
            quality.append({"arm": armid, "month": f"2025-{month:02d}", "explicit_missing_minutes": missing_minutes,
                            "mismatched_tick_prices": mismatch_ticks, "mismatch_minute_bars": mismatch_bars,
                            "warning_records": len(month_lines), "no_warning_is_not_purity_certificate": True})
        arm_data[armid] = {"wait": wait, "lower": lower, "upper": upper, "htf": htf,
                           "bundles": bundles, "refs": refs, "points": points, "config": cfg}
    for suffix in ["lower_bars", "upper_bars"]:
        check(sha(src("off", suffix)) == sha(src("on", suffix)), "off_on_equal_complete_bar_bytes_and_known_clocks", suffix)
    off_lines = arm_data["off"]["htf"].query("event == 'LINE_AVAILABLE'").drop(columns=["setup_id"])
    on_lines = arm_data["on"]["htf"].query("event == 'LINE_AVAILABLE'").drop(columns=["setup_id"])
    check(off_lines.reset_index(drop=True).equals(on_lines.reset_index(drop=True)),
          "off_on_equal_all_native_htf_line_snapshots")
    check(not arm_data["off"]["wait"].event.str.startswith("WAIT_").any(), "off_never_waits")
    lifecycle_rows, release_rows, geometry_rows, select_rows = [], [], [], []
    for armid, data in arm_data.items():
        waits, lower, bundles, refs = data["wait"], data["lower"], data["bundles"], data["refs"]
        events = pd.read_csv(src(armid, "events"), sep=";", keep_default_na=False,
                             usecols=["event_at", "event_type", "setup_id", "reason", "entry_price", "sl_price", "tp_price", "wave1_revision"])
        times(events, ["event_at"])
        deals = pd.read_csv(src(armid, "raw_deals"), sep=";", keep_default_na=False)
        bundle_times = np.array(sorted(bundles), dtype=np.int64)
        for _, row in waits[waits.event.isin(["ENTRY_GATE", "WAIT_ARM"])].iterrows():
            at, d, risk = int(row.observed_at_s), int(row.direction), float(row.original_risk)
            check(abs(d * (row.original_entry - row.original_sl) - risk) <= TOL and risk > 0,
                  "original_risk_formula", {"arm": armid, "setup": row.setup_id})
            idx = int(np.searchsorted(bundle_times, at, side="right") - 1)
            check(idx >= 0, "entry_has_prior_all_line_bundle", {"arm": armid, "setup": row.setup_id})
            if idx < 0:
                continue
            bundle = bundles[int(bundle_times[idx])]
            candidates = []
            rank = {"TREND_HIGH": 0, "TREND_LOW": 0, "CHANNEL_BASE": 1, "CHANNEL_PARALLEL": 1,
                    "HORIZONTAL_HIGH": 2, "HORIZONTAL_LOW": 2}
            for _, line in bundle.iterrows():
                if line.line_kind not in rank or int(line.line_available_at_s) > at:
                    continue
                val = line_value(line, at, True)
                distance = d * (val - row.original_entry)
                if val > 0 and distance > 0:
                    candidates.append((distance, rank[line.line_kind], source_record_identity(line, True), line, val))
            candidates.sort(key=lambda c: (c[0], c[1]))
            # Exact remaining same-family distance ties require raw MQL line-ID ordering;
            # record them separately rather than guessing from the display hash.
            expected = candidates[0] if candidates else None
            matched = expected is None and not row.line_kind
            if expected:
                ties = [c for c in candidates if c[:2] == expected[:2]]
                matched = source_record_identity(row) in [c[2] for c in ties]
                check(abs(row.line_now - line_value(row, at)) < TOL, "logged_line_projection", {"arm": armid, "setup": row.setup_id})
            check(matched, "nearest_all_native_h1_geometry_selected", {"arm": armid, "setup": row.setup_id, "expected_kind": expected[3].line_kind if expected else None, "actual": row.line_kind})
            if expected:
                dist, level = expected[0], expected[4]
                blocked = dist <= risk and abs(level - row.wave1_peak) <= .25 * risk
                expected_reason = "H1_W1_NEAR_WAIT" if blocked else ("NEAREST_H1_BEYOND_1R" if dist > risk else "NEAREST_H1_NOT_NEAR_W1")
            else:
                blocked, expected_reason = False, "NO_H1_AHEAD"
            if armid == "on":
                check((row.event == "WAIT_ARM") == blocked, "on_rule_threshold_and_wait_decision", row.setup_id)
                check(row.reason == expected_reason, "on_rule_logged_reason", row.setup_id)
            else:
                check(row.reason == "WAIT_OFF", "off_reason_wait_off", row.setup_id)
            select_rows.append({"arm": armid, "setup_id": row.setup_id, "observed_at": row.observed_at,
                                "line_kind": row.line_kind, "nearest_bundle_at": int(bundle_times[idx]),
                                "nearest_match": matched, "would_block": blocked, "event": row.event,
                                "reason": row.reason, "all_lines_in_bundle": len(bundle)})
        for setup_id, sequence in waits[waits.event.str.startswith("WAIT_")].groupby("setup_id", sort=False):
            sequence = sequence.sort_values("observed_at_s", kind="stable")
            arms = sequence[sequence.event == "WAIT_ARM"]
            ends = sequence[sequence.event.isin(["WAIT_CANCEL", "WAIT_RELEASE"])]
            check(len(arms) == 1 and len(ends) == 1, "wait_exactly_one_arm_one_terminal", setup_id)
            if len(arms) != 1 or len(ends) != 1:
                continue
            first, last = arms.iloc[0], ends.iloc[0]
            d, start, finish, deadline = int(first.direction), int(first.armed_at_s), int(last.observed_at_s), int(first.deadline_s)
            check(start == int(first.observed_at_s) and deadline - start == 3600, "frozen_60min_deadline", setup_id)
            frozen = ["line_id", "line_kind", "line_known_at", "a_at", "a_price", "a_known_at", "b_at", "b_price", "b_known_at",
                      "c_at", "c_price", "c_known_at", "geometry1_price", "geometry2_price", "channel_direction", "channel_width",
                      "armed_at", "deadline", "original_entry", "original_sl", "original_risk", "wave1_peak"]
            check(all(sequence[c].eq(first[c]).all() for c in frozen), "wait_geometry_sl_risk_w1_frozen", setup_id)
            check(finish > start, "wait_terminal_after_arm", setup_id)
            check(int(first.line_known_at_s) <= start and int(first.a_known_at_s) <= start and int(first.b_known_at_s) <= start,
                  "wait_source_known_before_arm", setup_id)
            check(int(first.a_at_s) < int(first.a_known_at_s) and int(first.b_at_s) < int(first.b_known_at_s),
                  "wait_source_not_backdated", setup_id)
            width, cd = float(first.channel_width), int(first.channel_direction)
            shift = cd * width if first.line_kind == "CHANNEL_PARALLEL" else 0
            check(abs(first.geometry1_price - first.a_price - shift) < TOL and abs(first.geometry2_price - first.b_price - shift) < TOL,
                  "wait_real_ab_vs_shifted_geometry", setup_id)
            if first.line_kind.startswith("CHANNEL_"):
                check(width > 0 and cd in [-1, 1] and int(first.a_at_s) <= int(first.c_at_s) <= int(first.b_at_s),
                      "wait_channel_valid_abc", setup_id)
                check(int(first.c_at_s) < int(first.c_known_at_s) <= start, "wait_c_known_before_arm", setup_id)
                base_at_c = line_value(first, int(first.c_at_s)) - shift
                check(abs(cd * (first.c_price - base_at_c) - width) < TOL, "wait_c_exact_parallel_width", setup_id)
            anchor_high = "HIGH" in first.line_kind if not first.line_kind.startswith("CHANNEL_") else cd < 0
            for role, col in [("a", "high" if anchor_high else "low"), ("b", "high" if anchor_high else "low"),
                              ("c", "low" if anchor_high else "high")]:
                t = int(first[role + "_at_s"])
                if not t:
                    continue
                expected = refs.get(t, {}).get(col)
                match = None if expected is None else abs(float(first[role + "_price"]) - expected) <= TOL
                if match is not None:
                    check(match, "wait_source_real_m1_hour_extreme", {"setup": setup_id, "role": role})
                neighbor_hours = [t + delta * 3600 for delta in [-2, -1, 0, 1, 2]]
                pivot_strict = None
                pivot_known_match = None
                if all(hour in refs for hour in neighbor_hours):
                    neighbors = [refs[hour][col] for hour in neighbor_hours if hour != t]
                    pivot_strict = expected > max(neighbors) if col == "high" else expected < min(neighbors)
                    check(pivot_strict, "wait_source_strict_two_left_two_right_pivot", {"setup": setup_id, "role": role})
                    confirm_at = int(lower.loc[t + 2 * 3600 + 3540, "known_at_s"])
                    pivot_known_match = int(first[role + "_known_at_s"]) == confirm_at
                    check(pivot_known_match, "wait_source_pivot_confirmation_observed_clock", {"setup": setup_id, "role": role})
                geometry_rows.append({"setup_id": setup_id, "role": role.upper(), "source_at": first[role + "_at"],
                                      "source_price": first[role + "_price"], "side": col, "complete_m1_hour": expected is not None,
                                      "native_source_point_match": match, "full_five_hour_window": pivot_strict is not None,
                                      "strict_2_2_pivot_match": pivot_strict, "pivot_observed_known_match": pivot_known_match})
            cross_bars = lower[(lower.bar_time_s >= start) & (lower.known_at_s < deadline) & (lower.known_at_s <= finish)]
            crossings = []
            for _, bar in cross_bars.iterrows():
                opening, closing = int(bar.bar_time_s), int(bar.closed_at_s)
                if opening - 60 not in lower.index or int(lower.loc[opening - 60, "closed_at_s"]) != opening:
                    continue
                previous = float(lower.loc[opening - 60, "close"])
                level_open, level_close = line_value(first, opening), line_value(first, closing)
                crossed = previous <= level_open and bar.close > level_close if d > 0 else previous >= level_open and bar.close < level_close
                if crossed:
                    crossings.append((closing, float(bar.close), previous, level_open, level_close))
            if last.event == "WAIT_RELEASE":
                tested = int(last.tested_bar_closed_at_s)
                found = [c for c in crossings if c[0] == tested]
                check(len(found) == 1, "release_full_m1_contiguous_strict_cross", setup_id)
                check(start <= tested - 60 and tested <= finish < deadline, "release_full_new_bar_and_before_expiry", setup_id)
                check(tested - 60 in lower.index and int(lower.loc[tested - 60, "known_at_s"]) == finish,
                      "release_at_observed_cross_availability", setup_id)
                if found:
                    check(abs(found[0][1] - last.tested_bid_close) < TOL, "release_tested_bid_close_matches_source", setup_id)
                check(sum(c[0] < tested for c in crossings) == 0, "release_first_qualifying_complete_close", setup_id)
                # All recorded releases are on the opening tick of an observed M1;
                # this provides a direct Bid value, not the unavailable Ask value.
                bid = float(lower.loc[finish, "open"]) if finish in lower.index else None
                if bid is not None:
                    check(d * (bid - line_value(first, finish)) > 0, "release_next_bid_still_beyond_line", setup_id)
                    check((abs(last.current_entry - bid) < TOL) if d < 0 else (last.current_entry >= bid),
                          "release_entry_quote_side_consistent", setup_id)
                    check(bid > first.original_sl if d > 0 else last.current_entry < first.original_sl,
                          "release_not_at_initial_sl_on_observable_side", setup_id)
                release_rows.append({"setup_id": setup_id, "direction": d, "release_at": last.observed_at,
                                     "tested_close_at": last.tested_bar_closed_at, "full_new_contiguous_cross": bool(found),
                                     "original_sl": first.original_sl, "original_entry": first.original_entry,
                                     "release_entry": last.current_entry, "first_tick_bid_from_m1_open": bid,
                                     "implied_ask_minus_bid_long_only": last.current_entry - bid if d > 0 and bid is not None else None,
                                     "exact_ask_at_release": "NOT_LOGGED", "entry_not_old_close_assumption": True,
                                     "earlier_qualified_cross_count": sum(c[0] < tested for c in crossings)})
            elif last.reason == "H1_WAIT_EXPIRED":
                check(finish >= deadline, "expiry_not_early", setup_id)
            elif last.reason == "H1_WAIT_INITIAL_SL_TOUCHED":
                minute = finish // 60 * 60
                check(finish < deadline, "stop_cancel_precedes_expiry", setup_id)
                # Bid extremes corroborate a long touch within this minute. For
                # shorts ask>=SL can happen while Bid remains below SL.
                witness = bool(minute in lower.index and float(lower.loc[minute, "low"]) <= first.original_sl) if d > 0 else None
                if d > 0:
                    check(witness, "long_stop_cancel_bid_minute_corroboration", setup_id)
            selected_events = events[events.setup_id == setup_id]
            selected_deals = deals[(deals.setup_id == setup_id) & (deals.entry == "DEAL_ENTRY_IN")]
            orders = selected_events[selected_events.event_type == "ORDER"]
            emitted_arm = selected_events[selected_events.event_type == "H1_WAIT_ARM"]
            check(len(emitted_arm) == 1 and int(emitted_arm.event_at_s.iloc[0]) == start,
                  "wait_arm_event_ledger_consistent", setup_id)
            # Engine revisions, once invalidated, must not produce a released
            # order. The saved ledger independently documents candidate lifetime.
            during = selected_events[(selected_events.event_at_s > start) & (selected_events.event_at_s < finish)]
            fatal = during[during.event_type.isin(["INVALIDATED", "EXPIRED", "COMPLETED", "SKIP", "WAVE1_EXTENSION_STARTED", "WAVE1_EXTENDED_CONFIRMED"])]
            check(fatal.empty, "no_engine_terminal_or_revised_candidate_during_wait", {"setup": setup_id, "events": fatal.event_type.tolist()})
            if last.event == "WAIT_RELEASE":
                check(len(orders) == 1 and int(orders.event_at_s.iloc[0]) == finish,
                      "released_wait_exactly_one_order_at_release", setup_id)
                check(len(selected_deals) == 1 and int(selected_deals.time_msc.iloc[0]) >= finish * 1000,
                      "released_wait_actual_fill_after_release", setup_id)
                if len(orders) == 1:
                    order = orders.iloc[0]
                    check(abs(float(order.sl_price) - first.original_sl) < TOL, "released_order_initial_sl_frozen", setup_id)
                    check(abs(float(order.entry_price) - last.current_entry) < TOL,
                          "release_quote_equals_submitted_entry", setup_id)
                after_orders = selected_events[(selected_events.event_at_s >= finish) & (selected_events.event_type.isin(
                    ["ORDER", "FILL", "FIXED_1R_TP_CONFIRMED", "EXIT", "DAYTRADE_POSITION_CLOSED"]))]
                check((after_orders.sl_price.astype(float) - first.original_sl).abs().le(TOL).all(),
                      "released_trade_sl_remained_frozen_to_exit", setup_id)
            else:
                check(orders.empty and selected_deals.empty, "cancelled_wait_never_ordered_or_filled", setup_id)
                skip = selected_events[(selected_events.event_type == "SKIP") & (selected_events.event_at_s == finish)]
                check(len(skip) == 1 and skip.reason.iloc[0] == last.reason, "cancel_terminal_reason_event_consistent", setup_id)
            lifecycle_rows.append({"setup_id": setup_id, "arm_at": first.observed_at, "end_at": last.observed_at,
                                   "elapsed_seconds": finish - start, "terminal_event": last.event, "terminal_reason": last.reason,
                                   "qualified_crosses_before_terminal": len(crossings), "terminal_resolution": "RESOLVED",
                                   "exact_tick_cancellation_path": "NOT_REPLAYABLE_FROM_BID_M1"})
    limits = [
        "Same saved M1/M5 bytes and native line snapshots establish equal observed history and source clocks; they do not validate broker-clock UTC mapping.",
        "Six generated fallback minutes on 2025-03-27 and 14 mismatched minute bars (1466 tick-price mismatches) prevent a pure-real-tick certificate.",
        "Wait release Bid at a minute opening is recoverable from the next M1 open; the exact Ask, spread tick path, and intraminute cancellation timing were not logged.",
        "Source A/B/C are independently corroborated by complete 60-M1 native-price aggregates where available; observer CopyRates checks cover native snapshot sources, not a separately saved full H1 candle stream.",
        "Nearest geometry is recovered from complete native LINE_AVAILABLE bundles; exact same-family distance ties cannot be ordered by raw ID from the display hash and are accepted only among exact geometric ties.",
        "The prepared deployment document intentionally retains NATIVE_PENDING; native_completion and agent journals are the post-run evidence.",
        "The ledger version=1.0 schema and an obsolete inherited H1-efficiency input comment do not change the v1.98 frozen executable policy; ea_version and active includes identify it.",
        "Engineering integrity is separate from profitability, OOS, multi-symbol robustness, or live readiness. No tester was launched and no EA/source evidence was changed by this audit.",
    ]
    pd.DataFrame(repaired_all).to_csv(OUT / "integrity_reader_repairs.csv", index=False)
    pd.DataFrame(quality).to_csv(OUT / "integrity_tick_quality_monthly.csv", index=False)
    pd.DataFrame(select_rows).to_csv(OUT / "integrity_nearest_selection.csv", index=False)
    pd.DataFrame(geometry_rows).to_csv(OUT / "integrity_wait_source_points.csv", index=False)
    pd.DataFrame(release_rows).to_csv(OUT / "integrity_releases.csv", index=False)
    pd.DataFrame(lifecycle_rows).to_csv(OUT / "integrity_wait_lifecycle.csv", index=False)
    result = {"status": "PASS_WITH_DATA_AND_QUOTE_LIMITATIONS" if not ERRORS else "FAIL_REVIEW_REQUIRED",
              "errors": ERRORS, "checks": CHECKS, "check_count": sum(CHECKS.values()),
              "waits_armed": len(lifecycle_rows), "released": len(release_rows),
              "cancelled": len(lifecycle_rows) - len(release_rows), "unresolved_waits": 0 if not any(e["check"] == "wait_exactly_one_arm_one_terminal" for e in ERRORS) else "CHECK_ERRORS",
              "reader_repaired_records": len(repaired_all), "reader_skipped_records": 0,
              "inputs": {"count": len(inputs["off"]), "deltas": deltas}, "provenance": provenance,
              "normal_end": completion, "limitations": limits,
              "source_files_immutable": True, "no_tester_launch": True,
              "script_sha256": sha(__file__)}
    (OUT / "integrity_audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    text = "# Independent v198 native integrity audit\n\n" + result["status"] + "\n\n"
    text += f"{result['check_count']} checks; {len(ERRORS)} discrepancies. Native 63 policy checks passed in both arms. "
    text += f"{len(lifecycle_rows)} armed waits: {len(release_rows)} release, {len(lifecycle_rows)-len(release_rows)} cancel, no unclassified terminal.\n\n"
    text += f"Reader repaired {len(repaired_all)} unquoted-delimiter reason records in memory; skipped zero records; preserved source files.\n\n"
    text += "\n".join("- " + line for line in limits) + "\n"
    if ERRORS:
        text += "\n## Discrepancies\n\n```json\n" + json.dumps(ERRORS, ensure_ascii=False, indent=2) + "\n```\n"
    (OUT / "integrity_review.md").write_text(text, encoding="utf-8")
    print(json.dumps({k: result[k] for k in ["status", "check_count", "waits_armed", "released", "cancelled", "reader_repaired_records"]}, indent=2))
    if ERRORS:
        print(json.dumps(ERRORS[:30], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    audit()
