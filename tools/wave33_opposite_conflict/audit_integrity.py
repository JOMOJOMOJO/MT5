"""Independent read-only audit of the fixed v2.00 annual conflict comparison.

No MT5 connection, tester process, source repair, strategy edits or retuning.
Raw event CSV row ordinal is retained; timestamps alone do not define order.
"""
from __future__ import annotations

import collections
import csv
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / "reports/backtest/runs/wave33_opposite_conflict_2025/20261031_035821_UTC_83f4aca4"
OLD = ROOT / "reports/backtest/runs/wave33_h1_breakout_wait_2025/20261029_050414_UTC_c2978fbf"
OUT = BATCH / "analysis"
ERRORS: list[dict] = []
CHECKS: collections.Counter = collections.Counter()


def lp(path):
    path = Path(path).absolute()
    return Path("\\\\?\\" + str(path)) if os.name == "nt" and not str(path).startswith("\\\\?\\") else path


def sha(path):
    h = hashlib.sha256()
    with lp(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def check(value, name, detail=None):
    CHECKS[name] += 1
    if not value:
        ERRORS.append({"check": name, "detail": detail})


def src(arm, suffix, batch=BATCH):
    paths = list((batch / arm / "source").glob("*" + suffix))
    assert len(paths) == 1, (arm, suffix, paths)
    return paths[0]


def config(arm, batch=BATCH):
    # Config writes free-text semicolons without quoting. Keep the entire tail.
    with src(arm, "_config.csv", batch).open(encoding="utf-8-sig", newline="") as f:
        return {row[0]: ";".join(row[1:]) for row in csv.reader(f, delimiter=";")}


def peak_key(row):
    return tuple(row[k] for k in ["setup_id", "wave1_revision", "wave1_peak_time", "wave1_peak_price", "wave1_peak_known_at"])


def audit_events(arm):
    counts = collections.Counter()
    orders = collections.defaultdict(list)
    fills = collections.defaultdict(list)
    terminals = {}
    confirmations = set()
    conflicts, invalidates, blocked = [], [], []
    prior = {}
    last_time = ""
    field_count = None
    with src(arm, "_events.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        field_count = len(reader.fieldnames)
        for ordinal, row in enumerate(reader, 2):
            event, sid, at = row["event_type"], row["setup_id"], row["event_at"]
            counts[event] += 1
            check(None not in row, "event_csv_field_count", [arm, ordinal])
            check(at >= last_time, "raw_event_clock_nondecreasing", [arm, ordinal, last_time, at])
            last_time = at
            if event in ("WAVE1_PEAK_CONFIRMED", "WAVE1_EXTENDED_CONFIRMED"):
                confirmations.add(peak_key(row))
            if event == "ORDER":
                orders[sid].append(ordinal)
            if event == "FILL":
                fills[sid].append(ordinal)
            if event == "OPPOSITE_W1_CONFLICT":
                row = dict(row, raw_ordinal=ordinal)
                before = prior.get(sid, {})
                row["prior_event_type"] = before.get("event_type", "")
                row["prior_raw_ordinal"] = before.get("raw_ordinal", 0)
                check(arm == "on", "conflict_only_enabled_arm", ordinal)
                check(row["wave1_peak_fixed"] == "1" and row["wave1_extension_pending"] == "0", "both_endpoints_fixed_not_extension_pending", [sid, ordinal])
                check(row["order_sent_at"] == row["fill_at"] == "", "conflict_snapshot_unordered_unfilled", [sid, ordinal])
                check(not orders[sid] and not fills[sid], "no_prior_order_attempt_or_fill", [sid, ordinal])
                check(sid not in terminals, "no_prior_engine_terminal_event", [sid, terminals.get(sid), ordinal])
                check(peak_key(row) in confirmations, "peak_confirmation_already_published_in_raw_prefix", [sid, ordinal])
                check(row["entry_status"] == "INVALIDATED" and row["skip_reason"] == "OPPOSITE_CONFIRMED_W1_CONFLICT", "canonical_conflict_status", [sid, ordinal])
                check(row["connected_opposite_cancelled"] == "0", "no_fabricated_connected_endpoint_metadata", [sid, ordinal])
                for name in ["candidate_detected_at", "upper_break_confirmed_at", "wave1_start_known_at", "wave1_peak_known_at"]:
                    check(bool(row[name]) and row[name] <= at, "conflict_asof_" + name, [sid, ordinal, row[name], at])
                check(row["wave1_start_time"] < row["wave1_peak_time"] <= row["wave1_peak_known_at"], "source_endpoint_time_order", [sid, ordinal])
                direction = 1 if row["direction"] == "LONG" else -1
                check(direction * (float(row["wave1_peak_price"]) - float(row["wave1_start_price"])) > 0, "positive_directional_wave1_span", [sid, ordinal])
                conflicts.append(row)
            if event == "INVALIDATE" and row["reason"] == "OPPOSITE_CONFIRMED_W1_CONFLICT":
                invalidates.append(dict(row, raw_ordinal=ordinal))
            if event == "SIGNAL_CONFLICT_BLOCKED":
                blocked.append(dict(row, raw_ordinal=ordinal))
            if sid:
                prior[sid] = dict(row, raw_ordinal=ordinal)
                if event in ("INVALIDATE", "COMPLETED"):
                    terminals[sid] = ordinal

    groups = collections.defaultdict(list)
    for row in conflicts:
        match = re.fullmatch(r"phase=AFTER_BOTH_LOWER_UPDATES_BEFORE_ORDER \| long=(.+) \| short=(.+)", row["reason"])
        check(bool(match), "explicit_phase_and_counterpart_ids", row["raw_ordinal"])
        if match:
            groups[(row["event_at"], match[1], match[2])].append(row)
    inv = {(r["event_at"], r["setup_id"]): r for r in invalidates}
    pair_details = []
    for (at, long_id, short_id), group in groups.items():
        check(len(group) == 2, "exactly_two_snapshots_per_conflict", [at, long_id, short_id])
        if len(group) != 2:
            continue
        a, b = sorted(group, key=lambda x: x["raw_ordinal"])
        check(a["setup_id"] == long_id and b["setup_id"] == short_id, "long_short_snapshot_order", at)
        check(a["direction"] == "LONG" and b["direction"] == "SHORT", "opposite_directions", at)
        for name in ["symbol", "upper_tf", "lower_tf"]:
            check(a[name] == b[name], "same_" + name, at)
        check(b["raw_ordinal"] == a["raw_ordinal"] + 1, "pair_snapshots_consecutive", at)
        for offset, row in [(2, a), (3, b)]:
            invalid = inv.get((at, row["setup_id"]))
            check(bool(invalid) and invalid["raw_ordinal"] == a["raw_ordinal"] + offset, "pair_invalidation_after_both_snapshots", [at, row["setup_id"]])
            check(not orders[row["setup_id"]] and not fills[row["setup_id"]], "cancelled_id_never_ordered_or_filled_in_full_run", row["setup_id"])
        pair_details.append({"known_at": at, "long_setup_id": long_id, "short_setup_id": short_id,
                             "first_raw_ordinal": a["raw_ordinal"], "last_raw_ordinal": a["raw_ordinal"] + 3})
    check(len(invalidates) == len(conflicts), "one_invalidation_per_cancelled_snapshot", arm)
    check(len({r["setup_id"] for r in conflicts}) == len(conflicts), "cancelled_setup_ids_unique", arm)
    for row in blocked:
        check(not orders[row["setup_id"]] and not fills[row["setup_id"]], "blocked_signal_never_ordered_or_filled", row["setup_id"])

    bars = {}
    lower_known = set()
    for suffix, tf in [("_upper_bars.csv", "PERIOD_M5"), ("_lower_bars.csv", "PERIOD_M1")]:
        path = src(arm, suffix)
        n, first, last = 0, None, None
        previous = ""
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f, delimiter=";"):
                n += 1
                first = first or row["bar_time"]
                last = row["bar_time"]
                check(row["bar_time"] > previous, "strictly_chronological_unique_bar_" + tf, [arm, n])
                check(row["tf"] == tf and row["closed_at"] <= row["known_at"], "closed_native_bar_available_" + tf, [arm, n])
                previous = row["bar_time"]
                if tf == "PERIOD_M1":
                    lower_known.add(row["known_at"])
        bars[tf] = {"rows": n, "first": first, "last": last, "sha256": sha(path)}
    for pair in pair_details:
        check(pair["known_at"] in lower_known, "conflict_at_accepted_lower_bar_known_time", pair["known_at"])
    return {"raw_events": sum(counts.values()), "event_columns": field_count, "event_counts": dict(counts),
            "conflict_pairs": len(groups), "conflict_setups": len(conflicts), "blocked_signals": len(blocked),
            "pairs": pair_details, "bars": bars}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    state = json.loads((BATCH / "status.json").read_text(encoding="utf-8-sig"))
    check(state["status"] == "RESULTS_COLLECTED", "both_results_collected")
    deploy = json.loads((BATCH / "deployment.json").read_text(encoding="utf-8-sig"))
    check(sha(BATCH / "deployment.json") == state["deployment_sha256"], "deployment_manifest_frozen")
    for path, expected in deploy["files_sha256"].items():
        check(sha(BATCH / "frozen" / path) == expected, "frozen_artifact_hash", path)
    manifest = json.loads((BATCH / "result_manifest.json").read_text(encoding="utf-8-sig"))
    for row in manifest:
        check(sha(row["file"]) == row["sha256"], "collected_result_hash", row["file"])
        if row["kind"] == "original":
            check(row["source_sha256"] == row["sha256"], "original_source_copy_byte_identical", row["file"])
    arms = {a["id"]: a for a in state["arms"]}
    off, on = arms["off"]["inputs"], arms["on"]["inputs"]
    delta = sorted(k for k in off if k != "InpRunTag" and off[k] != on[k])
    check(len(off) == len(on) == 78 and set(off) == set(on), "complete_equal_78_input_schema")
    check(delta == ["InpSkipBothConfirmedOpposite"], "only_one_policy_input_differs", delta)
    check(off["InpSkipBothConfirmedOpposite"] == "false" and on["InpSkipBothConfirmedOpposite"] == "true", "correct_off_on_policy")
    check(arms["off"]["cache_sha256"] == arms["on"]["cache_sha256"], "prepared_native_history_cache_equal")
    check(arms["off"]["symbols_sha256"] == arms["on"]["symbols_sha256"], "prepared_current_full_symbol_tree_equal")
    fixed = ["InpScaleOut", "InpStepSL", "InpExtendTPToWave1", "InpExitOnOppositeWave1", "InpCloseBeforeWeekend", "InpH1BreakoutWait"]
    check(all(off[k] == on[k] == "false" for k in fixed), "full_position_fixed_exit_policy")
    cfg = {arm: config(arm) for arm in ("off", "on")}
    old_cfg = config("off", OLD)
    contract_keys = ["point", "tick_size", "volume_min", "volume_step", "contract_size", "symbol_calc_mode", "symbol_currency_profit", "account_currency", "stops_level", "freeze_level", "terminal_build"]
    contract = {}
    for name in contract_keys:
        values = {"off": cfg["off"].get(name), "on": cfg["on"].get(name), "old_off": old_cfg.get(name)}
        check(len(set(values.values())) == 1 and values["off"] is not None, "initial_contract_or_build_parity_" + name, values)
        contract[name] = values
    markers = ["OPPOSITE_CONFLICT_TEST_SUMMARY", "H1_WAIT_TEST_SUMMARY", "HTF_HUMAN_TEST_RESULT", "HTF_CHANNEL_SELECTION_TEST_RESULT", "HTF_SNAPSHOT_TIMING_TEST_RESULT", "HTF_BREAKOUT_TEST_SUMMARY", "HTF_CORE_TEST_RESULT"]
    journals = {}
    for arm in ("off", "on"):
        text = (BATCH / arm / "source/agent_journal.log").read_text(encoding="utf-8-sig")
        check("Test passed in" in text and "2025.12.31" in text, "native_completed_full_year", arm)
        check(bool(re.search(r"2025\.01\.01\s+00:00.*2026\.01\.01\s+00:00", text)), "requested_annual_window_in_journal", arm)
        summaries = {}
        for marker in markers:
            results = re.findall(marker + r" checks=(\d+) failures=(\d+)", text)
            check(bool(results) and all(int(n) > 0 and int(f) == 0 for n, f in results), "native_selftest_" + marker, [arm, results])
            summaries[marker] = results
        check(("76", "0") in summaries["OPPOSITE_CONFLICT_TEST_SUMMARY"], "native_conflict_exact_76_checks", arm)
        quality = [line for line in text.splitlines() if re.search(r"(?i)(no real ticks|real ticks absent|generat.{0,25}ticks?|mismatch|unmatched|ticks?\s*,|ticks?\s+generated)", line)]
        journals[arm] = {"selftests": summaries, "quality_and_tick_lines": quality}
    results = {arm: audit_events(arm) for arm in ("off", "on")}
    for tf in ("PERIOD_M1", "PERIOD_M5"):
        check(results["off"]["bars"][tf] == results["on"]["bars"][tf], "equal_observed_native_bar_stream_" + tf)
        check(results["off"]["bars"][tf]["sha256"] == sha(src("off", "_lower_bars.csv" if tf == "PERIOD_M1" else "_upper_bars.csv", OLD)), "old_off_observed_bar_stream_equal_" + tf)
    result = {
        "status": "PASS_WITH_DATA_LIMITATIONS" if not ERRORS else "FAIL",
        "check_evaluations": sum(CHECKS.values()), "check_families": dict(CHECKS), "errors": ERRORS,
        "artifact_hashes_checked": len(deploy["files_sha256"]), "result_hashes_checked": len(manifest),
        "input_delta": delta, "native_contract_or_build": contract, "arms": results, "journals": journals,
        "limitations": [
            "Raw ledger omits private active/position_open/ever-submitted booleans. Pair preconditions are corroborated by frozen conditional code, prior lifecycle events and absence of any ORDER/FILL, not direct pre-mutation snapshots of every private flag.",
            "Conflict snapshots are post-mutation; no order cancellation of an already-submitted order was observed.",
            "No SIGNAL_CONFLICT_BLOCKED events in this annual sample means the staged same-Feed SIGNAL suppression branch is not natively exercised here.",
            "Model4 requested; generated/mismatched ticks in native journal prevent pure-real-tick certification.",
            "Old pre-launch full symbols directory digest cannot be re-established after selection cache mutation; initial recorded contract fields match, not all possible broker properties.",
            "2025 was previously examined; this audit does not establish OOS expectancy, chart visual correctness or live readiness.",
        ],
    }
    (OUT / "integrity_audit.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    lines = ["# v2.00 年間OFF/ON 独立整合性監査", "", f"判定：**{result['status']}**。{result['check_evaluations']:,}判定、{len(ERRORS)}エラー。EAやテスターの起動、元証跡の修正は行っていない。", "",
             f"凍結物{len(deploy['files_sha256'])}件と収集物{len(manifest)}件を再ハッシュ。78入力の差はInpSkipBothConfirmedOppositeのみ。M1/M5の観測CSVは両アームと旧OFFでbyte一致。初期契約/ビルド11項目も一致。", "",
             f"新自己テストは両アーム76/0をnative確認。ONの競合は{results['on']['conflict_pairs']}組、{results['on']['conflict_setups']}候補。両側の終点確定済み、延長追跡なし、known時刻、既存の発注/約定/終了なし、双方snapshot後の双方INVALIDATE、全期間で取消IDの発注なしをraw行順で照合。", "",
             "private active等の事前値は台帳にないため、完全な直接観測とは呼ばない。同じFeedで生成済みSIGNALを遮断する分岐はこの年間では発生0件。生成/不整合tickの限定はnative journalに残る。", "", "詳細は[integrity_audit.json](integrity_audit.json)。収益性・採用判断は別の取引帰属/会計分析を参照する。"]
    if ERRORS:
        lines += ["", "エラー:", "```json", json.dumps(ERRORS, ensure_ascii=False, indent=2), "```"]
    (OUT / "integrity_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "checks": result["check_evaluations"], "errors": ERRORS, "conflict_pairs": results["on"]["conflict_pairs"]}))
    return int(bool(ERRORS))


if __name__ == "__main__":
    raise SystemExit(main())
