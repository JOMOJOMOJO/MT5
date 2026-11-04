"""Offline v1.96 audit; writes only QA/source_audit.json, never launches MT5.

Source checks, CSV parsing, provenance hashes and compiler logs are separate
from native MQL execution, visual correctness, execution parity and edge.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path

from verify_htf_observer_source import arguments

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "reports/qa/w33_htf_wave2_snapshot_20261028"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8-sig")


def segment(source: str, start: str, end: str) -> str:
    begin = source.index(start)
    return source[begin:source.index(end, begin)]


def compile_evidence(log_name: str, binary_name: str, sources: list[str]) -> dict:
    log_path, binary = QA / "compile" / log_name, ROOT / binary_name
    if not log_path.exists():
        return {"pass": None, "status": "PENDING", "log": str(log_path.relative_to(ROOT)),
                "native_execution": False}
    text = log_path.read_text(encoding="utf-16")
    result = next((line for line in text.splitlines() if line.startswith("Result:")), "")
    newest = max((ROOT / p).stat().st_mtime_ns for p in sources)
    fresh = binary.exists() and binary.stat().st_mtime_ns >= newest and log_path.stat().st_mtime_ns >= newest
    return {"pass": "Result: 0 errors, 0 warnings" in result and fresh,
            "status": "COMPILED_ONLY", "result": result,
            "log": str(log_path.relative_to(ROOT)), "binary": binary_name,
            "binary_sha256": sha(binary) if binary.exists() else "",
            "fresh_for_audited_sources": fresh, "native_execution": False}


def main() -> None:
    checks = {}
    baseline_path = "mql/Experts/Wave33HTFWaveSnapshotVerifier.mq5"
    target_path = "mql/Experts/Wave33HTFWave2SnapshotVerifier.mq5"
    observer_path = "mql/Include/Wave33Visual/HTFWave2SnapshotObserver.mqh"
    view_path = "mql/Include/Wave33Visual/HTFWave2SnapshotDisplay.mqh"
    timing_path = "mql/Include/Wave33Visual/HTFSnapshotTiming.mqh"
    tests_path = "mql/Include/Wave33Visual/HTFSnapshotTimingTests.mqh"
    old, new = read(baseline_path), read(target_path)
    observer, view, timing, tests = (read(p) for p in [observer_path, view_path, timing_path, tests_path])

    protected = json.loads((QA / "protected_before.json").read_text(encoding="utf-8-sig"))
    changed = [p for p, digest in protected.items() if not (ROOT / p).exists() or sha(ROOT / p) != digest]
    checks["protected_old_sources_and_binaries"] = {"pass": not changed, "count": len(protected), "changed": changed}
    for name, start, end in [
        ("plan", "bool Plan(", "bool PositionBusy("),
        ("handle_signal", "void HandleSignal(", "void Drain("),
        ("closed_bar_feed", "void FeedClosed(", "void Panel("),
        ("opposite_exits", "void ManageOppositeExits(", "void Screenshot("),
    ]:
        before, after = segment(old, start, end), segment(new, start, end)
        checks[f"trade_{name}_fully_identical"] = {
            "pass": before == after, "baseline_sha256": hashlib.sha256(before.encode("utf-8")).hexdigest(),
            "target_sha256": hashlib.sha256(after.encode("utf-8")).hexdigest(),
            "scope": "whole source section including whitespace; not native trade-parity replay"}

    checks["capture_mode_default_w2_value_1"] = {"pass":
        "W33_HTF_W2_REVERSAL_CONFIRMED=1" in timing and
        "input W33HTFSnapshotMoment InpHTFCaptureMoment=W33_HTF_W2_REVERSAL_CONFIRMED;" in new and
        'value+="|WAVE_SNAPSHOT_MOMENT_V2|"+(string)InpHTFCaptureMoment;' in new}
    causal_guards = [
        'event.event_type!="SIGNAL"', "event.setup.signal_emitted", "event.setup.signal_known_at>0",
        "event.setup.signal_known_at<=event.at", "event.setup.wave2_extreme_time>0",
        "event.setup.wave2_extreme_time<=event.at", "event.setup.wave2_extreme_known_at>0",
        "event.setup.wave2_extreme_known_at<=event.at", "event.setup.wave1_peak_known_at>event.at",
    ]
    checks["signal_causal_helper_wired"] = {"pass":
        all(token in timing for token in causal_guards) and
        "bool capture=W33HTFShouldCapture(m_capture_moment,event);" in observer and
        "W33Setup setup=event.setup;datetime at=event.at;" in observer and
        "g_htf.WaveEvent(e);g_display.Event(e)" in new and
        "InpHTFVerifySourcePoints,InpHTFCaptureMoment))" in new,
        "scope": "source wiring and availability guards, not executed MQL fixtures"}
    publish = segment(new, "void HandleSignal(", "void Drain(")
    checks["capture_before_entry_exclusions_and_order_switch"] = {"pass":
        publish.index("signal.setup=s;Publish(signal);") < publish.index("if(chopRejected)") and
        publish.index("signal.setup=s;Publish(signal);") < publish.index("if(!InpEnableTesterOrders)") and
        "entry_status" not in timing and "entry_price" not in timing and "risk_points" not in timing,
        "scope": "risk-rejected/diagnostic SIGNAL remains observable; no order eligibility gate added"}
    checks["frozen_geometry_prospective_breaks"] = {"pass":
        "m_frozen[n].line=line" in observer and "m_frozen[n].captured_at=at" in observer and
        "frozen.captured_at<=bar.time" in observer and "bar.closed_at<=frozen.expires" in observer and
        "m_snapshot_lanes[lane].revision==frozen.revision" in observer and
        'event.event_type=="WAVE1_EXTENSION_STARTED"' in observer and
        "line.known_at>at" in observer and
        observer.index("ObserveChartClose(now);") < observer.index("m_core[frame].Feed(bar)")}
    checks["static_display_own_namespace"] = {"pass":
        "ObjectMove(" not in view and "DrawFrame(" not in observer and
        'm_prefix="W33SRC_"+Hash(prefix)+"_";' in view and
        "m_group_at[i]==observed_at" in view and
        "input bool InpReadableLabels=false;" in new and "if(!InpShowInfoPanel)return;" in new and
        "source candle OPEN times" in view and "OBJPROP_RAY_LEFT,false" in view and
        "OBJPROP_RAY_RIGHT,false" in view,
        "scope": "static snapshot objects; fixed row spacing computed once at capture"}
    checks["source_audit_and_channel_attribution"] = {"pass":
        "CopyRates(_Symbol,line.tf,source_at,1,bar)" in observer and "bar[0].time==source_at" in observer and
        "MathAbs(actual-price)<=tolerance" in observer and "known_at<=at" in observer and
        "source_a-=line.channel_direction*line.channel_width" in view and
        "source_b-=line.channel_direction*line.channel_width" in view,
        "scope": "confirms source OHLC point existence/price; never establishes trading value"}
    checks["observer_and_display_no_order_decisions"] = {"pass": not re.search(
        r"\b(?:OrderSend|OrderSendAsync|OrderCheck|PositionClose|Plan|MarkOrderSubmitted|FinishUnordered)\s*\(",
        observer + view + timing)}

    calls = [arguments(observer, match.end()) for match in re.finditer(r"FileWrite\(", observer)]
    counts = {handle: [len(args)-1 for args in calls if args[0] == handle]
              for handle in ["m_file", "m_points_file"]}
    checks["csv_field_counts_29_15"] = {"pass": sorted(counts["m_file"]) == [29, 29] and
        sorted(counts["m_points_file"]) == [15, 15], "counts": counts}

    def cell(value: str) -> str:
        return '"'+value.replace('"', '""')+'"' if any(c in value for c in ';"\r\n') else value
    vectors = ["plain", "a;b", 'a"b', "a\r\nb", "", 'a;b"c\nd', "日本語・説明"]
    roundtrip = all(next(csv.reader(io.StringIO("guard;"+cell(v)+"\r\n", newline=""), delimiter=";")) ==
                    ["guard", v] for v in vectors)
    checks["csv_escape_offline_roundtrip"] = {"pass": roundtrip, "vectors": len(vectors),
        "scope": "Python mirror of escaping only; no native MQL execution"}

    inputs = set(re.findall(r"input\s+\w+\s+(Inp\w+)\s*=", new))
    for label, pattern in [("A", "0"), ("B", "1")]:
        path = ROOT / f"presets/wave33/Wave33HTFWave2Snapshot_v196_{label}_DIAGNOSTIC.set"
        values = dict(line.split("=", 1) for line in path.read_text(encoding="utf-8-sig").splitlines() if "=" in line)
        required = {"InpPattern": pattern, "InpHTFCaptureMoment": "1", "InpEnableTesterOrders": "false",
                    "InpReadableLabels": "false", "InpHTFSourceLinks": "true", "InpHTFVerifySourcePoints": "true",
                    "InpMagic": "3322261031"}
        checks[f"preset_{label}"] = {"pass": set(values) <= inputs and all(values.get(k) == v for k, v in required.items()),
                                     "unknown_inputs": sorted(set(values)-inputs), "required_values": required}

    manifest = json.loads((QA / "provenance/comparison_manifest.json").read_text(encoding="utf-8-sig"))
    records = manifest["artifacts"]
    bad = [r["file"] for r in records if not (QA / "provenance" / r["file"]).exists() or
           sha(QA / "provenance" / r["file"]) != r["sha256"]]
    checks["frozen_provenance_hashes"] = {"pass": bool(records) and not bad, "files": len(records), "changed": bad}
    with (QA / "provenance/v195_native_source_points.csv").open(encoding="utf-8-sig", newline="") as file:
        points = list(csv.DictReader(file))
    checks["existing_v195_native_source_points"] = {"pass": len(points) == 6 and
        all(r["time_match"] == "true" and r["price_match"] == "true" and r["status"] == "VERIFIED_NATIVE_BAR" for r in points),
        "rows": len(points), "scope": "prior v1.95 source-point existence only; no v1.96 runtime or trade-value claim"}
    fixture_count = len(re.findall(r"\bW33HTFTimingCheck\(", tests))-1
    checks["timing_fixtures_compiled_wiring_only"] = {"pass": fixture_count >= 20 and
        "W33HTFRunSnapshotTimingTests()!=0" in new and
        "MQLInfoInteger(MQL_TESTER) && W33HTFRunSnapshotTimingTests()" in new,
        "fixture_checks_in_source": fixture_count, "native_tests_executed": False}

    shared_sources = [observer_path, view_path, timing_path, tests_path,
                      "mql/Include/Wave33Visual/Types.mqh", "mql/Include/Wave33Visual/HTFStructureCore.mqh"]
    checks["compile_ea"] = compile_evidence("ea.log", "mql/Experts/Wave33HTFWave2SnapshotVerifier.ex5",
                                            [target_path]+shared_sources)
    checks["compile_timing_tests"] = compile_evidence("timing_tests.log", "mql/Scripts/tests/Wave33HTFSnapshotTimingTests.ex5",
        ["mql/Scripts/tests/Wave33HTFSnapshotTimingTests.mq5", timing_path, tests_path,
         "mql/Include/Wave33Visual/Types.mqh"])
    failed = [key for key, value in checks.items() if value["pass"] is False]
    pending = [key for key, value in checks.items() if value["pass"] is None]
    result = {"status": "FAIL" if failed else ("STATIC_PASS_COMPILE_PENDING" if pending else "STATIC_BUILD_CSV_PASS"),
              "checks": checks, "failed": failed, "pending": pending,
              "native_runtime_executed": False, "mt5_backtest_started": False,
              "native_timing_tests": "NOT_EXECUTED", "native_visual_review": "PENDING",
              "performance_benchmark": "NOT_MEASURED", "trade_parity": "NOT_EXECUTED",
              "profitability_or_filter_adoption": "NOT_CLAIMED"}
    (QA / "source_audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
