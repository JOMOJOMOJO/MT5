"""Read-only bounded provenance audit; writes only this new report directory.

No MetaTrader, EA, script or test process is launched. Originals may be live:
fingerprints identify the captured bytes, not a promise of future immutability.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

DEST = Path(__file__).resolve().parent
COMMON = Path(r"C:\Users\windows\AppData\Roaming\MetaQuotes\Terminal\Common\Files")
TAG = "wave33_htf_breakout_v194_1735689600_397439578"
CASES = {
    "B641": {"setup_id": "W33_USDJPY_15_5_SHORT_1737046800_20",
             "line_id": "BCFA03C0CB1CE586", "day": "2025.01.17"},
    "A54B": {"setup_id": "W33_USDJPY_15_5_LONG_1737399600_23",
             "line_id": "95A5414C67E57932", "day": "2025.01.20"},
}
FORMAT = "%Y.%m.%d %H:%M:%S"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def capture(path: Path) -> tuple[list[str], dict]:
    before = path.stat()
    data = path.read_bytes()
    after = path.stat()
    assert not data or data.endswith((b"\n", b"\r")), "Partial physical line"
    return data.decode("utf-8-sig").splitlines(), {
        "absolute_path": str(path.resolve()), "captured_bytes": len(data),
        "sha256": sha(data), "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "before_size": before.st_size, "before_mtime_ns": before.st_mtime_ns,
        "after_size": after.st_size, "after_mtime_ns": after.st_mtime_ns,
        "unchanged_during_capture": (before.st_size, before.st_mtime_ns) ==
                                    (after.st_size, after.st_mtime_ns),
    }


def parse(lines: list[str], htf: bool = False) -> tuple[list[str], list[dict]]:
    if not lines:
        return [], []
    header = next(csv.reader([lines[0]], delimiter=";"))
    out = []
    for number, raw in enumerate(lines[1:], 2):
        fields = next(csv.reader([raw], delimiter=";"))
        original_columns = len(fields)
        if header == ["parameter", "value"]:
            fields = fields[:1] + [";".join(fields[1:])]
        if htf:
            assert len(header) == 29 and len(fields) >= 29
            # v194 detail contains unquoted semicolons. The first25 and
            # final3 columns remain stable in these records.
            fields = fields[:25] + [";".join(fields[25:-3])] + fields[-3:]
        assert len(fields) == len(header), (number, len(fields), len(header))
        out.append({**dict(zip(header, fields)), "physical_row": number,
                    "raw_split_columns": original_columns, "raw": raw})
    return header, out


def write_csv(name: str, header: list[str], rows: list[dict]) -> None:
    with (DEST / name).open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=header, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def line_at(row: dict, at: str) -> Decimal:
    a = datetime.strptime(row["point1_at"], FORMAT)
    b = datetime.strptime(row["point2_at"], FORMAT)
    t = datetime.strptime(at, FORMAT)
    x, y = Decimal(row["point1_price"]), Decimal(row["point2_price"])
    return x + (y-x) * Decimal(int((t-a).total_seconds())) / Decimal(int((b-a).total_seconds()))


def short_hash(value: str) -> str:
    result = 2166136261
    for char in value:
        result = ((result ^ ord(char)) * 16777619) & 0xffffffff
    return f"{result:08X}"[:4]


def native_v195() -> dict:
    tag = "wave33_htf_wave_snapshot_v195"
    captures, tables, headers = {}, {}, {}
    for suffix in ["config", "events", "raw_deals", "htf_structure", "htf_source_points"]:
        lines, captures[suffix] = capture(COMMON / f"{tag}_{suffix}.csv")
        headers[suffix], tables[suffix] = parse(lines)
    definitions = {**CASES, "C7878": {
        "setup_id": "W33_USDJPY_15_5_LONG_1740644100_73",
        "line_id": "21DE530DAB771F8D", "day": "2025.02.27"}}
    selected_events, selected_htf, selected_deals, selected_points = [], [], [], []
    result = {}
    for key, case in definitions.items():
        setup = case["setup_id"]
        assert short_hash(setup) == key[:4]
        erows = [r for r in tables["events"] if r["setup_id"] == setup and r["event_type"] in {
            "WAVE1_PEAK_CONFIRMED", "WAVE1_EXTENDED_CONFIRMED", "FIB_TOUCH",
            "LOWER_STRUCTURE_CONFIRMED", "SIGNAL", "ORDER", "FILL", "EXIT"}]
        hrows = [r for r in tables["htf_structure"] if r["line_id"] == case["line_id"] and
                 r["observed_at"].startswith(case["day"])]
        prows = [r for r in tables["htf_source_points"] if r["line_id"] == case["line_id"]]
        drows = [r for r in tables["raw_deals"] if r["setup_id"] == setup]
        assert len(prows) >= 2 and all(r["status"] == "VERIFIED_NATIVE_BAR" for r in prows)
        signal = next(r for r in erows if r["event_type"] == "SIGNAL")
        fill = next(r for r in erows if r["event_type"] == "FILL")
        line = next(r for r in hrows if r["event"] == "SIGNAL_LINE_CONTEXT" and r["setup_id"] == setup)
        computed = line_at(line, signal["event_at"])
        assert abs(computed-Decimal(line["line_price"])) < Decimal("0.000000000001")
        assert datetime.strptime(line["line_available_at"], FORMAT) <= datetime.strptime(signal["event_at"], FORMAT)
        native_roles = {r["point_role"]: r for r in prows}
        for point, role in [("point1", "A"), ("point2", "B")]:
            assert native_roles[role]["bar_time"] == line[point+"_at"]
            assert Decimal(native_roles[role]["price"]) == Decimal(line[point+"_price"])
        selected_events.extend(erows)
        selected_htf.extend(hrows)
        selected_points.extend(prows)
        selected_deals.extend(drows)
        result[key] = {
            "setup_id": setup, "screenshot_hash_matches": True,
            "direction": signal["direction"], "signal_at": signal["event_at"],
            "signal_entry_price": signal["entry_price"], "line_signal_price": str(computed),
            "fill_at": fill["fill_at"], "fill_price": fill["entry_price"],
            "line_at_fill": str(line_at(line, fill["fill_at"])), "initial_sl": fill["sl_price"],
            "source_line": {k: line[k] for k in ["line_id", "line_kind", "source_tf", "line_available_at",
                                               "point1_at", "point1_price", "point1_known_at",
                                               "point2_at", "point2_price", "point2_known_at"]},
            "native_source_point_rows": [r["physical_row"] for r in prows],
            "native_verification_recorded_at": sorted({r["snapshot_at"] for r in prows}),
            "source_verification_limit": "Same-run CopyRates checks logged source OHLC; not an independently exported H4/H1 history. Later anchor check confirms past prices, not earlier availability by itself.",
            "event_rows": [r["physical_row"] for r in erows],
            "htf_rows": [r["physical_row"] for r in hrows],
            "deal_rows": [r["physical_row"] for r in drows],
            "w1_frozen_selection_may_differ_from_signal_context": key == "B641",
        }
    write_csv("v195_events.csv", ["physical_row"]+headers["events"], selected_events)
    write_csv("v195_htf.csv", ["physical_row"]+headers["htf_structure"], selected_htf)
    write_csv("v195_native_source_points.csv", ["physical_row"]+headers["htf_source_points"], selected_points)
    write_csv("v195_deals.csv", ["physical_row"]+headers["raw_deals"], selected_deals)
    raw = [f"SOURCE={captures['htf_structure']['absolute_path']}",
           f"CAPTURE_SHA256={captures['htf_structure']['sha256']}"]
    for row in selected_htf:
        raw += [f"PHYSICAL_ROW={row['physical_row']}", row["raw"]]
    (DEST/"v195_htf_raw.txt").write_text("\n".join(raw)+"\n", encoding="utf-8")
    evidence = {"source_captures": captures, "cases": result,
                "limits": ["No independent ticks replay or visual review performed.",
                           "Labels identify source type; high-source line can lie below current price after an upward break.",
                           "Brief chart closes across a line do not establish sustained breakout.",
                           "Selected examples cannot establish profitable exclusion rules."]}
    (DEST/"v195_evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return evidence


def main() -> None:
    captures = {}
    tables = {}
    headers = {}
    for suffix in ["config", "events", "raw_deals", "htf_structure", "upper_bars"]:
        lines, captures[suffix] = capture(COMMON / f"{TAG}_{suffix}.csv")
        headers[suffix], tables[suffix] = parse(lines, htf=suffix == "htf_structure")
    v195_captures = {}
    for suffix in ["config", "events", "htf_structure", "htf_source_points", "upper_bars"]:
        path = COMMON / f"wave33_htf_wave_snapshot_v195_{suffix}.csv"
        if path.exists():
            _, v195_captures[suffix] = capture(path)

    events, htf, m15 = (tables[key] for key in ["events", "htf_structure", "upper_bars"])
    selected_events = []
    selected_htf = []
    selected_deals = []
    cases = {}
    for key, case in CASES.items():
        setup = case["setup_id"]
        assert short_hash(setup) == key
        event_subset = [r for r in events if r["setup_id"] == setup and r["event_type"] in {
            "WAVE1_PEAK_CONFIRMED", "WAVE1_EXTENDED_CONFIRMED", "FIB_TOUCH",
            "LOWER_STRUCTURE_CONFIRMED", "SIGNAL", "ORDER", "FILL", "EXIT"}]
        line_subset = [r for r in htf if r["line_id"] == case["line_id"] and
                       r["observed_at"].startswith(case["day"])]
        assert event_subset and line_subset
        selected_events.extend(event_subset)
        selected_htf.extend(line_subset)
        deals = [r for r in tables["raw_deals"] if r["setup_id"] == setup]
        selected_deals.extend(deals)
        signal = next(r for r in event_subset if r["event_type"] == "SIGNAL")
        fill = next(r for r in event_subset if r["event_type"] == "FILL")
        line = next(r for r in line_subset if r["event"] == "SIGNAL_LINE_CONTEXT")
        computed_signal = line_at(line, signal["event_at"])
        assert abs(computed_signal - Decimal(line["line_price"])) < Decimal("0.000000000001")
        fill_level = line_at(line, fill["fill_at"])
        risk = abs(Decimal(fill["entry_price"]) - Decimal(fill["sl_price"]))
        direction = Decimal(1 if signal["direction"] == "LONG" else -1)
        cases[key] = {
            "setup_id": setup, "hash_matches_screenshot": True,
            "comparison_run_ea": "v1.94", "native_v195_evidence": "v195_evidence.json",
            "direction": signal["direction"],
            "wave1_start": {k: signal[k] for k in ["wave1_start_time", "wave1_start_price"]},
            "wave1_peak": {k: signal[k] for k in ["wave1_peak_time", "wave1_peak_price", "wave1_peak_known_at"]},
            "wave2": {k: signal[k] for k in ["wave2_extreme_time", "wave2_extreme_price", "wave2_extreme_known_at"]},
            "line": {k: line[k] for k in ["line_id", "line_kind", "source_tf", "line_available_at",
                                          "point1_at", "point1_price", "point1_known_at",
                                          "point2_at", "point2_price", "point2_known_at"]},
            "signal_at": signal["event_at"], "signal_entry_price": signal["entry_price"],
            "line_signal_price": str(computed_signal), "fill_at": fill["fill_at"],
            "fill_price": fill["entry_price"], "line_at_fill": str(fill_level),
            "initial_sl": fill["sl_price"],
            "directional_room_r_at_fill": str(direction*(fill_level-Decimal(fill["entry_price"]))/risk),
            "event_physical_rows": [r["physical_row"] for r in event_subset],
            "line_physical_rows": [r["physical_row"] for r in line_subset],
            "deal_physical_rows": [r["physical_row"] for r in deals],
        }

    # Independently reconstruct H4 ranges from the same run's M15 records.
    # This is not a native H4 export. Keep completeness visible per bucket.
    buckets = defaultdict(list)
    for row in m15:
        at = datetime.strptime(row["bar_time"], FORMAT)
        start = at.replace(hour=(at.hour//4)*4, minute=0, second=0)
        buckets[start].append(row)
    h4 = {}
    for at, rows in sorted(buckets.items()):
        rows.sort(key=lambda r: r["bar_time"])
        expected = [(at+timedelta(minutes=15*i)).strftime(FORMAT) for i in range(16)]
        actual = [r["bar_time"] for r in rows]
        h4[at.strftime(FORMAT)] = {
            "h4_open_at": at.strftime(FORMAT), "m15_count": len(rows),
            "complete_16_quarters": actual == expected,
            "open": rows[0]["open"], "high": str(max(Decimal(r["high"]) for r in rows)),
            "low": str(min(Decimal(r["low"]) for r in rows)), "close": rows[-1]["close"],
            "source_physical_rows": "|".join(str(r["physical_row"]) for r in rows),
        }
    ordered = list(h4)
    needed = set()
    pivot_checks = []
    for key, case in cases.items():
        line = case["line"]
        field = "high" if line["line_kind"] == "TREND_HIGH" else "low"
        for point in ["point1", "point2"]:
            at, expected_price = line[point+"_at"], Decimal(line[point+"_price"])
            assert at in h4
            index = ordered.index(at)
            near = ordered[index-2:index+3]
            assert len(near) == 5
            needed.update(near)
            actual_price = Decimal(h4[at][field])
            assert actual_price == expected_price
            neighbours = [t for t in near if t != at]
            strict = all(actual_price > Decimal(h4[t][field]) if field == "high"
                         else actual_price < Decimal(h4[t][field]) for t in neighbours)
            assert strict
            pivot_checks.append({"case": key, "point": point, "h4_at": at,
                                 "field": field, "price_matches": True,
                                 "strict_left2_right2_on_aggregated_bars": strict,
                                 "all_five_buckets_complete": all(h4[t]["complete_16_quarters"] for t in near),
                                 "native_h4_export_available": False,
                                 "neighbours": [{"h4_at": t, "price": h4[t][field],
                                                 "m15_count": h4[t]["m15_count"],
                                                 "complete": h4[t]["complete_16_quarters"]} for t in neighbours]})

    selected_m15_rows = set()
    for at in needed:
        selected_m15_rows.update(int(x) for x in h4[at]["source_physical_rows"].split("|"))
    selected_m15 = [r for r in m15 if r["physical_row"] in selected_m15_rows]
    write_csv("comparison_events.csv", ["physical_row"]+headers["events"], selected_events)
    write_csv("comparison_htf.csv", ["physical_row", "raw_split_columns"]+headers["htf_structure"], selected_htf)
    write_csv("comparison_deals.csv", ["physical_row"]+headers["raw_deals"], selected_deals)
    write_csv("h4_from_m15.csv", list(next(iter(h4.values()))), [h4[t] for t in sorted(needed)])
    write_csv("supporting_m15.csv", ["physical_row"]+headers["upper_bars"], selected_m15)
    raw = [f"SOURCE={captures['htf_structure']['absolute_path']}",
           f"CAPTURE_SHA256={captures['htf_structure']['sha256']}"]
    for row in selected_htf:
        raw += [f"PHYSICAL_ROW={row['physical_row']};RAW_SPLIT_COLUMNS={row['raw_split_columns']}", row["raw"]]
    (DEST/"comparison_htf_raw.txt").write_text("\n".join(raw)+"\n", encoding="utf-8")
    limits = [
        "Screenshot hash and anchors identify matching setup IDs; v1.94 execution is a comparison run, not proof of identical v1.95 fills.",
        "v1.95 outputs initially appeared empty while buffered; after flush, separate native extraction is retained in v195_evidence.json.",
        "M15 aggregation confirms recorded H4 extrema and strict neighbour comparisons, but is not independent native H4 OHLC evidence.",
        "One Friday H4 bucket may contain fewer than16 M15 quarters due trading-session closure; completeness is not silently assumed.",
        "v1.94 HTF detail includes unquoted semicolons. Normalization is first25 + joined detail + final3, with raw originals retained.",
        "RETEST_RANGE_CANDIDATE means OHLC envelope overlap only, not proof of intrabar contact or an entry-time predictor.",
        "Feb27 C7878 is outside the v1.94 comparison endpoint; actual v1.95 evidence is provided separately.",
        "No trade filter or profitability inference is justified from these two selected loss examples.",
    ]
    result = {"source_captures": captures, "v195_captures": v195_captures,
              "cases": cases, "aggregated_pivot_checks": pivot_checks, "limits": limits}
    (DEST/"comparison_evidence.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    native = native_v195()
    manifest = {"artifacts": [{"file": p.name, "bytes": p.stat().st_size, "sha256": sha(p.read_bytes())}
                               for p in sorted(DEST.iterdir()) if p.is_file() and p.name != "comparison_manifest.json"]}
    (DEST/"comparison_manifest.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"cases": list(cases), "htf_rows": len(selected_htf),
                      "event_rows": len(selected_events), "m15_rows": len(selected_m15),
                      "h4_pivot_checks": len(pivot_checks), "v195_cases": list(native["cases"]),
                      "v195_source_points_bytes": v195_captures.get("htf_source_points", {}).get("captured_bytes")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
